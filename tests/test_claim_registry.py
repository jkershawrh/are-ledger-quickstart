"""Audits tests/claim_registry.yaml: every public number has evidence or a reason.

The quickstart promises "nothing to pip install", so this cannot use PyYAML —
and CI fails the build on `import yaml` for the same reason. The registry is
written in a deliberately flat subset of YAML (a list of scalars, two-space
step, no nesting below a claim) and parsed here strictly: an unexpected key or
an unparseable line fails the audit instead of being skipped.

Run: make audit-claims
"""

from __future__ import annotations

import datetime
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REGISTRY = os.path.join(ROOT, "tests", "claim_registry.yaml")

REQUIRED_KEYS = {
    "id",
    "value",
    "file",
    "line",
    "source",
    "source_url",
    "verified",
    "verified_date",
    "notes",
}
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_registry(path):
    claims = []
    current = None
    with open(path, encoding="utf-8") as fh:
        for lineno, raw in enumerate(fh, 1):
            line = raw.rstrip("\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if line.strip() == "claims:":
                continue
            match = re.match(r"^\s*-\s+([a-z_]+):\s*(.*)$", line)
            if match:
                current = {match.group(1): _scalar(match.group(2))}
                current["_line"] = lineno
                claims.append(current)
                continue
            match = re.match(r"^\s{2,}([a-z_]+):\s*(.*)$", line)
            if match and current is not None:
                key = match.group(1)
                if key in current:
                    raise AssertionError(f"{path}:{lineno}: duplicate key {key!r} in one claim")
                current[key] = _scalar(match.group(2))
                continue
            raise AssertionError(f"{path}:{lineno}: line outside the supported subset: {line!r}")
    return claims


def _scalar(text):
    text = text.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        return text[1:-1]
    return text


class ClaimRegistryTest(unittest.TestCase):
    def setUp(self):
        self.assertTrue(os.path.exists(REGISTRY), "tests/claim_registry.yaml is missing")
        self.claims = parse_registry(REGISTRY)

    def test_registry_parses_and_has_claims(self):
        # A parser that silently returns nothing would pass every rule below.
        self.assertGreaterEqual(len(self.claims), 8, f"only parsed {len(self.claims)} claims")
        for claim in self.claims:
            self.assertEqual(set(claim) - {"_line"}, REQUIRED_KEYS,
                             f"claim at line {claim['_line']} has unexpected keys")

    def test_ids_are_unique_and_slugged(self):
        ids = [c["id"] for c in self.claims]
        self.assertEqual(len(ids), len(set(ids)), f"duplicate claim ids: {ids}")
        for claim_id in ids:
            self.assertRegex(claim_id, r"^[a-z0-9]+(-[a-z0-9]+)*$")

    def test_verified_claims_carry_a_date_and_a_real_artifact(self):
        problems = []
        for claim in self.claims:
            if claim["verified"] != "true":
                continue
            if not DATE_RE.match(claim["verified_date"]):
                problems.append(f"{claim['id']}: verified but verified_date is {claim['verified_date']!r}")
            artifact = claim["file"]
            if not claim["source_url"] and not os.path.exists(os.path.join(ROOT, artifact)):
                problems.append(f"{claim['id']}: verified against {artifact!r}, which does not exist")
        self.assertEqual(problems, [], "unbacked claims:\n" + "\n".join(problems))

    def test_unverified_claims_say_why(self):
        problems = [
            f"{claim['id']}: verified false without a reason in notes"
            for claim in self.claims
            if claim["verified"] != "true" and len(claim["notes"]) < 20
        ]
        self.assertEqual(problems, [], "\n".join(problems))

    def test_verified_flag_is_boolean(self):
        for claim in self.claims:
            self.assertIn(claim["verified"], {"true", "false"},
                          f"{claim['id']}: verified is {claim['verified']!r}")

    def test_no_claim_is_marked_verified_in_the_future(self):
        today = datetime.date.today().isoformat()
        for claim in self.claims:
            if claim["verified"] == "true":
                self.assertLessEqual(claim["verified_date"], today,
                                     f"{claim['id']}: verified_date is in the future")

    def test_unverified_claims_are_reported(self):
        unverified = [c["id"] for c in self.claims if c["verified"] != "true"]
        if unverified:
            print(f"\n  {len(unverified)} claim(s) unverified and must stay hedged in the README:")
            for claim_id in unverified:
                print(f"    - {claim_id}")
        self.assertGreaterEqual(len(self.claims) - len(unverified), 1)


if __name__ == "__main__":
    unittest.main()
