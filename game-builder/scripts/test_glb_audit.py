import base64
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPTS))

import glb_audit  # noqa: E402


def png_header(width: int, height: int) -> bytes:
    """Smallest PNG that still has a readable IHDR size (image_dims needs 24 bytes)."""
    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = (
        struct.pack(">I", 13)
        + b"IHDR"
        + struct.pack(">II", width, height)
        + b"\x08\x06\x00\x00\x00"
    )
    return signature + ihdr + b"\x00\x00\x00\x00"


def data_uri(mime: str, blob: bytes) -> str:
    return f"data:{mime};base64," + base64.b64encode(blob).decode("ascii")


def write_embedded_gltf(path: Path, texture_size: int = 2048) -> None:
    times = struct.pack("<2f", 0.0, 1.0)
    translations = struct.pack("<6f", 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    blob = times + translations
    gltf = {
        "asset": {"version": "2.0"},
        "buffers": [{"byteLength": len(blob), "uri": data_uri("application/octet-stream", blob)}],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(times)},
            {"buffer": 0, "byteOffset": len(times), "byteLength": len(translations)},
        ],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 2, "type": "SCALAR", "min": [0.0], "max": [1.0]},
            {"bufferView": 1, "componentType": 5126, "count": 2, "type": "VEC3"},
        ],
        "nodes": [{"name": "root"}],
        "images": [
            {"name": "wall", "uri": data_uri("image/png", png_header(texture_size, texture_size))}
        ],
        "textures": [{"source": 0}],
        "animations": [
            {
                "name": "Idle",
                "channels": [{"sampler": 0, "target": {"node": 0, "path": "translation"}}],
                "samplers": [{"input": 0, "output": 1}],
            }
        ],
    }
    path.write_text(json.dumps(gltf), encoding="utf-8")


class EmbeddedGltfAuditTest(unittest.TestCase):
    def test_data_uri_buffer_animation_has_its_real_duration(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "embedded.gltf"
            write_embedded_gltf(path)

            report = glb_audit.audit(path, loop_check=True)

            self.assertEqual(report.errors, [])
            self.assertEqual(len(report.animations), 1)
            self.assertAlmostEqual(report.animations[0]["duration"], 1.0)
            self.assertTrue(report.animations[0]["loops"])

    def test_data_uri_image_is_measured_and_can_breach_the_texture_budget(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "embedded.gltf"
            write_embedded_gltf(path, texture_size=2048)

            report = glb_audit.audit(path)
            glb_audit.check(report, glb_audit.BUDGETS["prop"])

            self.assertEqual(report.texture_max, 2048)
            self.assertEqual(report.images[0]["width"], 2048)
            self.assertGreater(report.images[0]["bytes"], 0)
            self.assertFalse(report.ok)
            self.assertIn("texture 2048px > 1024px", report.errors)
            self.assertFalse(any("unresolved" in w for w in report.warnings))


if __name__ == "__main__":
    unittest.main()
