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
UPSTREAM_PROVENANCE_URL = (
    "https://github.com/komako-workshop/" + "digital" + "-oracle"
)
PROVENANCE_FILE = "LICENSE"


class BrandIdentityTests(unittest.TestCase):
    def test_repository_text_has_no_legacy_brand_tokens(self):
        violations: list[str] = []
        for path in ROOT.rglob("*"):
            if not path.is_file() or (
                path.suffix not in TEXT_SUFFIXES and path.name != PROVENANCE_FILE
            ):
                continue
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            if path.name == PROVENANCE_FILE:
                if text.count(UPSTREAM_PROVENANCE_URL) != 1:
                    violations.append(str(path.relative_to(ROOT)))
                    continue
                text = text.replace(UPSTREAM_PROVENANCE_URL, "")
            elif UPSTREAM_PROVENANCE_URL in text:
                violations.append(str(path.relative_to(ROOT)))
                continue
            if any(token in text for token in LEGACY_TOKENS):
                violations.append(str(path.relative_to(ROOT)))
        self.assertEqual(violations, [])

    def test_readmes_keep_provenance_in_license_only(self):
        for readme_name in ("README.md", "README.en.md"):
            readme = (ROOT / readme_name).read_text(encoding="utf-8")
            self.assertNotIn(UPSTREAM_PROVENANCE_URL, readme)
        license_text = (ROOT / PROVENANCE_FILE).read_text(encoding="utf-8")
        self.assertEqual(license_text.count(UPSTREAM_PROVENANCE_URL), 1)

    def test_public_identifiers_are_consistent(self):
        skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
        project = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        interface = (ROOT / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn("name: youpu-reckoner", skill)
        self.assertIn('name = "youpu-reckoner"', project)
        self.assertIn('requires-python = ">=3.10"', project)
        self.assertIn("$youpu-reckoner", interface)

    def test_readme_demo_images_are_checked_in(self):
        readme_images = {
            "README.md": (
                "docs/images/share-card-taiwan.png",
                "docs/images/report-hero.png",
            ),
            "README.en.md": (
                "docs/images/share-card-ukraine-en.png",
                "docs/images/report-hero-ukraine-en.png",
            ),
        }
        for readme_name, image_paths in readme_images.items():
            readme = (ROOT / readme_name).read_text(encoding="utf-8")
            for image_path in image_paths:
                self.assertIn(image_path, readme)
        for image_path in {
            image_path
            for image_paths in readme_images.values()
            for image_path in image_paths
        }:
            payload = (ROOT / image_path).read_bytes()
            self.assertTrue(payload.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertGreater(len(payload), 10_000)

    def test_english_readme_contains_no_chinese_script(self):
        readme = (ROOT / "README.en.md").read_text(encoding="utf-8")
        self.assertNotRegex(readme, r"[\u3400-\u9fff]")


if __name__ == "__main__":
    unittest.main()
