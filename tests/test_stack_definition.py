"""Stage 1: the stack definition is internally consistent.

No daemon, no network: these assert that the files a reader edits stay in step
with each other, so `docker compose up` cannot quietly run an older schema, an
unpinned image, or a gateway bound to a public interface. The compose file is
also rendered by `make test-infra` before this suite runs, which is what checks
the YAML is parseable at all.

Run: python3 -m unittest discover -s tests -p 'test_stack_definition.py' -v
"""

from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

COMPOSE = os.path.join(ROOT, "docker-compose.yml")
ENV_EXAMPLE = os.path.join(ROOT, ".env.example")
SCHEMA_DIR = os.path.join(ROOT, "schema")

# Demo credentials for a loopback-only stack; anything else is a finding.
ALLOWED_SECRET_LITERALS = {
    "POSTGRES_PASSWORD: ledger",
    "password=ledger_app",
}


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class SchemaTest(unittest.TestCase):
    def setUp(self):
        self.files = sorted(f for f in os.listdir(SCHEMA_DIR) if f.endswith(".sql"))
        self.compose = read(COMPOSE)

    def test_schema_files_are_numbered_contiguously(self):
        # initdb applies these in lexical order, so a gap or a duplicate number
        # is a migration that will never run.
        numbers = [int(name.split("_")[0]) for name in self.files]
        self.assertEqual(numbers, list(range(1, len(numbers) + 1)), self.files)

    def test_every_schema_file_is_mounted(self):
        missing = [name for name in self.files if name not in self.compose]
        self.assertEqual(missing, [], f"schema file(s) never mounted, so never applied: {missing}")

    def test_mounts_run_in_lexical_order(self):
        # A mount listed out of order still loads (docker sorts the directory),
        # but the file then reads as if order does not matter.
        positions = [self.compose.index(name) for name in self.files]
        self.assertEqual(positions, sorted(positions), "schema mounts are not in lexical order")


class ImagePinTest(unittest.TestCase):
    def setUp(self):
        self.compose = read(COMPOSE)
        self.env = read(ENV_EXAMPLE)
        self.images = re.findall(r"ghcr\.io/jkershawrh/[a-z-]+:([\w.\-]+)", self.compose)
        self.env_images = re.findall(r"ghcr\.io/jkershawrh/[a-z-]+:([\w.\-]+)", self.env)

    def test_both_ledger_images_are_present(self):
        self.assertIn("are-immutable-ledger", self.compose)
        self.assertIn("are-ledger-gateway", self.compose)

    def test_images_are_pinned_to_one_release(self):
        self.assertTrue(self.images, "no pinned ghcr image found in docker-compose.yml")
        self.assertEqual(len(set(self.images)), 1, f"mixed release tags: {self.images}")
        self.assertEqual(set(self.images), set(self.env_images), ".env.example disagrees with compose")

    def test_no_floating_tags(self):
        floating = re.findall(r"image:\s*\S+:latest\b", self.compose)
        self.assertEqual(floating, [], f"floating tag(s): {floating}")


class PortTest(unittest.TestCase):
    def setUp(self):
        self.compose = read(COMPOSE)

    def test_gateway_binds_loopback_by_default(self):
        # The gateway is unauthenticated by default. Loopback is the reason that
        # is acceptable; 0.0.0.0 would publish an open write endpoint.
        self.assertIn("${GATEWAY_BIND:-127.0.0.1}", self.compose)

    def test_port_defaults_agree(self):
        defaults = set(re.findall(r"LEDGER_HTTP_PORT:-(\d+)", self.compose))
        self.assertEqual(len(defaults), 1, f"compose defaults disagree: {defaults}")
        port = defaults.pop()
        self.assertIn(f"LEDGER_HTTP_PORT={port}", read(ENV_EXAMPLE))
        self.assertIn(f"HTTP_PORT=${{LEDGER_HTTP_PORT:-{port}}}", read(os.path.join(ROOT, "start.sh")))
        self.assertIn(f"18079", read(os.path.join(ROOT, "_common.py")))
        self.assertEqual(port, "18079")


class SecretsTest(unittest.TestCase):
    PATTERNS = (
        r"ghp_[A-Za-z0-9]{20,}",
        r"github_pat_[A-Za-z0-9_]{20,}",
        r"sk-[A-Za-z0-9]{20,}",
        r"AKIA[0-9A-Z]{16}",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    )

    def test_no_credentials_committed(self):
        findings = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv"}]
            for name in filenames:
                if not name.endswith((".py", ".sh", ".yml", ".yaml", ".json", ".env", ".example", ".md")):
                    continue
                path = os.path.join(dirpath, name)
                try:
                    text = read(path)
                except UnicodeDecodeError:
                    continue
                for pattern in self.PATTERNS:
                    if re.search(pattern, text):
                        findings.append(f"{os.path.relpath(path, ROOT)}: {pattern}")
        self.assertEqual(findings, [], "credential-shaped string(s) found:\n" + "\n".join(findings))

    def test_gateway_token_is_empty_and_commented(self):
        env = read(ENV_EXAMPLE)
        self.assertRegex(env, r"(?m)^GATEWAY_API_TOKEN=\s*$")


if __name__ == "__main__":
    unittest.main()
