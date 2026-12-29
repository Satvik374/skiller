#!/usr/bin/env python3
"""Validate every skill in this repository.

A skill is a top-level directory containing a SKILL.md. For each one this
checks, using only the standard library:

- frontmatter exists, ``name`` matches the directory and is a valid slug,
  ``description`` is present and within the Agent Skills length limit, and
  no unknown top-level frontmatter keys sneak in;
- every ``references/...`` and ``scripts/...`` path the SKILL.md tells the
  agent to read or run actually exists (these ship with the skill, so a
  missing one is a broken skill); ``assets/...`` paths are warnings only,
  because they are often outputs the skill creates in the user's project;
- local Markdown links in SKILL.md resolve;
- files under references/, scripts/ and assets/ that SKILL.md never
  mentions (warnings — dead weight the agent will never load);
- Python scripts compile;
- no credential-shaped strings anywhere in the skill's text files;
- the root README catalogues every skill and links only to real ones.

Usage: python3 tools/validate_skills.py [repo-root] [--strict]
Exit code 1 when there are errors (or warnings, with --strict), else 0.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ALLOWED_KEYS = {"name", "description", "compatibility", "metadata",
                "allowed-tools", "license"}
MAX_DESCRIPTION = 1024  # Agent Skills spec limit
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
REF_RE = re.compile(r"(references|scripts|assets)/[\w./-]+")
LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
SECRET_RES = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]
TEXT_SUFFIXES = {".md", ".py", ".js", ".sh", ".html", ".json", ".txt",
                 ".yaml", ".yml", ".toml"}


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warnings: list[str] = []

    def error(self, where: str, message: str) -> None:
        self.errors.append(f"{where}: {message}")

    def warn(self, where: str, message: str) -> None:
        self.warnings.append(f"{where}: {message}")


def parse_frontmatter(text: str) -> dict[str, str] | None:
    """Parse the small YAML subset skill frontmatter uses.

    Handles ``key: value``, folded/literal blocks (``>-``, ``>``, ``|``)
    and nested mappings (kept as raw text under their parent key).
    Returns None when there is no frontmatter block.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    fields: dict[str, str] = {}
    key: str | None = None
    block = False
    for line in lines[1:]:
        if line.strip() == "---":
            return fields
        match = re.match(r"^([A-Za-z][\w-]*):\s?(.*)$", line)
        if match and not line.startswith((" ", "\t")):
            key, value = match.group(1), match.group(2).strip()
            block = value in (">-", ">", "|-", "|")
            fields[key] = "" if block else value
        elif key is not None and line.strip():
            fields[key] = (fields[key] + " " + line.strip()).strip()
    return None  # unterminated frontmatter


def check_skill(skill_dir: Path, report: Report) -> None:
    name = skill_dir.name
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")

    fields = parse_frontmatter(text)
    if fields is None:
        report.error(name, "SKILL.md has no (terminated) frontmatter block")
        fields = {}
    for key in fields:
        if key not in ALLOWED_KEYS:
            report.warn(name, f"unknown frontmatter key {key!r}")
    declared = fields.get("name", "").strip("\"'")
    if declared != name:
        report.error(name, f"frontmatter name {declared!r} != directory name")
    if not NAME_RE.match(name) or len(name) > 64:
        report.error(name, "directory name is not a valid skill slug")
    description = fields.get("description", "")
    if len(description) < 20:
        report.error(name, "description is missing or too short to trigger on")
    elif len(description) > MAX_DESCRIPTION:
        report.error(
            name,
            f"description is {len(description)} chars "
            f"(limit {MAX_DESCRIPTION}); agents may truncate or reject it",
        )

    mentioned = {m.group(0).rstrip(".,)") for m in REF_RE.finditer(text)}
    for rel in sorted(mentioned):
        if (skill_dir / rel).exists():
            continue
        if rel.startswith("assets/"):
            report.warn(name, f"assets path {rel} not in repo "
                              "(fine if the skill creates it as output)")
        else:
            report.error(name, f"SKILL.md references missing file {rel}")
    for match in LINK_RE.finditer(text):
        target = match.group(1).split("#")[0]
        if not target or "://" in target or target.startswith("mailto:"):
            continue
        if not (skill_dir / target).exists():
            report.error(name, f"broken local link {target}")

    for sub in ("references", "scripts", "assets"):
        folder = skill_dir / sub
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            rel = path.relative_to(skill_dir).as_posix()
            if rel not in mentioned and rel not in text:
                report.warn(name, f"{rel} is never mentioned in SKILL.md")

    for path in sorted(skill_dir.rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        rel = path.relative_to(skill_dir).as_posix()
        if path.suffix == ".py":
            try:
                compile(path.read_text(encoding="utf-8"), rel, "exec")
            except SyntaxError as exc:
                report.error(name, f"{rel} does not compile: {exc.msg} "
                                   f"(line {exc.lineno})")
        if path.suffix in TEXT_SUFFIXES:
            body = path.read_text(encoding="utf-8", errors="replace")
            for pattern in SECRET_RES:
                if pattern.search(body):
                    report.error(name, f"{rel} contains a credential-shaped "
                                       "string; remove and rotate it")
                    break


def check_readme(root: Path, skills: list[str], report: Report) -> None:
    readme = root / "README.md"
    if not readme.is_file():
        report.error("README.md", "missing")
        return
    text = readme.read_text(encoding="utf-8")
    for skill in skills:
        if f"{skill}/SKILL.md" not in text:
            report.error("README.md", f"does not catalogue {skill}")
    for match in LINK_RE.finditer(text):
        target = match.group(1).split("#")[0]
        if target and "://" not in target and not (root / target).exists():
            report.error("README.md", f"broken local link {target}")


def validate(root: Path) -> Report:
    report = Report()
    skills = sorted(p.parent.name for p in root.glob("*/SKILL.md"))
    if not skills:
        report.error(str(root), "no skills found (no */SKILL.md)")
    for skill in skills:
        check_skill(root / skill, report)
    check_readme(root, skills, report)
    return report


def main(argv: list[str]) -> int:
    strict = "--strict" in argv
    args = [a for a in argv if a != "--strict"]
    root = Path(args[0]).resolve() if args else Path(__file__).resolve().parent.parent
    report = validate(root)
    for warning in report.warnings:
        print(f"warning: {warning}")
    for error in report.errors:
        print(f"error: {error}")
    skills = len(list(root.glob("*/SKILL.md")))
    print(f"{skills} skill(s), {len(report.errors)} error(s), "
          f"{len(report.warnings)} warning(s)")
    if report.errors or (strict and report.warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
