"""The ordinary suite needs no SALT installation. The pilot run uses the real engine."""
import csv
import random
from importlib.util import find_spec
from pathlib import Path
import unittest
from unittest.mock import patch

from intelligence.salt_pilot import native_totals, verify

STATES = tuple("ABCDEFGH")


def lead(state="F", value=12345, eligible=True):
    return dict(state=state, value=value, eligible_value=eligible,
                name="Private name", email="private@example.org", id=918273)


class PilotTests(unittest.TestCase):
    def test_empty_and_unavailable(self):
        with patch("intelligence.salt_pilot._engine", side_effect=ImportError):
            self.assertEqual(verify([], STATES, {}), {"status": "empty"})
            self.assertEqual(verify([lead()], STATES, {}), {"status": "unavailable"})

    def test_projection_and_cleanup_on_failure(self):
        files = []

        class Failing:
            @staticmethod
            def summarize_csv(path, columns, **kwargs):
                files.append(Path(path))
                with path.open(encoding="utf-8") as stream:
                    files.append(list(csv.reader(stream)))
                files.append(kwargs)
                raise OSError("Private data")

        source = [lead(), lead("E", 999999, False)]
        expected = native_totals(source, STATES)
        with patch("intelligence.salt_pilot._engine", return_value=Failing):
            result = verify(source, STATES, expected)
        self.assertEqual(result, {"status": "failed"})
        self.assertEqual(len(files), 3)
        self.assertEqual(files[2], dict(group_by="stage", workers=1))
        self.assertEqual(files[1], [["stage", "eligible", "cents"], ["5", "1", "12345"], ["4", "0", "0"]])
        self.assertFalse(files[0].parent.exists())
        self.assertEqual(expected, native_totals(source, STATES))

    def test_invalid_values_cannot_pass(self):
        with patch("intelligence.salt_pilot._engine", return_value=object()):
            for item in [lead("unknown"), lead(value=1.5), lead(value=-1), lead(value=True)]:
                self.assertEqual(verify([item], STATES, {}), {"status": "failed"})

    def test_wrong_total_never_shown_as_verified(self):
        class Wrong:
            @staticmethod
            def summarize_csv(*args, **kwargs):
                return dict(rows=1, results={
                    "eligible": [dict(group="5", count=1, total="1")],
                    "cents": [dict(group="5", count=1, total="1")],
                })

        rows = [lead()]
        with patch("intelligence.salt_pilot._engine", return_value=Wrong):
            self.assertEqual(verify(rows, STATES, native_totals(rows, STATES)),
                             dict(status="mismatch", differences=["pipeline"]))

    if find_spec("salt_runtime"):
        def test_real_salt_more_than_one_page(self):
            rows = [lead("E", None, False) for _ in range(51)]
            rows += [lead(value=0), lead(value=1001), lead("D", 500, False)]
            totals = native_totals(rows, STATES)
            self.assertEqual(totals, dict(total=54, priority=51, ready=2, pipeline=1001))
            result = verify(rows, STATES, totals)
            self.assertEqual(result["status"], "matched")
            self.assertEqual(result["eligible"], 2)
            self.assertEqual(sum(x["count"] for x in result["groups"]), 54)
            self.assertEqual(verify(rows, STATES, dict(totals, priority=52))["status"], "mismatch")

        def test_stage_breakdown_across_page_boundaries(self):
            rng = random.Random(1206)
            for size in (1, 2, 49, 50, 51, 100, 101, 250, 1000, 10000):
                for trial in range(20):
                    with self.subTest(size=size, trial=trial):
                        rows, expected = [], {}
                        for _ in range(size):
                            stage = rng.choice(STATES)
                            eligible = stage == "F" and bool(rng.randrange(3))
                            amount = (rng.choice([0, 1, 1234567, rng.randint(10, 500000000)])
                                      if eligible else rng.choice([None, 0, 99999]))
                            rows.append(lead(stage, amount, eligible))
                            group = expected.setdefault(stage, [0, 0, 0])
                            group[0] += 1
                            if eligible:
                                group[1] += 1
                                group[2] += amount
                        result = verify(rows, STATES, native_totals(rows, STATES))
                        self.assertEqual(result["status"], "matched")
                        actual = {g["state"]: [g["count"], g["eligible"], g["pipeline"]]
                                  for g in result["groups"]}
                        self.assertEqual(actual, expected)

        def test_browser_precision_guard(self):
            rows = [lead(value=2**52), lead(value=2**52)]
            self.assertEqual(verify(rows, STATES, native_totals(rows, STATES))["status"],
                             "out_of_range")
