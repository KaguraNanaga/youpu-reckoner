from __future__ import annotations

import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from youpu_reckoner.config import (
    credential_source,
    credential_status,
    load_credentials,
    resolve_credential,
    save_credentials,
)
from youpu_reckoner.onboarding import render_credential_status, run_credential_wizard
from youpu_reckoner.providers.edgar import EdgarProvider
from youpu_reckoner.providers.eia import EiaProvider, EiaQuery
from youpu_reckoner.providers.firms import FirmsProvider
from youpu_reckoner.providers.reliefweb import ReliefWebProvider
from youpu_reckoner.providers.ucdp import UcdpProvider


class FakeJsonClient:
    def __init__(self):
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return {"response": {"total": "0", "data": []}}


class CredentialConfigTests(unittest.TestCase):
    def test_saves_private_json_and_loads_known_values(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "credentials.json"
            save_credentials(
                {
                    "eia_api_key": "eia-secret",
                    "sec_user_email": "person@example.com",
                    "unknown": "ignored",
                },
                path,
            )
            self.assertEqual(
                load_credentials(path),
                {
                    "eia_api_key": "eia-secret",
                    "sec_user_email": "person@example.com",
                },
            )
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_priority_is_explicit_then_environment_then_config(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "credentials.json"
            save_credentials({"eia_api_key": "from-config"}, path)
            value, source = credential_source(
                "eia_api_key",
                explicit="from-explicit",
                config_path=path,
                environ={"YOUPU_RECKONER_EIA_KEY": "from-env"},
            )
            self.assertEqual((value, source), ("from-explicit", "explicit"))
            value, source = credential_source(
                "eia_api_key",
                config_path=path,
                environ={"YOUPU_RECKONER_EIA_KEY": "from-env"},
            )
            self.assertEqual((value, source), ("from-env", "environment"))
            value, source = credential_source(
                "eia_api_key", config_path=path, environ={}
            )
            self.assertEqual((value, source), ("from-config", "config"))

    def test_status_does_not_render_secret_values(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "credentials.json"
            save_credentials({"eia_api_key": "do-not-print"}, path)
            rendered = render_credential_status(config_path=path, environ={})
            self.assertIn("No-key mode: ready", rendered)
            self.assertIn("EIA API key: configured via config", rendered)
            self.assertNotIn("do-not-print", rendered)
            statuses = credential_status(config_path=path, environ={})
            self.assertTrue(statuses[0].configured)

    def test_wizard_writes_all_local_values_without_echoing_secrets(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "credentials.json"
            secret_answers = iter(("eia-secret", "firms-secret", "ucdp-secret"))
            visible_answers = iter(("approved-app", "person@example.com"))
            output: list[str] = []
            saved = run_credential_wizard(
                config_path=path,
                environ={},
                input_fn=lambda _prompt: next(visible_answers),
                secret_input_fn=lambda _prompt: next(secret_answers),
                output_fn=output.append,
            )
            self.assertEqual(saved, path)
            configured = load_credentials(path)
            self.assertEqual(configured["firms_map_key"], "firms-secret")
            self.assertEqual(configured["reliefweb_app_name"], "approved-app")
            rendered_output = "\n".join(output)
            self.assertIn("有谱 Reckoner optional credential setup", rendered_output)
            self.assertNotIn("eia-secret", rendered_output)
            self.assertNotIn("ucdp-secret", rendered_output)

    def test_wizard_can_limit_setup_to_one_optional_source(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "credentials.json"
            output: list[str] = []
            saved = run_credential_wizard(
                config_path=path,
                environ={},
                selected_sources=("sec",),
                input_fn=lambda _prompt: "person@example.com",
                output_fn=output.append,
            )
            self.assertEqual(saved, path)
            self.assertEqual(
                load_credentials(path),
                {"sec_user_email": "person@example.com"},
            )
            rendered = "\n".join(output)
            self.assertIn("Core no-key mode already works", rendered)
            self.assertIn("No-key alternative", rendered)
            self.assertNotIn("Filtered EIA v2 energy queries", rendered)

    def test_wizard_rejects_unknown_optional_source(self):
        with self.assertRaisesRegex(ValueError, "unknown credential source"):
            run_credential_wizard(
                config_path="/nonexistent/youpu-reckoner-test.json",
                environ={},
                selected_sources=("unknown",),
                output_fn=lambda _value: None,
            )

    def test_providers_resolve_saved_credentials(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "credentials.json"
            save_credentials(
                {
                    "eia_api_key": "eia-key",
                    "firms_map_key": "firms-key",
                    "reliefweb_app_name": "approved-app",
                    "ucdp_access_token": "ucdp-token",
                    "sec_user_email": "person@example.com",
                },
                path,
            )
            with patch.dict("os.environ", {}, clear=True):
                fake = FakeJsonClient()
                EiaProvider(http_client=fake, config_path=str(path)).get_data(
                    EiaQuery("route", ("value",))
                )
                assert fake.calls[0][1] is not None
                self.assertEqual(fake.calls[0][1]["api_key"], "eia-key")
                self.assertEqual(
                    FirmsProvider(http_client=FakeJsonClient(), config_path=str(path)).map_key,
                    "firms-key",
                )
                self.assertEqual(
                    ReliefWebProvider(
                        http_client=FakeJsonClient(), config_path=str(path)
                    ).app_name,
                    "approved-app",
                )
                ucdp = UcdpProvider(config_path=str(path))
                self.assertEqual(
                    ucdp.http_client.headers["x-ucdp-access-token"], "ucdp-token"
                )
                edgar = EdgarProvider(config_path=str(path))
                self.assertIn("person@example.com", edgar.http_client.headers["User-Agent"])

    def test_resolve_unknown_or_missing_value(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            path = Path(temporary_directory) / "missing.json"
            with patch.dict("os.environ", {}, clear=True):
                self.assertIsNone(resolve_credential("eia_api_key", config_path=path))
            with self.assertRaises(ValueError):
                resolve_credential("does_not_exist", config_path=path)


if __name__ == "__main__":
    unittest.main()
