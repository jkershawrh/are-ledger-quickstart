"""Offline contract tests for the consumer scripts.

These run with no ledger, no network, and no third-party packages: the fixture
is a real export from a Praxis demo run, so a regression in the hash port or
the chain walk shows up here before anyone points the tools at a live system.

Run: python3 -m unittest discover -s tests -v
"""

from __future__ import annotations

import ast
import json
import os
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys  # noqa: E402

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from _common import canonical_entry_hash  # noqa: E402
from ledger_verify import main as verify_main  # noqa: E402
from ledger_verify import verify_bundle  # noqa: E402

FIXTURE = os.path.join(ROOT, "fixtures", "praxis-evidence.json")


def load():
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)


def write_temp(bundle):
    fd, path = tempfile.mkstemp(suffix=".json")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(bundle, fh)
    return path


class OfflineVerifyTest(unittest.TestCase):
    def test_fixture_verifies(self):
        report = verify_bundle(load())
        self.assertTrue(report["ok"], report)
        self.assertEqual(report["entry_count"], 27)
        self.assertTrue(report["complete"])
        for info in report["chains"].values():
            self.assertTrue(info["valid"], info)

    def test_edited_content_fails_at_the_edited_position(self):
        bundle = load()
        victim = bundle["entries"][5]
        content = json.loads(victim["content_raw"])
        content["disposition"] = "Denied"  # looks plausible; still a different byte
        victim["content_raw"] = json.dumps(content, separators=(",", ":"), sort_keys=True)

        report = verify_bundle(bundle)
        self.assertFalse(report["ok"])
        problems = report["chains"]["cpex.decision"]["problems"]
        self.assertTrue(any(str(victim["chain_position"]) in p and "hash mismatch" in p for p in problems), problems)

    def test_edited_idempotency_key_is_covered_by_the_hash(self):
        # The REST projection once dropped this field; the hash commits to it,
        # so a projection that omits it cannot be verified at all.
        bundle = load()
        bundle["entries"][0]["idempotency_key"] = "tampered"
        report = verify_bundle(bundle)
        self.assertFalse(report["ok"])

    def test_deleting_the_newest_entry_trips_the_recorded_tip(self):
        bundle = load()
        dropped = bundle["entries"].pop()
        report = verify_bundle(bundle)
        self.assertFalse(report["ok"])
        problems = report["chains"]["cpex.decision"]["problems"]
        self.assertTrue(any("recorded chain tip" in p for p in problems), problems)
        self.assertNotEqual(report["chains"]["cpex.decision"]["tip_hash"], dropped["entry_hash"])

    def test_missing_content_raw_refuses_instead_of_guessing(self):
        bundle = load()
        entry = bundle["entries"][0]
        entry.pop("content_raw", None)
        entry["content_omitted"] = True
        report = verify_bundle(bundle)
        self.assertFalse(report["ok"])
        problems = report["chains"]["cpex.decision"]["problems"]
        self.assertTrue(any("no content_raw" in p for p in problems), problems)

    def test_canonical_hash_matches_the_recorded_hash_for_every_entry(self):
        for entry in load()["entries"]:
            self.assertEqual(canonical_entry_hash(entry), entry["entry_hash"])

    def test_exit_codes(self):
        good = write_temp(load())
        bad = load()
        bad["entries"][0]["content_raw"] = bad["entries"][0]["content_raw"] + " "
        broken = write_temp(bad)
        empty = write_temp({"entries": [], "chains": {}, "complete": True, "server_total_count": 0})
        try:
            with open(os.devnull, "w") as devnull:
                import contextlib

                with contextlib.redirect_stdout(devnull):
                    self.assertEqual(verify_main([good]), 0)
                    self.assertEqual(verify_main([broken]), 1)
                    self.assertEqual(verify_main([empty]), 2)
        finally:
            for path in (good, broken, empty):
                os.unlink(path)


class TestStandardLibraryOnly(unittest.TestCase):
    """The promise is that an auditor installs nothing. Enforce it, don't assert it.

    An allowlist, not `importlib.util.find_spec`: the point is that a new
    top-level import is a deliberate act a reviewer sees, and adding `requests`
    fails here even on a machine where it happens to be installed.
    """

    STDLIB = {
        "argparse", "ast", "contextlib", "copy", "datetime", "hashlib", "json",
        "os", "re", "shutil", "statistics", "subprocess", "sys", "tempfile",
        "time", "unittest", "urllib",
    }

    def local_modules(self):
        names = set()
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv"}]
            for name in filenames:
                if name.endswith(".py"):
                    names.add(name[:-3])
        return names

    def test_every_import_is_standard_library_or_local(self):
        local = self.local_modules()
        allowed = self.STDLIB | local | {"__future__"}
        offenders = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv"}]
            for name in sorted(filenames):
                if not name.endswith(".py"):
                    continue
                path = os.path.join(dirpath, name)
                with open(path, encoding="utf-8") as fh:
                    tree = ast.parse(fh.read(), filename=path)
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        names = [a.name.split(".")[0] for a in node.names]
                    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                        names = [node.module.split(".")[0]]
                    else:
                        continue
                    for imported in names:
                        if imported not in allowed:
                            offenders.append(f"{os.path.relpath(path, ROOT)}:{node.lineno}: {imported}")
        self.assertEqual(offenders, [],
                         "third-party import(s) — this suite must run with nothing installed:\n"
                         + "\n".join(offenders))


if __name__ == "__main__":
    unittest.main()
