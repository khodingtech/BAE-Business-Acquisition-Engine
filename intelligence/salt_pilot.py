"""Optional second calculation of a filtered queue. Never change a lead."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter


def native_totals(selected, states):
    """Original queue calculation. Values are integer ZAR cents."""
    return dict(
        total=len(selected),
        priority=sum(r["state"] == states[4] for r in selected),
        ready=sum(r["state"] == states[5] for r in selected),
        pipeline=sum(r["value"] for r in selected if r["eligible_value"]),
    )


def _engine():
    # Lazy loading keeps the existing installation and normal requests independent.
    from salt_runtime.compute.engine import Engine

    return Engine


def _project(path, rows, states):
    codes = {name: str(i) for i, name in enumerate(states)}
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("stage", "eligible", "cents"))
        for row in rows:
            flag = row["eligible_value"]
            cents = row["value"] if flag else 0
            if type(flag) is not bool or type(cents) is not int or cents < 0:
                raise ValueError("Invalid estimate.")
            writer.writerow((codes[row["state"]], int(flag), cents))


def _uint(text):
    # SALT emits exact totals as decimal strings, including integer columns.
    if not isinstance(text, str) or not text.isascii() or not text.isdecimal():
        raise ValueError("Invalid unsigned total.")
    return int(text)


def _groups(report, states):
    metrics = report["results"]
    grouped = {}
    for key in ("eligible", "cents"):
        index = {g["group"]: g for g in metrics[key]}
        if len(index) != len(metrics[key]):
            raise ValueError("Duplicate group.")
        grouped[key] = index
    if grouped["eligible"].keys() != grouped["cents"].keys():
        raise ValueError("Inconsistent groups.")
    groups = []
    for code, group in grouped["cents"].items():
        i = int(code)
        if not 0 <= i < len(states) or str(i) != code:
            raise ValueError("Unknown stage.")
        flags = grouped["eligible"][code]
        count, eligible, cents = group["count"], _uint(flags["total"]), _uint(group["total"])
        if (any(type(v) is not int for v in (count, eligible, cents))
                or count != flags["count"] or not 0 <= eligible <= count
                or count <= 0 or cents < 0 or (eligible == 0 and cents)):
            raise ValueError("Invalid group.")
        groups.append(dict(state=states[i], count=count, eligible=eligible, pipeline=cents))
    return groups


def verify(selected, states, expected):
    """Run after closing the DB transaction. On failure return no unverified totals."""
    if not selected:
        return {"status": "empty"}
    started = perf_counter()
    try:
        engine = _engine()
        with TemporaryDirectory(prefix="kh-check-") as folder:
            path = Path(folder) / "queue.csv"
            _project(path, selected, states)
            report = engine.summarize_csv(
                path, {"eligible": "uint", "cents": "uint"}, group_by="stage", workers=1
            )
        groups = _groups(report, states)
        counts = {g["state"]: g["count"] for g in groups}
        totals = dict(total=sum(counts.values()), priority=counts.get(states[4], 0),
                      ready=counts.get(states[5], 0), pipeline=sum(g["pipeline"] for g in groups))
        differences = [key for key in totals if totals[key] != expected[key]]
        if report["rows"] != len(selected) or totals["total"] != len(selected):
            differences.append("rows")
        if differences:
            return dict(status="mismatch", differences=differences)
        if totals["pipeline"] > 2**53 - 1:
            return dict(status="out_of_range")
        return dict(status="matched", groups=groups, eligible=sum(g["eligible"] for g in groups),
                    elapsed_ms=round((perf_counter() - started) * 1000, 2))
    except ImportError:
        return {"status": "unavailable"}
    except Exception:
        # No exception text, filesystem paths or third-party payloads in the API.
        # This path only disables the optional comparison.
        return {"status": "failed"}
