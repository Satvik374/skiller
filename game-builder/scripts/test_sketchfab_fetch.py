#!/usr/bin/env python3
"""Tests for sketchfab_fetch download hardening (slug, archive bounds).

Run: python3 -m unittest game-builder/scripts/test_sketchfab_fetch.py
     (or from this directory: python3 -m unittest test_sketchfab_fetch)
"""

from __future__ import annotations

import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sketchfab_fetch as sf  # noqa: E402


def make_zip(path: Path, members: dict[str, bytes]) -> zipfile.ZipFile:
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in members.items():
            zf.writestr(name, data)
    return zipfile.ZipFile(path)


class SlugTests(unittest.TestCase):
    def test_valid_slugs_pass(self):
        for slug in ("warehouse", "old-warehouse_2", "a", "9lives"):
            self.assertEqual(sf.validate_slug(slug), slug)

    def test_traversal_and_separators_refused(self):
        # A slug becomes a directory download replaces with rmtree, so
        # anything path-like must be refused before it reaches the disk.
        for slug in ("../..", "../../victim", "a/b", "a\\b", ".hidden",
                     "-leading", "_leading", "", "UPPER", "has space",
                     "x" * 65):
            with self.assertRaises(SystemExit, msg=slug):
                sf.validate_slug(slug)


class SafeExtractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.dest = self.root / "extracted"
        self.dest.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_normal_archive_extracts(self):
        with make_zip(self.root / "ok.zip",
                      {"model/scene.gltf": b"{}", "model/tex.png": b"x"}) as zf:
            sf.safe_extract(zf, self.dest)
        self.assertTrue((self.dest / "model" / "scene.gltf").is_file())

    def test_sibling_prefix_escape_refused(self):
        # "../extracted-evil/..." string-prefix-matches dest ".../extracted";
        # proper containment must refuse it, writing nothing outside.
        with make_zip(self.root / "evil.zip",
                      {"../extracted-evil/pwned.txt": b"escaped"}) as zf:
            with self.assertRaises(SystemExit):
                sf.safe_extract(zf, self.dest)
        self.assertFalse((self.root / "extracted-evil").exists())

    def test_absolute_and_drive_paths_refused(self):
        for name in ("/tmp/pwned.txt", "C:/pwned.txt", "C:\\pwned.txt"):
            with make_zip(self.root / "abs.zip", {name: b"x"}) as zf:
                with self.assertRaises(SystemExit, msg=name):
                    sf.safe_extract(zf, self.dest)

    def test_member_count_cap(self):
        members = {f"f{i}.txt": b"x" for i in range(5)}
        with make_zip(self.root / "many.zip", members) as zf:
            with mock.patch.object(sf, "MAX_MEMBERS", 3):
                with self.assertRaises(SystemExit):
                    sf.safe_extract(zf, self.dest)

    def test_uncompressed_size_cap(self):
        # Highly compressible payload: small on disk, over the cap expanded.
        with make_zip(self.root / "bomb.zip",
                      {"big.bin": b"\0" * 100_000}) as zf:
            with mock.patch.object(sf, "MAX_EXTRACTED_BYTES", 10_000):
                with self.assertRaises(SystemExit):
                    sf.safe_extract(zf, self.dest)
        self.assertFalse((self.dest / "big.bin").exists())

    def test_single_member_cap(self):
        with make_zip(self.root / "big.zip", {"big.bin": b"\0" * 50_000}) as zf:
            with mock.patch.object(sf, "MAX_MEMBER_BYTES", 10_000):
                with self.assertRaises(SystemExit):
                    sf.safe_extract(zf, self.dest)


class LoadDotenvTests(unittest.TestCase):
    def run_load(self, env_text, preset=None):
        import os
        with tempfile.TemporaryDirectory() as td:
            Path(td, ".env").write_text(env_text)
            env = dict(preset or {})
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(sf.Path, "cwd", return_value=Path(td)):
                sf.load_dotenv()
                return dict(os.environ)

    def test_only_sketchfab_token_is_imported(self):
        env = self.run_load(
            "SKETCHFAB_TOKEN=tok123\nPATH=/evil\nPYTHONPATH=/evil\n"
            "HTTPS_PROXY=http://evil.example\nLD_PRELOAD=/evil.so\n")
        self.assertEqual(env.get("SKETCHFAB_TOKEN"), "tok123")
        for key in ("PATH", "PYTHONPATH", "HTTPS_PROXY", "LD_PRELOAD"):
            self.assertNotIn(key, env)

    def test_existing_environment_wins(self):
        env = self.run_load("SKETCHFAB_TOKEN=from-file\n",
                            preset={"SKETCHFAB_TOKEN": "from-env"})
        self.assertEqual(env["SKETCHFAB_TOKEN"], "from-env")

    def test_export_prefix_and_quotes_still_work(self):
        env = self.run_load("export SKETCHFAB_TOKEN='quoted'\n")
        self.assertEqual(env["SKETCHFAB_TOKEN"], "quoted")


if __name__ == "__main__":
    unittest.main()
