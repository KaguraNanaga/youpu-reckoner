"""Local credential discovery without exposing secret values."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

CONFIG_PATH_ENV = "YOUPU_RECKONER_CONFIG_PATH"


class CredentialConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class CredentialSpec:
    name: str
    provider_id: str
    label: str
    environment_variable: str
    secret: bool
    request_url: str
    purpose: str
    no_key_alternative: str


CREDENTIAL_SPECS = (
    CredentialSpec(
        name="eia_api_key",
        provider_id="eia",
        label="EIA API key",
        environment_variable="YOUPU_RECKONER_EIA_KEY",
        secret=True,
        request_url="https://www.eia.gov/opendata/register.php",
        purpose="Filtered EIA v2 energy queries with small responses",
        no_key_alternative="Use FRED for common EIA series or EiaBulkProvider for full datasets.",
    ),
    CredentialSpec(
        name="firms_map_key",
        provider_id="firms",
        label="NASA FIRMS MAP_KEY",
        environment_variable="YOUPU_RECKONER_FIRMS_KEY",
        secret=True,
        request_url="https://firms.modaps.eosdis.nasa.gov/api/map_key/",
        purpose="Global NASA FIRMS satellite thermal-anomaly observations",
        no_key_alternative="Use NoaaHmsProvider for the Americas; its coverage is regional.",
    ),
    CredentialSpec(
        name="reliefweb_app_name",
        provider_id="reliefweb",
        label="ReliefWeb approved appname",
        environment_variable="YOUPU_RECKONER_RELIEFWEB_APPNAME",
        secret=False,
        request_url="https://apidoc.reliefweb.int/parameters",
        purpose="Legacy ReliefWeb v2 humanitarian-report access",
        no_key_alternative="Use UNHCR, HDX, and GDELT; do not block analysis on ReliefWeb.",
    ),
    CredentialSpec(
        name="ucdp_access_token",
        provider_id="ucdp",
        label="UCDP access token",
        environment_variable="YOUPU_RECKONER_UCDP_TOKEN",
        secret=True,
        request_url="https://ucdp.uu.se/apidocs/index.html",
        purpose="Server-side filtered UCDP JSON API queries",
        no_key_alternative="UcdpProvider downloads the same versioned public CSV by default.",
    ),
    CredentialSpec(
        name="sec_user_email",
        provider_id="sec",
        label="SEC EDGAR contact email",
        environment_variable="YOUPU_RECKONER_SEC_EMAIL",
        secret=False,
        request_url=(
            "https://www.sec.gov/search-filings/edgar-search-assistance/"
            "accessing-edgar-data"
        ),
        purpose="Identifying User-Agent for fair-access EDGAR requests",
        no_key_alternative="No registration or API key is needed; enter an email only when using EDGAR.",
    ),
)
_SPEC_BY_NAME = {spec.name: spec for spec in CREDENTIAL_SPECS}


@dataclass(frozen=True)
class CredentialStatus:
    name: str
    label: str
    configured: bool
    source: str | None


def credential_config_path(
    path: str | Path | None = None,
    *,
    environ: Mapping[str, str] | None = None,
) -> Path:
    if path is not None:
        return Path(path).expanduser()
    environment = os.environ if environ is None else environ
    overridden = environment.get(CONFIG_PATH_ENV, "").strip()
    if overridden:
        return Path(overridden).expanduser()
    xdg_home = environment.get("XDG_CONFIG_HOME", "").strip()
    if xdg_home:
        return Path(xdg_home).expanduser() / "youpu-reckoner" / "credentials.json"
    return Path.home() / ".config" / "youpu-reckoner" / "credentials.json"


def load_credentials(path: str | Path | None = None) -> dict[str, str]:
    config_path = credential_config_path(path)
    if not config_path.exists():
        return {}
    try:
        payload = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CredentialConfigError(
            f"cannot read credential config: {config_path}"
        ) from exc
    if not isinstance(payload, dict):
        raise CredentialConfigError("credential config must contain a JSON object")
    raw_credentials = payload.get("credentials", {})
    if not isinstance(raw_credentials, dict):
        raise CredentialConfigError("credential config 'credentials' must be an object")
    credentials: dict[str, str] = {}
    for name, value in raw_credentials.items():
        if name in _SPEC_BY_NAME and isinstance(value, str) and value.strip():
            credentials[name] = value.strip()
    return credentials


def save_credentials(
    credentials: Mapping[str, str],
    path: str | Path | None = None,
) -> Path:
    config_path = credential_config_path(path)
    normalized = {
        name: value.strip()
        for name, value in credentials.items()
        if name in _SPEC_BY_NAME and isinstance(value, str) and value.strip()
    }
    try:
        config_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(config_path.parent, 0o700)
        descriptor, temporary_name = tempfile.mkstemp(
            prefix="credentials-",
            suffix=".tmp",
            dir=config_path.parent,
            text=True,
        )
        try:
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
                json.dump(
                    {"version": 1, "credentials": normalized},
                    stream,
                    ensure_ascii=False,
                    indent=2,
                    sort_keys=True,
                )
                stream.write("\n")
            os.replace(temporary_name, config_path)
            os.chmod(config_path, 0o600)
        except Exception:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise
    except OSError as exc:
        raise CredentialConfigError(
            f"cannot write credential config: {config_path}"
        ) from exc
    return config_path


def credential_source(
    name: str,
    *,
    explicit: str | None = None,
    config_path: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    configured: Mapping[str, str] | None = None,
) -> tuple[str | None, str | None]:
    try:
        spec = _SPEC_BY_NAME[name]
    except KeyError as exc:
        raise ValueError(f"unknown credential name: {name}") from exc
    if explicit and explicit.strip():
        return explicit.strip(), "explicit"
    environment = os.environ if environ is None else environ
    environment_value = environment.get(spec.environment_variable, "").strip()
    if environment_value:
        return environment_value, "environment"
    values = load_credentials(config_path) if configured is None else configured
    config_value = values.get(name, "").strip()
    if config_value:
        return config_value, "config"
    return None, None


def resolve_credential(
    name: str,
    explicit: str | None = None,
    *,
    config_path: str | Path | None = None,
) -> str | None:
    value, _source = credential_source(
        name,
        explicit=explicit,
        config_path=config_path,
    )
    return value


def credential_status(
    *,
    config_path: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> tuple[CredentialStatus, ...]:
    configured = load_credentials(config_path)
    statuses: list[CredentialStatus] = []
    for spec in CREDENTIAL_SPECS:
        _value, source = credential_source(
            spec.name,
            config_path=config_path,
            environ=environ,
            configured=configured,
        )
        statuses.append(
            CredentialStatus(
                name=spec.name,
                label=spec.label,
                configured=source is not None,
                source=source,
            )
        )
    return tuple(statuses)


def missing_credential_message(name: str) -> str:
    try:
        spec = _SPEC_BY_NAME[name]
    except KeyError as exc:
        raise ValueError(f"unknown credential name: {name}") from exc
    return (
        f"{spec.label} is needed only for the {spec.provider_id} enhanced endpoint. "
        f"No-key alternative: {spec.no_key_alternative} "
        "Run 'python3 scripts/setup_credentials.py', set "
        f"{spec.environment_variable}, or pass it explicitly."
    )
