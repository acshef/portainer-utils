import configparser
import dataclasses
import logging
import os
import re
import typing as t

from .const import *
from .rc import load_rc_file


def parse_bool(value: str | bool) -> bool:
    """Parse a boolean value from a string or bool."""
    if isinstance(value, bool):
        return value
    normalized = str(value).strip().upper()
    if normalized in {"Y", "YES", "TRUE", "ON", "1"}:
        return True
    if normalized in {"N", "NO", "FALSE", "OFF", "0"}:
        return False
    raise ValueError(f"Invalid boolean value: {value!r}")


def parse_positive_float(value: str | float) -> float:
    """Parse a strictly positive float value."""
    if isinstance(value, bool):
        raise TypeError(f"Invalid timeout value: {value!r}")
    try:
        parsed = float(value)
    except ValueError:
        raise ValueError(f"Invalid timeout value: {value!r}") from None
    if parsed <= 0.0:
        raise ValueError(f"Timeout must be greater than 0 (got {parsed!r})")
    return parsed


def parse_port(value: str | int) -> int:
    """Parse a valid TCP port number (1-65535)."""
    if isinstance(value, bool):
        raise TypeError(f"Invalid port value: {value!r}")
    try:
        parsed = int(value)
    except ValueError:
        raise ValueError(f"Invalid port value: {value!r}") from None
    if not (1 <= parsed <= 65535):
        raise ValueError(f"Port must be between 1 and 65535 (got {parsed!r})")
    return parsed


def parse_log_level(value: str | int) -> int:
    """Parse a logging level from an integer or level name."""
    if isinstance(value, bool):
        raise TypeError(f"Invalid log level: {value!r}")
    if isinstance(value, int):
        return value

    normalized = str(value).strip().upper()
    if re.fullmatch(r"\d+", normalized):
        return int(normalized)

    mapping = {k.upper(): v for k, v in logging.getLevelNamesMapping().items()}
    if normalized not in mapping:
        raise ValueError(f"Unknown log level: {value!r}")
    return mapping[normalized]


def _get_raw(
    env: t.Mapping[str, str],
    rc: configparser.ConfigParser | None,
    env_var: str,
    section: str,
    option: str,
) -> str | None:
    """Look up a value with precedence: environment variable > RC file."""
    raw_env = env.get(env_var)
    if raw_env is not None and raw_env.strip() != "":
        return raw_env.strip()
    if rc is not None and rc.has_option(section, option):
        raw_rc = rc.get(section, option)
        if raw_rc.strip() != "":
            return raw_rc.strip()
    return None


@dataclasses.dataclass(slots=True)
class Settings:
    """Resolved application settings across CLI flags, env vars, and RC file."""

    url: str | None = None
    token: str | None = None
    timeout: float = DEFAULT_TIMEOUT
    log_level: int = DEFAULT_LOG_LEVEL
    log_format: str = DEFAULT_LOG_FORMAT
    verify_ssl: bool = DEFAULT_VERIFY_SSL
    json_output: bool = DEFAULT_JSON

    host: str = DEFAULT_HOST
    port: int = DEFAULT_PORT

    stack_redeploy_prune: bool = DEFAULT_STACK_REDEPLOY_PRUNE
    stack_redeploy_pull_image: bool = DEFAULT_STACK_REDEPLOY_PULL_IMAGE

    config_file: str | None = None

    def configure_logging(self) -> None:
        """Configure the root logger using ``log_level`` and ``log_format``."""
        root_logger = logging.getLogger()
        if not root_logger.handlers:
            logging.basicConfig(level=self.log_level, format=self.log_format)
        else:
            formatter = logging.Formatter(self.log_format)
            for handler in root_logger.handlers:
                if (
                    handler.formatter is None
                    or isinstance(handler.formatter, logging.Formatter)
                    and type(handler).__name__ != "_CapturingHandler"
                ):
                    # Preserve unittest assertLogs capturing handler formatting.
                    handler.setFormatter(formatter)
        root_logger.setLevel(self.log_level)

    @classmethod
    def load(
        cls,
        *,
        config_file: str | os.PathLike[str] | bool | None = None,
        environ: t.Mapping[str, str] | None = None,
        default_json: bool = DEFAULT_JSON,
    ) -> t.Self:
        """Load settings from environment variables and an optional RC file.

        ``config_file`` semantics:
        - ``None``: load ``DEFAULT_CONFIG_FILE`` if it exists; ignore if missing.
        - ``False``: do not load any RC file.
        - ``True``: require and load ``DEFAULT_CONFIG_FILE``.
        - ``str | PathLike``: require and load the specified RC file path.
        """
        env = os.environ if environ is None else environ
        resolved_config_path: str | None = None
        if config_file is False:
            rc = None
        elif config_file is None:
            rc = load_rc_file(DEFAULT_CONFIG_FILE, required=False)
            if rc is not None:
                resolved_config_path = DEFAULT_CONFIG_FILE
        elif config_file is True:
            rc = load_rc_file(DEFAULT_CONFIG_FILE, required=True)
            resolved_config_path = DEFAULT_CONFIG_FILE
        else:
            rc = load_rc_file(config_file, required=True)
            resolved_config_path = str(config_file)

        raw_timeout = _get_raw(env, rc, EnvVar.TIMEOUT, "portainer", "timeout")
        raw_log_level = _get_raw(env, rc, EnvVar.LOG_LEVEL, "log", "level")
        raw_log_format = _get_raw(env, rc, EnvVar.LOG_FORMAT, "log", "format")
        raw_verify_ssl = _get_raw(env, rc, EnvVar.VERIFY_SSL, "portainer", "verify_ssl")
        raw_json = _get_raw(env, rc, EnvVar.JSON, "portainer", "json")
        raw_host = _get_raw(env, rc, EnvVar.HOST, "app", "host")
        raw_port = _get_raw(env, rc, EnvVar.PORT, "app", "port")
        raw_prune = _get_raw(env, rc, EnvVar.STACK_REDEPLOY_PRUNE, "stack_redeploy", "prune")
        raw_pull_image = _get_raw(env, rc, EnvVar.STACK_REDEPLOY_PULL_IMAGE, "stack_redeploy", "pull_image")

        return cls(
            url=_get_raw(env, rc, EnvVar.URL, "portainer", "url"),
            token=_get_raw(env, rc, EnvVar.TOKEN, "portainer", "token"),
            timeout=(parse_positive_float(raw_timeout) if raw_timeout is not None else DEFAULT_TIMEOUT),
            log_level=(parse_log_level(raw_log_level) if raw_log_level is not None else DEFAULT_LOG_LEVEL),
            log_format=(raw_log_format if raw_log_format is not None else DEFAULT_LOG_FORMAT),
            verify_ssl=(parse_bool(raw_verify_ssl) if raw_verify_ssl is not None else DEFAULT_VERIFY_SSL),
            json_output=(parse_bool(raw_json) if raw_json is not None else default_json),
            host=raw_host if raw_host is not None else DEFAULT_HOST,
            port=parse_port(raw_port) if raw_port is not None else DEFAULT_PORT,
            stack_redeploy_prune=(parse_bool(raw_prune) if raw_prune is not None else DEFAULT_STACK_REDEPLOY_PRUNE),
            stack_redeploy_pull_image=(
                parse_bool(raw_pull_image) if raw_pull_image is not None else DEFAULT_STACK_REDEPLOY_PULL_IMAGE
            ),
            config_file=resolved_config_path,
        )
