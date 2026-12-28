"""Time the pilot's calculations and prepare four fictional review tasks."""
import argparse
from datetime import datetime
from importlib.resources import files
import json
from pathlib import Path
import random
import sys
import webbrowser

import salt_runtime
from intelligence.salt_pilot import native_totals, verify
from scripts.salt_benchmark import sample

STATES = ("New", "Research", "Review", "Qualified", "Priority", "Proposal")


def exercises(rng):
    first = rng.choice([False, True])
    # Balance order and provide one correct and one incorrect total per method.
    targets = {True: [True, False], False: [True, False]}
    for pair in targets.values():
        rng.shuffle(pair)
    cases = []
    for assisted in (first, not first, not first, first):
        flags = [True] * 4 + [False] * 2
        rng.shuffle(flags)
        rows = [dict(state=STATES[5 if flag else 4], eligible_value=flag,
                     value=rng.randrange(100, 990) * 100 + rng.choice((25, 50, 75)))
                for flag in flags]
        claimed = native_totals(rows, STATES)
        actual = claimed["pipeline"]
        matches = targets[assisted].pop()
        if not matches:
            claimed["pipeline"] += rng.choice((-1, 1)) * rng.choice((50, 500, 5000))
        report = verify(rows, STATES, claimed)
        if report["status"] != ("matched" if matches else "mismatch"):
            raise RuntimeError("SALT did not reproduce the expected check. Trial cancelled.")
        cases.append(dict(assisted=assisted, rows=rows, claimed=claimed["pipeline"],
                          actual=actual, status=report["status"]))
    return cases


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    if salt_runtime.__version__ != "2.0.0":
        raise RuntimeError("This trial requires SALT 2.0.0.")
    model = dict(version=salt_runtime.__version__, python=sys.version.split()[0],
                 calculations=[sample(n) for n in (100, 10000)],
                 cases=exercises(random.SystemRandom()))
    template = files("scripts").joinpath("salt_trial.html").read_text(encoding="utf-8")
    html = template.replace("%%TRIAL%%", json.dumps(model).replace("<", "\\u003c"))
    path = Path.cwd() / datetime.now().strftime("trial-%Y%m%d-%H%M%S-%f.html")
    with path.open("x", encoding="utf-8") as page:
        page.write(html)
    print("Open", path.name)
    if args.open:
        webbrowser.open(path.as_uri())
