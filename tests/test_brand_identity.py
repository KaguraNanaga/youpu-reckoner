from __future__ import annotations

from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = {".deps", ".pytest_cache", "__pycache__", "build", "dist"}
TEXT_SUFFIXES = {".md", ".py", ".toml", ".yaml", ".yml", ".json", ".txt"}
LEGACY_TOKENS = (
    "digital" + "-oracle",
    "digital" + "_oracle",
    "Digital" + " Oracle",
    "DIGITAL" + "_ORACLE",
)


class BrandIdentityTests(unittest.TestCase):
    def test_repository_text_has_no_legacy_brand_tokens(self):
        violations: list[str] = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or path.suffix not in TEXT_SUFFIXES:
                continue
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if any(token in text for token in LEGACY_TOKENS):
                violations.append(str(path.relative_to(ROOT)))
        self.assertEqual(violations, [])

    def test_public_identifiers_are_consistent(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        interface = (ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("name: youpu-reckoner", skill)
        self.assertIn('name = "youpu-reckoner"', project)
        self.assertIn("$youpu-reckoner", interface)


if __name__ == "__main__":
    unittest.main()
