import configparser
import functools
import json
import shutil
import typing as t

import click
import requests

from .commands import format_redeploy_summary, format_version_text, get_version_info, redeploy_stack
from .const import *
from .settings import Settings, parse_log_level, parse_port, parse_positive_float


def _make_type_callback(
    parser: t.Callable[[t.Any], t.Any],
    *,
    store: bool = False,
) -> t.Callable[[click.Context, click.Parameter, t.Any], t.Any]:
    """Build a Click callback that validates and optionally stores a parsed option."""

    def _callback(
        ctx: click.Context,
        param: click.Parameter,
        value: t.Any,
    ) -> t.Any:
        if value is None:
            return None
        try:
            parsed = parser(value)
        except ValueError as exc:
            raise click.BadParameter(str(exc)) from exc
        return _store_option(ctx, param, parsed) if store else parsed

    return _callback


_positive_float_type = _make_type_callback(parse_positive_float, store=True)
_log_level_type = _make_type_callback(parse_log_level, store=True)
_port_type = _make_type_callback(parse_port, store=False)


def _store_config_option(ctx: click.Context, _param: click.Parameter, value: t.Any) -> t.Any:
    if value is not None:
        overrides = ctx.find_root().ensure_object(dict)
        overrides["config_file"] = value
        overrides["no_config"] = False
    return value


def _store_no_config(
    ctx: click.Context,
    _param: click.Parameter,
    value: bool,
) -> bool:
    if value:
        overrides = ctx.find_root().ensure_object(dict)
        overrides["no_config"] = True
        overrides.pop("config_file", None)
    return value


def _store_option(
    ctx: click.Context,
    param: click.Parameter,
    value: t.Any,
) -> t.Any:
    """Record a non-None global option in the root context's override dict."""
    if value is not None and param.name is not None:
        root_ctx = ctx.find_root()
        overrides = root_ctx.ensure_object(dict)
        overrides[param.name] = value
    return value


def _common_options(func: t.Callable[..., t.Any]) -> t.Callable[..., t.Any]:
    """Attach global options so they work before or after any subcommand."""
    options = [
        click.option(
            "--url",
            "-U",
            default=None,
            expose_value=False,
            callback=_store_option,
            metavar="URL",
            help=f"Portainer base URL (env: {EnvVar.URL}, rc: [portainer].url).",
        ),
        click.option(
            "--token",
            "-T",
            default=None,
            expose_value=False,
            callback=_store_option,
            metavar="TOKEN",
            help=f"Portainer API key or JWT (env: {EnvVar.TOKEN}, rc: [portainer].token).",
        ),
        click.option(
            "--timeout",
            "-t",
            default=None,
            expose_value=False,
            callback=_positive_float_type,
            metavar="SECONDS",
            help=(
                f"Portainer HTTP request timeout in seconds > 0 "
                f"(default: {DEFAULT_TIMEOUT}, env: {EnvVar.TIMEOUT}, rc: [portainer].timeout)."
            ),
        ),
        click.option(
            "--log-level",
            default=None,
            expose_value=False,
            callback=_log_level_type,
            metavar="LEVEL",
            help=(
                f"Global log level name or integer "
                f"(default: {DEFAULT_LOG_LEVEL}, env: {EnvVar.LOG_LEVEL}, rc: [log].level)."
            ),
        ),
        click.option(
            "--log-format",
            default=None,
            expose_value=False,
            callback=_store_option,
            metavar="FORMAT",
            help=(
                f"Global log line format (percent-style) "
                f"(env: {EnvVar.LOG_FORMAT}, rc: [log].format, default: {DEFAULT_LOG_FORMAT!r})."
            ),
        ),
        click.option(
            "--verify-ssl/--no-verify-ssl",
            default=None,
            expose_value=False,
            callback=_store_option,
            help=(
                f"Verify TLS certificates "
                f"(default: {DEFAULT_VERIFY_SSL}, env: {EnvVar.VERIFY_SSL}, rc: [portainer].verify_ssl)."
            ),
        ),
        click.option(
            "--json/--no-json",
            "json_output",
            default=None,
            expose_value=False,
            callback=_store_option,
            help=(
                f"Return output as JSON instead of plaintext "
                f"(default: {DEFAULT_JSON}, env: {EnvVar.JSON}, rc: [portainer].json)."
            ),
        ),
        click.option(
            "--config",
            "-C",
            "config_file",
            is_flag=False,
            flag_value=DEFAULT_CONFIG_FILE,
            default=None,
            expose_value=False,
            callback=_store_config_option,
            metavar="PATH",
            help=(
                f"Path to RC (INI) config file to load. If passed without a value, "
                f"{DEFAULT_CONFIG_FILE} is loaded (fails if missing or malformed)."
            ),
        ),
        click.option(
            "--no-config",
            is_flag=True,
            default=False,
            expose_value=False,
            callback=_store_no_config,
            help="Do not load any config file.",
        ),
    ]
    return functools.reduce(lambda f, opt: opt(f), reversed(options), func)


_GLOBAL_SETTING_FIELDS: tuple[str, ...] = (
    "url",
    "token",
    "timeout",
    "log_level",
    "log_format",
    "verify_ssl",
    "json_output",
)


def _resolve_settings(
    ctx: click.Context,
    *,
    default_json: bool = DEFAULT_JSON,
) -> Settings:
    """Build Settings from RC file, environment variables, and merged CLI overrides."""
    overrides: dict[str, t.Any] = ctx.find_root().ensure_object(dict)
    if overrides.get("no_config"):
        config_file: str | bool | None = False
    elif "config_file" in overrides:
        config_file = overrides["config_file"]
    else:
        config_file = None
    try:
        settings = Settings.load(config_file=config_file, default_json=default_json)
    except (FileNotFoundError, ValueError, configparser.Error) as exc:
        raise click.ClickException(str(exc)) from exc

    for key in _GLOBAL_SETTING_FIELDS:
        if key in overrides:
            setattr(settings, key, overrides[key])

    settings.configure_logging()
    return settings


def _format_cli_help_json(root_ctx: click.Context) -> dict[str, t.Any]:
    """Build structured JSON help metadata from the Click CLI group."""
    group = t.cast(click.Group, root_ctx.command)
    commands: list[dict[str, t.Any]] = []
    for name, cmd in group.commands.items():
        params = [
            {
                "name": param.name,
                "opts": list(param.opts),
                "required": param.required,
                "help": getattr(param, "help", None),
            }
            for param in cmd.params
        ]
        commands.append(
            {
                "name": name,
                "help": cmd.help or "",
                "params": params,
            }
        )
    return {
        "name": APP_NAME,
        "version": APP_VERSION,
        "commands": commands,
    }


class _TerminalWidthGroup(click.Group):
    """Click group that dynamically matches help output to the terminal width."""

    def make_context(
        self,
        info_name: str | None,
        args: list[str],
        parent: click.Context | None = None,
        **extra: t.Any,
    ) -> click.Context:
        width = shutil.get_terminal_size().columns
        extra.setdefault("terminal_width", width)
        extra.setdefault("max_content_width", width)
        return super().make_context(info_name, args, parent=parent, **extra)


@click.group(
    name=APP_NAME,
    cls=_TerminalWidthGroup,
    context_settings={"help_option_names": ["-h", "-?", "--help"]},
    help="Supplemental utilities for managing Portainer.",
)
@_common_options
def cli() -> None:
    """Portainer Utils CLI group."""


@cli.command(name=Command.VERSION.value, help="Display version information.")
@_common_options
@click.pass_context
def version_command(ctx: click.Context) -> None:
    settings = _resolve_settings(ctx)
    if settings.json_output:
        click.echo(json.dumps(get_version_info(), indent=2))
    else:
        click.echo(format_version_text())


@cli.command(name=Command.HELP.value, help="Display help information.")
@_common_options
@click.pass_context
def help_command(ctx: click.Context) -> None:
    settings = _resolve_settings(ctx)
    root_ctx = ctx.parent or ctx
    if settings.json_output:
        click.echo(json.dumps(_format_cli_help_json(root_ctx), indent=2))
    else:
        click.echo(root_ctx.get_help())


@cli.command(name=Command.APP.value, help="Run the web app in a development server.")
@_common_options
@click.argument("host", required=False, default=None)
@click.option(
    "--port",
    default=None,
    callback=_port_type,
    metavar="PORT",
    help=f"Port to listen on (default: {DEFAULT_PORT}, env: {EnvVar.PORT}, rc: [app].port).",
)
@click.pass_context
def app_command(ctx: click.Context, host: str | None, port: int | None) -> None:
    from .app import create_app

    settings = _resolve_settings(ctx, default_json=True)
    resolved_host = host if host is not None else (settings.host or DEFAULT_HOST)
    resolved_port = port if port is not None else settings.port
    flask_app = create_app(settings=settings)
    flask_app.run(host=resolved_host, port=resolved_port, debug=True)


@cli.command(
    name=Command.STACK_REDEPLOY.value,
    help="Fetch an existing web-editor stack's compose file and redeploy it.",
)
@_common_options
@click.argument("name")
@click.option(
    "--endpoint",
    default=None,
    metavar="ENDPOINT",
    help="Endpoint name or numeric ID.",
)
@click.option(
    "--prune/--no-prune",
    default=None,
    help=(
        f"Whether to prune services that are no longer referenced "
        f"(default: {DEFAULT_STACK_REDEPLOY_PRUNE}, env: {EnvVar.STACK_REDEPLOY_PRUNE}, "
        f"rc: [stack_redeploy].prune)."
    ),
)
@click.option(
    "--pull-image/--no-pull-image",
    default=None,
    help=(
        f"Whether to pull latest images before redeploying "
        f"(default: {DEFAULT_STACK_REDEPLOY_PULL_IMAGE}, env: {EnvVar.STACK_REDEPLOY_PULL_IMAGE}, "
        f"rc: [stack_redeploy].pull_image)."
    ),
)
@click.pass_context
def stack_redeploy_command(
    ctx: click.Context,
    name: str,
    endpoint: str | None,
    prune: bool | None,
    pull_image: bool | None,
) -> None:
    settings = _resolve_settings(ctx)
    try:
        result = redeploy_stack(
            settings,
            name,
            endpoint=endpoint,
            prune=prune,
            pull_image=pull_image,
        )
    except (RuntimeError, ValueError, requests.RequestException) as exc:
        raise click.ClickException(str(exc)) from exc

    if settings.json_output:
        click.echo(
            json.dumps(
                {
                    "status": "ok",
                    "command": Command.STACK_REDEPLOY.value,
                    "result": result,
                },
                indent=2,
            )
        )
    else:
        click.echo(format_redeploy_summary(result, name))


def main(args: t.Sequence[str] | None = None) -> None:
    """Entry point for the portainer-utils console script."""
    cli.main(args=list(args) if args is not None else None, prog_name=APP_NAME)
