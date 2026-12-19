"""Stage 4: the one budgeted operation, governed by tests/benchmark_rubric.yaml.

Offline verification of the shipped bundle is pure hashing and chain-walking, so
it is the only operation here with a defensible ceiling. The budget is two
orders of magnitude above the measured median, because a shared CI runner is
not a controlled machine and a flaky gate gets deleted rather than fixed.

Run: python3 -m unittest discover -s tests/benchmarks -v
"""

from __future__ import annotations

import json
import os
import statistics
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import sys  # noqa: E402

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ledger_verify import verify_bundle  # noqa: E402

FIXTURE = os.path.join(ROOT, "fixtures", "praxis-evidence.json")

#: From tests/benchmark_rubric.yaml. Generous on purpose: see the module docstring.
MAX_VERIFY_MS = 50.0
MAX_MS_PER_ENTRY = 5.0
RUNS = 9


def load():
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)


class VerifyBudgetTest(unittest.TestCase):
    def setUp(self):
        self.bundle = load()
        self.entries = len(self.bundle["entries"])
        samples = []
        for _ in range(RUNS):
            start = time.perf_counter()
            report = verify_bundle(self.bundle)
            samples.append((time.perf_counter() - start) * 1000.0)
        self.report = report
        self.median_ms = statistics.median(samples)
        print(f"\n  verify_bundle: {self.entries} entries, median {self.median_ms:.2f} ms, "
              f"max {max(samples):.2f} ms, budget {MAX_VERIFY_MS:.0f} ms")

    def test_verification_still_passes(self):
        # A benchmark of the wrong answer is not a benchmark.
        self.assertTrue(self.report["ok"], self.report)

    def test_median_verification_under_budget(self):
        self.assertLess(self.median_ms, MAX_VERIFY_MS,
                        f"median verification {self.median_ms:.2f} ms exceeds {MAX_VERIFY_MS} ms")

    def test_cost_per_entry_under_budget(self):
        per_entry = self.median_ms / self.entries
        self.assertLess(per_entry, MAX_MS_PER_ENTRY,
                        f"{per_entry:.3f} ms per entry exceeds {MAX_MS_PER_ENTRY} ms")


if __name__ == "__main__":
    unittest.main()
