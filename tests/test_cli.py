import json
import os
import pathlib
import tempfile
import unittest
from unittest import mock

from click.testing import CliRunner

from portainer_utils.cli import cli
from portainer_utils.const import *


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runner = CliRunner()

    def test_version_plaintext_and_json(self) -> None:
        res_text = self.runner.invoke(cli, ["--no-config", "version"], env={})
        self.assertEqual(res_text.exit_code, 0)
        self.assertEqual(res_text.output.strip(), f"{APP_NAME} {APP_VERSION}")

        res_json = self.runner.invoke(cli, ["--no-config", "--json", "version"], env={})
        self.assertEqual(res_json.exit_code, 0)
        self.assertEqual(
            json.loads(res_json.output),
            {"name": APP_NAME, "version": APP_VERSION},
        )

        res_json_after = self.runner.invoke(cli, ["--no-config", "version", "--json"], env={})
        self.assertEqual(res_json_after.exit_code, 0)
        self.assertEqual(
            json.loads(res_json_after.output),
            {"name": APP_NAME, "version": APP_VERSION},
        )

        res_override = self.runner.invoke(cli, ["--no-config", "--json", "version", "--no-json"], env={})
        self.assertEqual(res_override.exit_code, 0)
        self.assertEqual(res_override.output.strip(), f"{APP_NAME} {APP_VERSION}")

    def test_help_plaintext_and_json(self) -> None:
        res_text = self.runner.invoke(cli, ["--no-config", "help"], env={})
        self.assertEqual(res_text.exit_code, 0)
        for expected in ("version", "help", "app", "stack-redeploy"):
            self.assertIn(expected, res_text.output)

        res_json = self.runner.invoke(cli, ["--no-config", "--json", "help"], env={})
        self.assertEqual(res_json.exit_code, 0)
        data = json.loads(res_json.output)
        self.assertEqual(data["name"], APP_NAME)
        command_names = [cmd["name"] for cmd in data["commands"]]
        self.assertEqual(command_names, ["version", "help", "app", "stack-redeploy"])

        res_json_after = self.runner.invoke(cli, ["--no-config", "help", "--json"], env={})
        self.assertEqual(res_json_after.exit_code, 0)
        self.assertEqual(json.loads(res_json_after.output)["name"], APP_NAME)

    def test_help_matches_terminal_width(self) -> None:
        with mock.patch(
            "portainer_utils.cli.shutil.get_terminal_size",
            return_value=os.terminal_size((140, 24)),
        ):
            res_wide = self.runner.invoke(cli, ["--no-config", "help"], env={})

        self.assertEqual(res_wide.exit_code, 0)
        self.assertTrue(any(len(line) > 80 for line in res_wide.output.splitlines()))

    def test_help_short_question_mark_flag(self) -> None:
        for args in (
            ["-?"],
            ["version", "-?"],
            ["stack-redeploy", "-?"],
            ["app", "-?"],
        ):
            res = self.runner.invoke(cli, args, env={})
            self.assertEqual(res.exit_code, 0, msg=f"Failed for {args!r}")
            self.assertIn("Usage:", res.output)

    def test_config_and_no_config_behavior(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            rc_path = pathlib.Path(tmpdir) / ".portainerutilsrc"
            custom_path = pathlib.Path(tmpdir) / "custom.rc"
            bad_path = pathlib.Path(tmpdir) / "bad.rc"
            orig_cwd = os.getcwd()
            try:
                os.chdir(tmpdir)

                # Omitted and missing -> does nothing (json defaults to False).
                res = self.runner.invoke(cli, ["version"], env={})
                self.assertEqual(res.exit_code, 0)
                self.assertEqual(res.output.strip(), f"{APP_NAME} {APP_VERSION}")

                # Explicit --config without value and missing -> fails.
                res = self.runner.invoke(cli, ["version", "--config"], env={})
                self.assertNotEqual(res.exit_code, 0)
                self.assertIn("Config file not found", res.output)

                # Create .portainerutilsrc with json = true.
                rc_path.write_text("[portainer]\njson = true\n", encoding="utf-8")

                # Omitted and exists -> loads it.
                res = self.runner.invoke(cli, ["version"], env={})
                self.assertEqual(res.exit_code, 0)
                self.assertEqual(
                    json.loads(res.output),
                    {"name": APP_NAME, "version": APP_VERSION},
                )

                # --no-config -> ignores existing .portainerutilsrc.
                res = self.runner.invoke(cli, ["version", "--no-config"], env={})
                self.assertEqual(res.exit_code, 0)
                self.assertEqual(res.output.strip(), f"{APP_NAME} {APP_VERSION}")

                # Explicit --config without value and exists -> loads it.
                res = self.runner.invoke(cli, ["version", "--config"], env={})
                self.assertEqual(res.exit_code, 0)
                self.assertEqual(
                    json.loads(res.output),
                    {"name": APP_NAME, "version": APP_VERSION},
                )

                # Explicit --config with valid custom path -> loads it.
                custom_path.write_text("[portainer]\njson = false\n", encoding="utf-8")
                res = self.runner.invoke(cli, ["version", "--config", str(custom_path)], env={})
                self.assertEqual(res.exit_code, 0)
                self.assertEqual(res.output.strip(), f"{APP_NAME} {APP_VERSION}")

                # Explicit --config with missing custom path -> fails.
                res = self.runner.invoke(cli, ["version", "--config", "missing.rc"], env={})
                self.assertNotEqual(res.exit_code, 0)
                self.assertIn("Config file not found", res.output)

                # Explicit --config with malformed INI -> fails.
                bad_path.write_text("not an ini header\n", encoding="utf-8")
                res = self.runner.invoke(cli, ["version", "--config", str(bad_path)], env={})
                self.assertNotEqual(res.exit_code, 0)

                # Malformed .portainerutilsrc with --config (no value) -> fails.
                rc_path.write_text("not an ini header\n", encoding="utf-8")
                res = self.runner.invoke(cli, ["version", "--config"], env={})
                self.assertNotEqual(res.exit_code, 0)
            finally:
                os.chdir(orig_cwd)

    def test_app_command_runs_flask_server(self) -> None:
        fake_flask = mock.MagicMock()
        with mock.patch("portainer_utils.app.create_app", return_value=fake_flask) as mock_create:
            res = self.runner.invoke(
                cli,
                ["--no-config", "app", "0.0.0.0", "--port", "8080"],
                env={},
            )
        self.assertEqual(res.exit_code, 0)
        self.assertTrue(mock_create.call_args.kwargs["settings"].json_output)
        fake_flask.run.assert_called_once_with(host="0.0.0.0", port=8080, debug=True)

        with mock.patch("portainer_utils.app.create_app", return_value=fake_flask) as mock_create:
            res = self.runner.invoke(
                cli,
                ["--no-config", "app", "--no-json"],
                env={},
            )
        self.assertEqual(res.exit_code, 0)
        self.assertFalse(mock_create.call_args.kwargs["settings"].json_output)

    def test_stack_redeploy_cli_calls_command_regardless_of_option_order(self) -> None:
        fake_result = {"Id": 7, "Name": "web", "EndpointId": 2}
        with mock.patch("portainer_utils.cli.redeploy_stack", return_value=fake_result) as mock_redeploy:
            res = self.runner.invoke(
                cli,
                [
                    "--url",
                    "https://portainer.example.com",
                    "stack-redeploy",
                    "web",
                    "--no-config",
                    "--token",
                    "ptr_tok",
                    "--timeout",
                    "15",
                    "--no-verify-ssl",
                    "--endpoint",
                    "prod",
                    "--prune",
                    "--no-pull-image",
                ],
                env={EnvVar.JSON: "false"},
            )

        self.assertEqual(res.exit_code, 0)
        self.assertEqual(
            res.output.strip(),
            "Redeployed stack 'web' (id=7, endpointId=2).",
        )
        args, kwargs = mock_redeploy.call_args
        settings = args[0]
        self.assertEqual(settings.url, "https://portainer.example.com")
        self.assertEqual(settings.token, "ptr_tok")
        self.assertEqual(settings.timeout, 15.0)
        self.assertFalse(settings.verify_ssl)
        self.assertEqual(args[1], "web")
        self.assertEqual(
            kwargs,
            {"endpoint": "prod", "prune": True, "pull_image": False},
        )
