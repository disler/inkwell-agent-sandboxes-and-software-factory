#!/usr/bin/env python3
"""Install and verify the shared Pi custom-model registry.

Both a local factory and a provisioned sandbox use this module.  It reads only
the runtime inference key, writes atomically with mode 0600, and never prints a
credential.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile


RUNTIME_KEY = "OPENROUTER_API_KEY"
PLACEHOLDER = "env:OPENROUTER_API_KEY"
DEFAULT_MODEL = "deepseek/deepseek-v4-flash-0731"
DEFAULT_TEMPLATE = Path(__file__).resolve().parent / "guest" / "models.json.tmpl"
DEFAULT_OUTPUT = Path.home() / ".pi" / "agent" / "models.json"


class RegistryError(RuntimeError):
    """The Pi registry could not be installed or proven usable."""


def _runtime_key(env_file: Path) -> str | None:
    """Return the last literal runtime-key assignment from a dotenv file."""
    try:
        lines = Path(env_file).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return None
    value = None
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        name, separator, candidate = line.partition("=")
        if not separator or name.strip() != RUNTIME_KEY:
            continue
        candidate = candidate.strip()
        if (len(candidate) >= 2 and candidate[0] == candidate[-1]
                and candidate[0] in {"'", '"'}):
            candidate = candidate[1:-1]
        value = candidate or None
    return value


def _load_template(template: Path) -> dict:
    try:
        document = json.loads(Path(template).read_text(encoding="utf-8"))
        provider = document["providers"]["openrouter"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise RegistryError("models template is invalid: %s" % exc) from exc
    if provider.get("apiKey") != PLACEHOLDER:
        raise RegistryError(
            "models template must carry the runtime-key environment placeholder"
        )
    models = provider.get("models")
    if not isinstance(models, list) or not models:
        raise RegistryError("models template declares no OpenRouter models")
    return document


def _write_private_json(output: Path, document: dict) -> None:
    output = Path(output).expanduser()
    if output.is_symlink():
        raise RegistryError("refusing to replace a symbolic link: %s" % output)
    output.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary_name = tempfile.mkstemp(
        prefix=".%s." % output.name,
        dir=str(output.parent),
    )
    temporary = Path(temporary_name)
    try:
        os.fchmod(handle, 0o600)
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(document, stream, indent=2)
            stream.write("\n")
        if output.is_symlink():
            raise RegistryError("refusing to replace a symbolic link: %s" % output)
        os.replace(temporary, output)
        output.chmod(0o600)
    except Exception:
        try:
            os.close(handle)
        except OSError:
            pass
        temporary.unlink(missing_ok=True)
        raise


def install_registry(*, template: Path, env_file: Path, output: Path) -> dict:
    """Install one validated registry, embedding only the runtime key if present."""
    document = _load_template(template)
    runtime_key = _runtime_key(env_file)
    if runtime_key:
        document["providers"]["openrouter"]["apiKey"] = runtime_key
    _write_private_json(output, document)
    return {
        "models": len(document["providers"]["openrouter"]["models"]),
        "credential": "runtime-key" if runtime_key else "environment-placeholder",
    }


def _registry_models(registry: Path) -> set[str]:
    registry = Path(registry).expanduser()
    if registry.is_symlink():
        raise RegistryError("registry must not be a symbolic link: %s" % registry)
    try:
        metadata = registry.stat()
        document = json.loads(registry.read_text(encoding="utf-8"))
        models = document["providers"]["openrouter"]["models"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise RegistryError("registry is missing or invalid: %s" % exc) from exc
    if not stat.S_ISREG(metadata.st_mode):
        raise RegistryError("registry is not a regular file: %s" % registry)
    if stat.S_IMODE(metadata.st_mode) != 0o600:
        raise RegistryError("registry mode must be 0600: %s" % registry)
    if not isinstance(models, list):
        raise RegistryError("registry model list is invalid: %s" % registry)
    return {
        model["id"] for model in models
        if isinstance(model, dict) and isinstance(model.get("id"), str)
    }


def check_registry(*, registry: Path, pi_path: str, expected_model: str) -> None:
    """Prove the private registry parses and its sentinel model loaded in Pi."""
    declared = _registry_models(registry)
    if expected_model not in declared:
        raise RegistryError(
            "expected model %s is not listed in the registry" % expected_model
        )
    try:
        completed = subprocess.run(
            [pi_path, "--list-models"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RegistryError("cannot query pi model catalog: %s" % exc) from exc
    if completed.returncode:
        raise RegistryError("pi --list-models exited %d" % completed.returncode)
    listed = {
        column
        for line in completed.stdout.splitlines()
        for column in line.split()
    }
    if expected_model not in listed:
        raise RegistryError(
            "expected model %s is not listed by pi" % expected_model
        )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="pi_models.py")
    subparsers = parser.add_subparsers(dest="command", required=True)
    install = subparsers.add_parser("install")
    install.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    install.add_argument("--env-file", type=Path, default=Path(".env"))
    install.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    check = subparsers.add_parser("check")
    check.add_argument("--registry", type=Path, default=DEFAULT_OUTPUT)
    check.add_argument("--pi-path", default=os.environ.get("PI_PATH", "pi"))
    check.add_argument("--expected-model", default=DEFAULT_MODEL)
    args = parser.parse_args(argv)
    try:
        if args.command == "install":
            result = install_registry(
                template=args.template,
                env_file=args.env_file,
                output=args.output,
            )
            print(
                "pi models: wrote private registry (%d models; %s)"
                % (result["models"], result["credential"])
            )
        else:
            check_registry(
                registry=args.registry,
                pi_path=args.pi_path,
                expected_model=args.expected_model,
            )
            print("pi models: registry loaded")
    except RegistryError as exc:
        print("pi models: ERROR: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
