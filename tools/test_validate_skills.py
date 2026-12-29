"""Tests for validate_skills.py. Run: python3 -m unittest discover -s tools"""

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from validate_skills import parse_frontmatter, validate  # noqa: E402

GOOD = """---
name: demo-skill
description: >-
  Does a demo thing. Use when a demo is needed, when testing the validator,
  or when checking that folded descriptions parse correctly end to end.
metadata:
  version: "1"
---

# demo-skill

Read `references/guide.md`, run `scripts/run.py`, write `assets/out.json`.
"""


def make_repo(root: Path, skill_md: str = GOOD, readme: str | None = None,
              files: dict[str, str] | None = None) -> Path:
    skill = root / "demo-skill"
    (skill / "references").mkdir(parents=True)
    (skill / "scripts").mkdir()
    (skill / "SKILL.md").write_text(skill_md)
    (skill / "references" / "guide.md").write_text("# guide\n")
    (skill / "scripts" / "run.py").write_text("print('ok')\n")
    for rel, body in (files or {}).items():
        path = skill / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    (root / "README.md").write_text(
        readme if readme is not None
        else "# skills\n\n- [demo-skill](demo-skill/SKILL.md) — demo.\n")
    return root


class ValidateSkillsTest(unittest.TestCase):
    def run_validate(self, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            return validate(make_repo(Path(tmp), **kwargs))

    def test_good_skill_passes_with_assets_warning_only(self):
        report = self.run_validate()
        self.assertEqual(report.errors, [])
        # assets/out.json is an output the skill creates: warning, not error.
        self.assertTrue(any("assets/out.json" in w for w in report.warnings))

    def test_missing_reference_is_an_error(self):
        # The exact defect this validator was written for: SKILL.md telling
        # the agent to read references/ files that do not exist.
        report = self.run_validate(
            skill_md=GOOD.replace("references/guide.md",
                                  "references/missing.md"))
        self.assertTrue(any("references/missing.md" in e
                            for e in report.errors))

    def test_name_mismatch_is_an_error(self):
        report = self.run_validate(
            skill_md=GOOD.replace("name: demo-skill", "name: other-name"))
        self.assertTrue(any("frontmatter name" in e for e in report.errors))

    def test_missing_frontmatter_is_an_error(self):
        report = self.run_validate(skill_md="# no frontmatter\n")
        self.assertTrue(any("frontmatter" in e for e in report.errors))

    def test_overlong_description_is_an_error(self):
        report = self.run_validate(
            skill_md=GOOD.replace("Does a demo thing.", "word " * 300))
        self.assertTrue(any("description is" in e for e in report.errors))

    def test_broken_script_is_an_error(self):
        report = self.run_validate(files={"scripts/run.py": "def broken(:\n"})
        self.assertTrue(any("does not compile" in e for e in report.errors))

    def test_credential_shaped_string_is_an_error(self):
        report = self.run_validate(
            files={"references/guide.md": "key: sk-" + "a" * 24 + "\n"})
        self.assertTrue(any("credential-shaped" in e for e in report.errors))

    def test_unmentioned_file_is_a_warning(self):
        report = self.run_validate(files={"references/orphan.md": "# x\n"})
        self.assertEqual(report.errors, [])
        self.assertTrue(any("orphan.md" in w for w in report.warnings))

    def test_readme_must_catalogue_every_skill(self):
        report = self.run_validate(readme="# skills\n")
        self.assertTrue(any("does not catalogue" in e for e in report.errors))

    def test_broken_local_link_is_an_error(self):
        report = self.run_validate(
            skill_md=GOOD + "\nSee [the guide](references/nope.md).\n")
        self.assertTrue(any("broken local link" in e for e in report.errors))


class ParseFrontmatterTest(unittest.TestCase):
    def test_folded_description_and_nested_metadata(self):
        fields = parse_frontmatter(GOOD)
        self.assertEqual(fields["name"], "demo-skill")
        self.assertIn("folded descriptions parse", fields["description"])
        self.assertIn('version: "1"', fields["metadata"])

    def test_no_frontmatter_returns_none(self):
        self.assertIsNone(parse_frontmatter("# title\n"))
        self.assertIsNone(parse_frontmatter("---\nname: x\n"))


if __name__ == "__main__":
    unittest.main()
