import dataclasses
import typing as t

import click
import flask
import requests

from .cli import cli as click_cli
from .client import PortainerClient
from .commands import format_redeploy_summary, format_version_text, get_version_info, redeploy_stack
from .const import *
from .settings import Settings, parse_bool, parse_positive_float


_PARAM_DEFAULTS: dict[str, t.Any] = {
    "prune": DEFAULT_STACK_REDEPLOY_PRUNE,
    "pull-image": DEFAULT_STACK_REDEPLOY_PULL_IMAGE,
    "timeout": DEFAULT_TIMEOUT,
}


def _get_single_arg(args: t.Mapping[str, t.Any], key: str) -> str | None:
    if key not in args:
        return None
    if hasattr(args, "getlist"):
        values = args.getlist(key)  # type: ignore[attr-defined]
        if len(values) > 1:
            raise ValueError(f"Query parameter '{key}' must not be specified multiple times.")
        return values[0]
    value = args[key]
    return None if value is None else str(value)


def _validate_allowed_params(allowed: set[str]) -> None:
    for key in flask.request.args:
        if key not in allowed:
            raise ValueError(f"Unknown query parameter '{key}'.")


def _resolve_json_flag(settings: Settings) -> bool:
    raw = _get_single_arg(flask.request.args, "json")
    if raw is None:
        return settings.json_output
    return parse_bool(raw)


def _extract_auth_token() -> str | None:
    api_key = flask.request.headers.get("X-API-Key")
    if api_key and api_key.strip():
        return api_key.strip()

    auth_header = flask.request.headers.get("Authorization")
    if auth_header:
        scheme, _, credentials = auth_header.strip().partition(" ")
        if scheme.lower() == "bearer" and credentials.strip():
            return credentials.strip()

    return None


def _text_response(text: str, status: int = 200) -> flask.Response:
    return flask.Response(text, status=status, mimetype="text/plain; charset=utf-8")


def _error_response(message: str, status: int, *, use_json: bool) -> flask.Response:
    if use_json:
        resp = flask.jsonify({"status": status, "error": message})
        resp.status_code = status
        return resp
    return _text_response(message, status=status)


def _map_runtime_error_status(exc: RuntimeError) -> int:
    message = str(exc)
    if "was not found in Portainer" in message:
        return 404
    if message.startswith("Multiple "):
        return 409
    return 400


def _param_doc_from_click(
    command: click.Command | None,
    param_name: str,
    *,
    query_name: str | None = None,
    param_type: str = "string",
    fallback_description: str = "",
) -> dict[str, t.Any]:
    """Derive a web query parameter doc dict from a Click command parameter."""
    public_name = query_name or param_name.replace("_", "-")
    found: click.Parameter | None = None
    if command is not None:
        for param in command.params:
            if param.name == param_name:
                found = param
                break
    if found is None:
        for param in click_cli.params:
            if param.name == param_name:
                found = param
                break

    description = (getattr(found, "help", None) if found is not None else None) or fallback_description
    required = bool(found.required) if found is not None else False
    doc: dict[str, t.Any] = {
        "name": public_name,
        "type": param_type,
        "required": required,
        "description": description,
    }
    if public_name in _PARAM_DEFAULTS:
        doc["default"] = _PARAM_DEFAULTS[public_name]
    return doc


def _build_help_data() -> dict[str, t.Any]:
    json_param = _param_doc_from_click(
        None,
        "json_output",
        query_name="json",
        param_type="bool",
        fallback_description="Return output as JSON instead of plaintext.",
    )
    version_cmd = click_cli.commands.get(Command.VERSION.value)
    help_cmd = click_cli.commands.get(Command.HELP.value)
    redeploy_cmd = click_cli.commands.get(Command.STACK_REDEPLOY.value)

    version_doc: dict[str, t.Any] = {
        "method": "GET",
        "path": f"/{Command.VERSION.value}",
        "description": (version_cmd.help if version_cmd else None) or "Display version information.",
        "params": [json_param],
        "output": "Version string (text/plain) or JSON object with name and version.",
    }
    root_doc: dict[str, t.Any] = {
        **version_doc,
        "path": "/",
        "alias_of": version_doc["path"],
    }

    help_doc: dict[str, t.Any] = {
        "method": "GET",
        "path": f"/{Command.HELP.value}",
        "description": (help_cmd.help if help_cmd else None)
        or "Display help information for all endpoints, parameters, and outputs.",
        "params": [json_param],
        "output": "Plaintext or JSON API documentation.",
    }

    redeploy_doc: dict[str, t.Any] = {
        "method": "POST",
        "path": f"/{Command.STACK_REDEPLOY.value}",
        "description": (redeploy_cmd.help if redeploy_cmd else None)
        or "Fetch an existing web-editor stack's compose file and redeploy it.",
        "params": [
            _param_doc_from_click(
                redeploy_cmd,
                "name",
                fallback_description="Stack name to redeploy.",
            ),
            _param_doc_from_click(redeploy_cmd, "endpoint"),
            _param_doc_from_click(redeploy_cmd, "prune", param_type="bool"),
            _param_doc_from_click(redeploy_cmd, "pull_image", param_type="bool"),
            _param_doc_from_click(None, "timeout", param_type="float (> 0)"),
            json_param,
        ],
        "output": "Redeploy summary (text/plain) or JSON object with status, command, and result.",
    }

    return {
        "name": APP_NAME,
        "version": APP_VERSION,
        "endpoints": [root_doc, version_doc, help_doc, redeploy_doc],
    }


def _format_help_text() -> str:
    data = _build_help_data()
    lines = [
        f"{data['name']} {data['version']}",
        "",
        "Endpoints:",
    ]
    for endpoint in data["endpoints"]:
        lines.extend(
            [
                "",
                f"{endpoint['method']} {endpoint['path']}",
                f"  Description: {endpoint['description']}",
                "  Query params:",
            ]
        )
        for param in endpoint["params"]:
            parts = [param["type"], "required" if param["required"] else "optional"]
            if "default" in param:
                parts.append(f"default: {param['default']!r}")
            lines.append(f"    - {param['name']} ({', '.join(parts)}): {param['description']}")
        lines.append(f"  Output: {endpoint['output']}")
    return "\n".join(lines)


def create_app(
    *,
    settings: Settings | None = None,
    config_file: str | None = None,
    client_factory: t.Callable[..., PortainerClient] = PortainerClient,
) -> flask.Flask:
    """Create and configure the Flask REST API application."""
    flask_app = flask.Flask(APP_NAME)
    base_settings = settings

    def current_settings() -> Settings:
        if base_settings is not None:
            return base_settings
        resolved = Settings.load(config_file=config_file, default_json=True)
        resolved.configure_logging()
        return resolved

    if base_settings is not None:
        base_settings.configure_logging()

    def prepare_route(allowed: set[str]) -> tuple[Settings, bool] | flask.Response:
        cfg = current_settings()
        use_json = cfg.json_output
        try:
            _validate_allowed_params(allowed)
            use_json = _resolve_json_flag(cfg)
        except ValueError as exc:
            return _error_response(str(exc), 400, use_json=use_json)
        return cfg, use_json

    @flask_app.get("/")
    @flask_app.get(f"/{Command.VERSION.value}")
    def version_route() -> flask.Response:
        prepared = prepare_route({"json"})
        if isinstance(prepared, flask.Response):
            return prepared
        _, use_json = prepared

        if use_json:
            return flask.jsonify(get_version_info())
        return _text_response(format_version_text())

    @flask_app.get(f"/{Command.HELP.value}")
    def help_route() -> flask.Response:
        prepared = prepare_route({"json"})
        if isinstance(prepared, flask.Response):
            return prepared
        _, use_json = prepared

        if use_json:
            return flask.jsonify(_build_help_data())
        return _text_response(_format_help_text())

    @flask_app.post(f"/{Command.STACK_REDEPLOY.value}")
    def stack_redeploy_route() -> flask.Response:
        prepared = prepare_route({"name", "endpoint", "prune", "pull-image", "pull_image", "timeout", "json"})
        if isinstance(prepared, flask.Response):
            return prepared
        cfg, use_json = prepared

        try:
            name = _get_single_arg(flask.request.args, "name")
            if not name or not name.strip():
                raise ValueError("Query parameter 'name' is required.")

            endpoint = _get_single_arg(flask.request.args, "endpoint")
            if endpoint is not None and not endpoint.strip():
                raise ValueError("Query parameter 'endpoint' must be a non-empty string.")

            raw_prune = _get_single_arg(flask.request.args, "prune")
            prune = parse_bool(raw_prune) if raw_prune is not None else None

            raw_pull_hyphen = _get_single_arg(flask.request.args, "pull-image")
            raw_pull_under = _get_single_arg(flask.request.args, "pull_image")
            if raw_pull_hyphen is not None and raw_pull_under is not None:
                raise ValueError("Specify either 'pull-image' or 'pull_image', not both.")
            raw_pull = raw_pull_hyphen if raw_pull_hyphen is not None else raw_pull_under
            pull_image = parse_bool(raw_pull) if raw_pull is not None else None

            raw_timeout = _get_single_arg(flask.request.args, "timeout")
            timeout = parse_positive_float(raw_timeout) if raw_timeout is not None else None
        except ValueError as exc:
            return _error_response(str(exc), 400, use_json=use_json)

        header_token = _extract_auth_token()
        effective_cfg = dataclasses.replace(cfg, token=header_token) if header_token is not None else cfg

        try:
            result = redeploy_stack(
                effective_cfg,
                name,
                endpoint=endpoint,
                prune=prune,
                pull_image=pull_image,
                timeout=timeout,
                client_factory=client_factory,
            )
        except ValueError as exc:
            return _error_response(str(exc), 400, use_json=use_json)
        except RuntimeError as exc:
            return _error_response(str(exc), _map_runtime_error_status(exc), use_json=use_json)
        except requests.Timeout as exc:
            return _error_response(str(exc), 504, use_json=use_json)
        except requests.RequestException as exc:
            return _error_response(str(exc), 502, use_json=use_json)

        if use_json:
            return flask.jsonify(
                {
                    "status": "ok",
                    "command": Command.STACK_REDEPLOY.value,
                    "result": result,
                }
            )
        return _text_response(format_redeploy_summary(result, name))

    return flask_app


app = create_app()
