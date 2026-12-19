"""Stage 5: publication gates — the README keeps the shape the factory expects.

These are the checks a reviewer would otherwise do by eye: the 13 required
sections, a Tags block with an approved Industry, a diagram with alt text, and
links that resolve. Two of them are specific to this repository and are the
reason it exists next to its cluster sibling: the ledger dependency is named
and linked rather than vendored, and the cross-link to agent-audit-trail
survives edits.

Run: python3 -m unittest discover -s tests/publication -v
"""

from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
README = os.path.join(ROOT, "README.md")
CONTRIBUTING = os.path.join(ROOT, "CONTRIBUTING.md")
DOCS_IMAGES = os.path.join(ROOT, "docs", "images")

REQUIRED_SECTIONS = [
    "Table of Contents",
    "Overview",
    "Detailed description",
    "Architecture diagrams",
    "Requirements",
    "Minimum hardware requirements",
    "Minimum software requirements",
    "Required user permissions",
    "Deploy",
    "Prerequisites",
    "Delete",
    "Repository structure",
    "Tags",
]

APPROVED_INDUSTRIES = [
    "Automotive",
    "Banking and securities",
    "Broadcasting and cable",
    "Education",
    "Government",
    "Health insurance payer",
    "Healthcare provider",
    "Insurance",
    "Life sciences",
    "Manufacturing",
    "Media and IT services",
    "Retail",
    "Telecommunications",
    "Transportation",
    "Utilities",
    "Wholesale trade",
]

REQUIRED_TAG_KEYS = ["Title", "Description", "Industry", "Product", "Contributor org"]

LEDGER_REPO = "https://github.com/jkershawrh/are-immutable-ledger"
CLUSTER_COMPANION = "https://github.com/rh-ai-quickstart/agent-audit-trail"

ACTION_VERBS = {
    "Deploy", "Build", "Accelerate", "Route", "Detect", "Encrypt", "Govern",
    "Scale", "Optimize", "Orchestrate", "Automate", "Monitor", "Secure",
    "Analyze", "Create", "Run", "Serve", "Stream", "Transform", "Classify",
    "Boost", "Catch", "Certify", "Coordinate", "Cut", "Enforce", "Ensure",
    "Find", "Get", "Go", "Handle", "Know", "Let", "Make", "Predict", "Prevent",
    "Protect", "Prove", "Reduce", "Resolve", "Solve", "Stop", "Surface",
}

HEADING_RE = re.compile(r"^(#{1,4})\s+(.+?)\s*$", re.MULTILINE)
FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
LINK_RE = re.compile(r"!?\[([^\]]*)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def readme():
    assert os.path.exists(README), "README.md not found"
    return read(README)


def strip_fences(text):
    return FENCE_RE.sub("", text)


def sections(text):
    """Map heading text -> (level, body).

    A body runs to the next heading of the same or shallower level, so a parent
    section includes its subsections. Stopping at the *next* heading instead
    would make every parent look empty, which is how a gate ends up crying wolf.
    """
    found = {}
    matches = list(HEADING_RE.finditer(text))
    for i, match in enumerate(matches):
        level = len(match.group(1))
        end = len(text)
        for following in matches[i + 1:]:
            if len(following.group(1)) <= level:
                end = following.start()
                break
        found.setdefault(match.group(2), (level, text[match.end():end]))
    return found


class TestTitleAndDescription(unittest.TestCase):
    def setUp(self):
        self.lines = readme().splitlines()

    def test_h1_exists(self):
        self.assertTrue([l for l in self.lines if l.startswith("# ")], "no H1 heading")

    def test_h1_is_the_first_heading(self):
        # A badge, if present, goes above it; nothing else may.
        first = next(l for l in self.lines if l.startswith("#"))
        self.assertTrue(first.startswith("# "), f"first heading is not H1: {first!r}")

    def test_h1_under_64_chars(self):
        h1 = next(l for l in self.lines if l.startswith("# "))
        title = h1[2:].strip()
        self.assertLessEqual(len(title), 64, f"H1 is {len(title)} chars, max 64: {title!r}")

    def test_h1_starts_with_action_verb(self):
        h1 = next(l for l in self.lines if l.startswith("# "))
        first_word = h1[2:].strip().split()[0]
        self.assertIn(first_word, ACTION_VERBS, f"H1 should start with an action verb, got {first_word!r}")

    def test_short_description_under_160_chars(self):
        start = next(i for i, l in enumerate(self.lines) if l.startswith("# ")) + 1
        body = []
        for line in self.lines[start:]:
            if line.startswith(("#", ">", "![")):
                break
            if line.strip():
                body.append(line.strip())
        self.assertTrue(body, "no short description after the H1")
        text = " ".join(body)
        self.assertLessEqual(len(text), 160, f"short description is {len(text)} chars, max 160: {text!r}")


class TestRequiredSections(unittest.TestCase):
    def setUp(self):
        self.text = readme()
        self.found = sections(self.text)

    def test_all_thirteen_sections_present(self):
        headings = [h.lower() for h in self.found]
        missing = [s for s in REQUIRED_SECTIONS if not any(s.lower() in h for h in headings)]
        self.assertEqual(missing, [], f"missing required section(s): {missing}")

    def test_no_section_is_an_empty_stub(self):
        # A heading promise with nothing under it is how a README rots. A body
        # that is a real fenced block — a directory tree, a diagram — is content;
        # an empty fence is not.
        empty = []
        for name in REQUIRED_SECTIONS:
            match = next((h for h in self.found if name.lower() in h.lower()), None)
            if match is None:
                continue
            _, body = self.found[match]
            has_text = bool(strip_fences(body).strip())
            has_code = any(fence.strip("` \n\t") for fence in FENCE_RE.findall(body))
            if not (has_text or has_code):
                empty.append(match)
        self.assertEqual(empty, [], f"section(s) with no content: {empty}")

    def test_sections_appear_in_order(self):
        headings = [(m.start(), m.group(2)) for m in HEADING_RE.finditer(self.text)]
        positions = []
        for name in REQUIRED_SECTIONS:
            hit = next((pos for pos, heading in headings if name.lower() in heading.lower()), None)
            if hit is not None:
                positions.append((hit, name))
        ordered = [p for p, _ in positions]
        self.assertEqual(ordered, sorted(ordered),
                         f"required sections out of order: {[n for _, n in positions]}")

    def test_table_of_contents_lists_the_real_headings(self):
        toc = self.found.get("Table of Contents", (2, ""))[1]
        anchors = re.findall(r"\[[^\]]+\]\(#([a-z0-9\-]+)\)", toc)
        self.assertGreaterEqual(len(anchors), 8, "Table of Contents looks empty")
        known = {
            re.sub(r"[^a-z0-9 \-]", "", h.lower()).replace(" ", "-")
            for h in self.found
        }
        dead = [a for a in anchors if a not in known]
        self.assertEqual(dead, [], f"Table of Contents points at headings that do not exist: {dead}")


class TestTags(unittest.TestCase):
    def setUp(self):
        self.tags = sections(readme()).get("Tags", (2, ""))[1]

    def test_tags_section_exists(self):
        self.assertTrue(self.tags, "missing ## Tags section")

    def test_required_tag_keys(self):
        missing = [k for k in REQUIRED_TAG_KEYS if f"**{k}:**" not in self.tags]
        self.assertEqual(missing, [], f"missing required tag(s): {missing}")

    def test_tag_lines_use_bold_key_format(self):
        lines = [l.strip() for l in self.tags.splitlines() if l.strip().startswith("-")]
        self.assertTrue(lines, "Tags section has no bullet lines")
        for line in lines:
            self.assertRegex(line, r"^-\s+\*\*[\w ]+:\*\*\s+.+$", f"bad tag line format: {line!r}")

    def test_industry_is_approved(self):
        match = re.search(r"\*\*Industry:\*\*\s+(.+)", self.tags)
        self.assertIsNotNone(match, "no Industry tag")
        industry = match.group(1).strip()
        self.assertIn(industry, APPROVED_INDUSTRIES, f"Industry {industry!r} not in the approved list")

    def test_title_tag_matches_the_h1(self):
        h1 = next(l[2:].strip() for l in readme().splitlines() if l.startswith("# "))
        match = re.search(r"\*\*Title:\*\*\s+(.+)", self.tags)
        self.assertIsNotNone(match, "no Title tag")
        self.assertEqual(match.group(1).strip(), h1, "Title tag and H1 disagree")


class TestArchitectureDiagram(unittest.TestCase):
    def test_images_directory_has_a_diagram(self):
        self.assertTrue(os.path.isdir(DOCS_IMAGES), "docs/images/ does not exist")
        files = [f for f in os.listdir(DOCS_IMAGES) if not f.startswith(".")]
        self.assertTrue(files, "docs/images/ is empty")
        self.assertTrue(
            any(f.lower().endswith((".svg", ".png", ".jpg", ".jpeg")) for f in files),
            f"no diagram file in docs/images/: {files}",
        )

    def test_the_diagram_is_referenced_with_alt_text(self):
        refs = LINK_RE.findall(strip_fences(readme()))
        images = [(alt, target) for alt, target in refs if target.startswith("docs/images/")]
        self.assertTrue(images, "no docs/images/ diagram is referenced from the README")
        for alt, _ in images:
            self.assertTrue(alt.strip(), "diagram referenced with empty alt text")
            self.assertNotIn(alt.strip().lower(), {"image", "diagram", "screenshot", "figure"},
                             f"non-descriptive alt text: {alt!r}")


class TestLinks(unittest.TestCase):
    def test_internal_links_resolve(self):
        broken = []
        for _, target in LINK_RE.findall(strip_fences(readme())):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            path = target.split("#", 1)[0].split("?", 1)[0]
            if not path:
                continue
            if not os.path.exists(os.path.join(ROOT, path)):
                broken.append(target)
        self.assertEqual(broken, [], f"broken internal link(s): {broken}")

    def test_no_absolute_local_paths(self):
        refs = [t for _, t in LINK_RE.findall(strip_fences(readme()))]
        bad = [t for t in refs if t.startswith(("file://", "/Users/", "~/"))]
        self.assertEqual(bad, [], f"links that only work on the author's machine: {bad}")


class TestRepositorySpecificGates(unittest.TestCase):
    def setUp(self):
        self.text = readme()

    def test_ledger_dependency_is_linked(self):
        # The ledger lives in another repository. This repo ships the consumer
        # side, so vendoring it would make the provenance table a fiction.
        self.assertIn(LEDGER_REPO, self.text, "README does not link the ledger repository")

    def test_deploy_section_names_the_ledger_dependency(self):
        deploy = sections(self.text).get("Deploy", (2, ""))[1]
        self.assertIn("are-immutable-ledger", deploy,
                      "Deploy never says which repository the ledger comes from")

    def test_cluster_companion_link_survives(self):
        self.assertIn(CLUSTER_COMPANION, self.text, "README no longer links the cluster quickstart")

    def test_for_every_script_the_readme_names_a_file_exists(self):
        named = set(re.findall(r"\./([\w.-]+\.(?:sh|py))", self.text))
        self.assertTrue(named, "README names no scripts, which cannot be true")
        missing = [n for n in sorted(named) if not os.path.exists(os.path.join(ROOT, n))]
        self.assertEqual(missing, [], f"README runs script(s) that do not exist: {missing}")

    def test_no_jira_keys_in_a_public_repo(self):
        pattern = re.compile(r"\b(?:INTEL|GPTEINFRA|OCPBUGS)-\d+")
        offenders = []
        for dirpath, dirnames, filenames in os.walk(ROOT):
            dirnames[:] = [d for d in dirnames if d not in {".git", "__pycache__", ".venv"}]
            for name in filenames:
                if not name.endswith((".md", ".py", ".sh", ".yml", ".yaml", ".json", ".sql", ".txt")):
                    continue
                path = os.path.join(dirpath, name)
                for lineno, line in enumerate(read(path).splitlines(), 1):
                    if pattern.search(line):
                        offenders.append(f"{os.path.relpath(path, ROOT)}:{lineno}: {line.strip()}")
        self.assertEqual(offenders, [],
                         "internal ticket key in a public repo; say 'tracked separately':\n"
                         + "\n".join(offenders))


class TestContributing(unittest.TestCase):
    def setUp(self):
        self.assertTrue(os.path.exists(CONTRIBUTING), "CONTRIBUTING.md not found")
        self.text = read(CONTRIBUTING)

    def test_deviations_table_exists(self):
        self.assertIn("Deliberate deviations", self.text, "no deviations section")

    def test_every_deviation_is_decided_or_outstanding(self):
        table = [l for l in self.text.splitlines() if l.startswith("|")]
        self.assertGreaterEqual(len(table), 3, "deviations table has no rows")
        header = table[0]
        self.assertIn("Status", header, "deviations table has no Status column")
        for row in table[2:]:
            cells = [c.strip() for c in row.strip("|").split("|")]
            status = cells[-1].replace("*", "")
            self.assertIn(status, {"Decided", "Outstanding"},
                          f"deviation {cells[0]!r} has status {status!r}; say Decided or Outstanding")


if __name__ == "__main__":
    unittest.main()
