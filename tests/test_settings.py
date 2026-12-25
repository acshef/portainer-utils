import logging
import pathlib
import tempfile
import unittest

from portainer_utils.const import *
from portainer_utils.rc import load_rc_file
from portainer_utils.settings import Settings, parse_bool, parse_log_level, parse_port, parse_positive_float


class SettingsAndRcTests(unittest.TestCase):
    def test_defaults_when_empty(self) -> None:
        settings = Settings.load(config_file=False, environ={})
        self.assertIsNone(settings.url)
        self.assertIsNone(settings.token)
        self.assertEqual(settings.timeout, DEFAULT_TIMEOUT)
        self.assertEqual(settings.log_level, DEFAULT_LOG_LEVEL)
        self.assertEqual(settings.log_format, DEFAULT_LOG_FORMAT)
        self.assertEqual(settings.verify_ssl, DEFAULT_VERIFY_SSL)
        self.assertEqual(settings.json_output, DEFAULT_JSON)
        self.assertEqual(settings.host, DEFAULT_HOST)
        self.assertEqual(settings.port, DEFAULT_PORT)
        self.assertEqual(settings.stack_redeploy_prune, DEFAULT_STACK_REDEPLOY_PRUNE)
        self.assertEqual(settings.stack_redeploy_pull_image, DEFAULT_STACK_REDEPLOY_PULL_IMAGE)

    def test_rc_file_preserves_percent_log_format_and_env_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            rc_path = pathlib.Path(tmpdir) / ".portainerutilsrc"
            rc_path.write_text(
                "[app]\n"
                "host = 0.0.0.0\n"
                "port = 8080\n"
                "[log]\n"
                "level = INFO\n"
                "format = %(asctime)s | %(levelname)s | %(message)s\n"
                "[portainer]\n"
                "url = https://rc.example.com\n"
                "token = ptr_rc\n"
                "timeout = 12.5\n"
                "verify_ssl = false\n"
                "json = true\n"
                "[stack_redeploy]\n"
                "prune = true\n"
                "pull_image = false\n",
                encoding="utf-8",
            )
            rc = load_rc_file(rc_path)
            self.assertEqual(
                rc.get("log", "format"),
                "%(asctime)s | %(levelname)s | %(message)s",
            )

            settings = Settings.load(
                config_file=rc_path,
                environ={
                    EnvVar.URL: "https://env.example.com",
                    EnvVar.PORT: "9000",
                },
            )

        self.assertEqual(settings.url, "https://env.example.com")
        self.assertEqual(settings.token, "ptr_rc")
        self.assertEqual(settings.timeout, 12.5)
        self.assertEqual(settings.log_level, logging.INFO)
        self.assertEqual(settings.log_format, "%(asctime)s | %(levelname)s | %(message)s")
        self.assertFalse(settings.verify_ssl)
        self.assertTrue(settings.json_output)
        self.assertEqual(settings.host, "0.0.0.0")
        self.assertEqual(settings.port, 9000)
        self.assertTrue(settings.stack_redeploy_prune)
        self.assertFalse(settings.stack_redeploy_pull_image)

    def test_missing_rc_file_raises(self) -> None:
        with self.assertRaises(FileNotFoundError):
            load_rc_file("does-not-exist.rc")

    def test_parsers_validate_inputs(self) -> None:
        self.assertTrue(parse_bool("yes"))
        self.assertFalse(parse_bool("0"))
        with self.assertRaises(ValueError):
            parse_bool("maybe")

        self.assertEqual(parse_positive_float("5.5"), 5.5)
        with self.assertRaises(ValueError):
            parse_positive_float("0")
        with self.assertRaises(TypeError):
            parse_positive_float(True)

        self.assertEqual(parse_port("8080"), 8080)
        with self.assertRaises(ValueError):
            parse_port("70000")

        self.assertEqual(parse_log_level("debug"), logging.DEBUG)
        self.assertEqual(parse_log_level("20"), 20)
        with self.assertRaises(ValueError):
            parse_log_level("NOT_A_LEVEL")
