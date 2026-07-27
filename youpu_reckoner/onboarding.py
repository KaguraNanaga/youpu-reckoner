"""Interactive first-run credential setup for 有谱 Reckoner."""

from __future__ import annotations

import getpass
import os
import sys
from pathlib import Path
from typing import Callable, Iterable, Mapping

from .config import (
    CREDENTIAL_SPECS,
    credential_config_path,
    credential_status,
    load_credentials,
    save_credentials,
)

InputFunction = Callable[[str], str]
OutputFunction = Callable[[str], None]


def render_credential_status(
    *,
    config_path: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
) -> str:
    path = credential_config_path(config_path, environ=environ)
    lines = [
        "No-key mode: ready (optional credentials are not required for core analysis).",
        f"Credential config: {path}",
        "Optional enhancements:",
    ]
    for status in credential_status(config_path=path, environ=environ):
        marker = "configured" if status.configured else "not configured (optional)"
        source = f" via {status.source}" if status.source else ""
        lines.append(f"- {status.label}: {marker}{source}")
    return "\n".join(lines)


def run_credential_wizard(
    *,
    config_path: str | Path | None = None,
    environ: Mapping[str, str] | None = None,
    input_fn: InputFunction = input,
    secret_input_fn: InputFunction = getpass.getpass,
    output_fn: OutputFunction = print,
    selected_sources: Iterable[str] | None = None,
) -> Path | None:
    environment = os.environ if environ is None else environ
    path = credential_config_path(config_path, environ=environment)
    existing = load_credentials(path)
    updated = dict(existing)
    changed = False

    requested_sources = {
        source.strip().casefold()
        for source in (selected_sources or ())
        if source.strip()
    }
    known_sources = {spec.provider_id for spec in CREDENTIAL_SPECS}
    unknown_sources = requested_sources - known_sources
    if unknown_sources:
        raise ValueError(
            "unknown credential source(s): " + ", ".join(sorted(unknown_sources))
        )
    specs = tuple(
        spec
        for spec in CREDENTIAL_SPECS
        if not requested_sources or spec.provider_id in requested_sources
    )

    output_fn("有谱 Reckoner optional credential setup")
    output_fn("Core no-key mode already works; none of the values below is mandatory.")
    output_fn("Configure only enhanced sources you plan to use; blank input keeps the current value.")
    output_fn("Secrets are entered locally and are never printed by this wizard.")
    output_fn(f"Config file: {path}")
    for spec in specs:
        environment_set = bool(environment.get(spec.environment_variable, "").strip())
        config_set = bool(existing.get(spec.name, "").strip())
        current = (
            "environment"
            if environment_set
            else "config"
            if config_set
            else "missing"
        )
        output_fn("")
        output_fn(f"{spec.label} ({current})")
        output_fn(f"  Purpose: {spec.purpose}")
        output_fn(f"  No-key alternative: {spec.no_key_alternative}")
        output_fn(f"  Request/info: {spec.request_url}")
        output_fn(f"  Environment variable: {spec.environment_variable}")
        prompt = "  New value [Enter=keep, -=remove from config]: "
        value = (secret_input_fn if spec.secret else input_fn)(prompt).strip()
        if not value:
            continue
        if value == "-":
            if spec.name in updated:
                updated.pop(spec.name)
                changed = True
            continue
        updated[spec.name] = value
        changed = updated != existing

    if not changed:
        output_fn("")
        output_fn("No configuration changes were written.")
        output_fn(render_credential_status(config_path=path, environ=environment))
        return None
    saved_path = save_credentials(updated, path)
    output_fn("")
    output_fn(f"Saved credential configuration to {saved_path} with mode 0600.")
    output_fn(render_credential_status(config_path=path, environ=environment))
    return saved_path


def interactive_terminal_available() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()
