"""Synthetic checks only. Run from the BAE root with python -m scripts.salt_benchmark."""
import json
import os
from pathlib import Path
from statistics import median
import tempfile
from time import perf_counter

from intelligence.salt_pilot import native_totals, verify


def compare(baseline, checked, trials=11):
    samples = [[], []]
    for trial in range(trials):
        for i in ([0, 1] if trial % 2 == 0 else [1, 0]):
            start = perf_counter()
            result = (baseline, checked)[i]()
            elapsed = (perf_counter() - start) * 1000
            if i and result["salt"]["status"] != "matched":
                raise RuntimeError("Install SALT and check the comparison before timing.")
            samples[i].append(elapsed)
    return dict(original_ms=round(median(samples[0]), 4),
                with_check_ms=round(median(samples[1]), 4), trials=trials)


def sample(size):
    states = tuple("ABCDEFGH")
    rows = [dict(state=states[i % 8], eligible_value=i % 8 == 5,
                 value=123456 if i % 8 == 5 else None) for i in range(size)]

    def original():
        return native_totals(rows, states)

    def checked():
        result = original()
        result["salt"] = verify(rows, states, result)
        return result

    warmup = checked()
    if warmup["salt"]["status"] != "matched":
        raise RuntimeError("The optional SALT runtime must be available.")
    return dict(rows=size, **compare(original, checked))


def queue_benchmark(path):
    # A new file is required even when explicitly launching the demo.
    import sys
    if "backend.db" in sys.modules:
        raise RuntimeError("Start a fresh benchmark process.")
    if not path.name.startswith("salt-pilot-") or path.suffix != ".db":
        raise ValueError("Choose a new synthetic pilot path.")
    path.touch(exist_ok=False)
    os.environ["KH_DB"] = str(path)
    from backend.db import engine, migrate
    from backend.leads import Query, queue
    from connectors.discovery import ingest
    if Path(engine.url.database).resolve() != path.resolve():
        raise RuntimeError("Expected an isolated database.")
    try:
        migrate()
        with engine.begin() as c:
            data = json.dumps([dict(name=f"Synthetic test {i}") for i in range(100)])
            if sum(x["result"] == "Saved" for x in ingest(c, data, True)) != 100:
                raise RuntimeError("Unexpected synthetic fixture.")
        before = queue(Query())
        after = queue(Query(salt_check=True))
        salt = after.pop("salt")
        if (before != after or before["total"] != 100 or len(before["rows"]) != 50
                or salt["status"] != "matched" or sum(g["count"] for g in salt["groups"]) != 100):
            raise RuntimeError("Queue mismatch.")
        return dict(rows=100, **compare(lambda: queue(Query()),
                                        lambda: queue(Query(salt_check=True))))
    finally:
        engine.dispose()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--totals-only", action="store_true")
    parser.add_argument("--seed-pilot", action="store_true")
    args = parser.parse_args()
    if args.seed_pilot:
        print("BAE queue", json.dumps(queue_benchmark(Path(os.environ["KH_DB"]))))
    elif not args.totals_only:
        with tempfile.TemporaryDirectory() as folder:
            print("BAE queue", json.dumps(queue_benchmark(Path(folder) / "salt-pilot-test.db")))
    for n in [100, 10000]:
        print("Totals only", json.dumps(sample(n)))
