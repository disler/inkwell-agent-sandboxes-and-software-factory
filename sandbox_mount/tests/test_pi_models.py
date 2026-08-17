from __future__ import annotations

import json
from pathlib import Path
import stat
import tempfile
import unittest

from sandbox_mount import pi_models


REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / "sandbox_mount" / "guest" / "models.json.tmpl"
EXPECTED_MODEL = "deepseek/deepseek-v4-flash-0731"


class PiModelsTests(unittest.TestCase):
    def test_install_keeps_environment_placeholder_without_runtime_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "home" / ".pi" / "agent" / "models.json"
            pi_models.install_registry(
                template=TEMPLATE,
                env_file=root / ".env",
                output=output,
            )

            document = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(
                document["providers"]["openrouter"]["apiKey"],
                "env:OPENROUTER_API_KEY",
            )
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_install_uses_only_runtime_key_and_never_provisioning_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            env_file = root / ".env"
            env_file.write_text(
                "OPENROUTER_PROVISIONING_KEY=must-not-cross\n"
                "export OPENROUTER_API_KEY='runtime-test-key'\n",
                encoding="utf-8",
            )
            output = root / "models.json"

            pi_models.install_registry(
                template=TEMPLATE,
                env_file=env_file,
                output=output,
            )

            body = output.read_text(encoding="utf-8")
            document = json.loads(body)
            self.assertEqual(
                document["providers"]["openrouter"]["apiKey"],
                "runtime-test-key",
            )
            self.assertNotIn("must-not-cross", body)
            self.assertEqual(stat.S_IMODE(output.stat().st_mode), 0o600)

    def test_check_requires_registry_model_to_appear_in_pi_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output = root / "models.json"
            pi_models.install_registry(
                template=TEMPLATE,
                env_file=root / ".env",
                output=output,
            )
            fake_pi = root / "pi"
            fake_pi.write_text(
                "#!/bin/sh\n"
                "printf 'provider model context\\n'\n"
                "printf 'openrouter deepseek/deepseek-v4-flash-0731 163840\\n'\n",
                encoding="utf-8",
            )
            fake_pi.chmod(0o755)

            pi_models.check_registry(
                registry=output,
                pi_path=str(fake_pi),
                expected_model=EXPECTED_MODEL,
            )

            with self.assertRaisesRegex(pi_models.RegistryError, "not listed"):
                pi_models.check_registry(
                    registry=output,
                    pi_path=str(fake_pi),
                    expected_model="missing/model",
                )

    def test_install_refuses_to_follow_output_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "user-file"
            target.write_text("keep\n", encoding="utf-8")
            output = root / "models.json"
            output.symlink_to(target)

            with self.assertRaisesRegex(pi_models.RegistryError, "symbolic link"):
                pi_models.install_registry(
                    template=TEMPLATE,
                    env_file=root / ".env",
                    output=output,
                )

            self.assertEqual(target.read_text(encoding="utf-8"), "keep\n")

    def test_check_reports_an_invalid_registry_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = Path(tmp) / "models.json"
            registry.write_text(
                json.dumps({"providers": {"openrouter": {"models": 3}}}),
                encoding="utf-8",
            )
            registry.chmod(0o600)

            with self.assertRaisesRegex(pi_models.RegistryError, "list is invalid"):
                pi_models.check_registry(
                    registry=registry,
                    pi_path="pi",
                    expected_model=EXPECTED_MODEL,
                )

    def test_guest_provisioning_uses_the_shared_installer(self):
        provision = (
            REPO / "sandbox_mount" / "guest" / "provision.sh"
        ).read_text(encoding="utf-8")
        self.assertIn("python3 sandbox_mount/pi_models.py install", provision)
        self.assertNotIn('models_json="$(cat "$TMPL")"', provision)


if __name__ == "__main__":
    unittest.main()
