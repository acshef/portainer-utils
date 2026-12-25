# portainer-utils

A Flask REST API and Click CLI for Portainer-based utilities.

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/) (recommended)

## Installation

Install dependencies:

```bash
uv sync
```

On Linux/macOS, you can also install the optional `gunicorn` production WSGI server:

```bash
uv sync --extra server
```

## Configuration

Settings are resolved with the following precedence (highest to lowest):

1. CLI flag / web query parameter
2. Environment variable
3. RC file (`.portainerutilsrc` by default if present, or path passed to `--config` / `-C`)
4. Default value

Config file behavior:

- Omitting `--config` and `--no-config` loads `./.portainerutilsrc` if it exists and does nothing if it does not.
- Passing `--no-config` disables loading any config file.
- Passing `--config` / `-C` without a value loads `./.portainerutilsrc` and fails if it is missing or malformed.
- Passing `--config <path>` / `-C <path>` loads `<path>` and fails if it is missing or malformed.

| Env Var | RC File | CLI Arg | Web Query Param | Description | Default |
| --- | --- | --- | --- | --- | --- |
| `PORTAINER_URL` | `[portainer].url` | `--url` / `-U` | — | Portainer base URL (e.g. `https://portainer.example.com`) | — |
| `PORTAINER_TOKEN` | `[portainer].token` | `--token` / `-T` | — | Portainer API key (`X-API-Key`) or JWT (`Authorization: Bearer`) | — |
| `PORTAINER_TIMEOUT` | `[portainer].timeout` | `--timeout` / `-t` | `timeout` | Portainer HTTP request timeout in seconds (`> 0`) | `30.0` |
| `PORTAINER_LOG_LEVEL` | `[log].level` | `--log-level` | — | Global log level (integer or level name) | `WARNING` |
| `PORTAINER_LOG_FORMAT` | `[log].format` | `--log-format` | — | Global log line format (percent-style) | `%(asctime)s - %(levelname)-8s - %(name)s - %(message)s` |
| `PORTAINER_VERIFY_SSL` | `[portainer].verify_ssl` | `--verify-ssl` / `--no-verify-ssl` | — | Verify TLS certificates | `true` |
| `PORTAINER_JSON` | `[portainer].json` | `--json` / `--no-json` | `json` | Return output as JSON instead of plaintext | `false` (`true` for `app`) |
| — | — | `--config` / `-C` | — | Path to RC (INI) config file (uses `./.portainerutilsrc` when passed without a value) | — |
| — | — | `--no-config` | — | Do not load any config file | `false` |

### Example `.portainerutilsrc`

```ini
[app]
host = 127.0.0.1
port = 80

[log]
level = WARNING
format = %(asctime)s - %(levelname)-8s - %(name)s - %(message)s

[portainer]
url = https://portainer.example.com
token = ptr_your_token
timeout = 30.0
verify_ssl = true
json = false

[stack_redeploy]
prune = false
pull_image = true
```

## Running the CLI

Run via `python -m portainer_utils` (or `portainer-utils` when installed as a script).

Global options can be placed before or after any subcommand (for example, `portainer-utils --json version` and `portainer-utils version --json` are equivalent). All commands accept `-h`, `-?`, and `--help`, and help output adapts to the current terminal width.

```bash
uv run python -m portainer_utils help
uv run python -m portainer_utils version
```

### Commands

| Command | Web Endpoint | Description |
| --- | --- | --- |
| `version` | `/version` (alias: `/`) | Display version information (takes no arguments) |
| `help` | `/help` | Display help information (takes no arguments) |
| `app` | *N/A* | Run the web app in a development server |
| `stack-redeploy` | `/stack-redeploy` | Fetch an existing web-editor stack's compose file and redeploy it |

### Redeploy a stack

```bash
uv run python -m portainer_utils \
  --url https://portainer.example.com \
  --token ptr_your_token \
  stack-redeploy my-stack \
  --endpoint local \
  --prune \
  --no-pull-image
```

Or using an RC file:

```bash
uv run python -m portainer_utils --config=.portainerutilsrc --json stack-redeploy my-stack
```

`stack-redeploy` options:

| Env Var | RC File | CLI Arg | Web Query Param | Description | Default |
| --- | --- | --- | --- | --- | --- |
| — | — | `name` | `name` | Stack name to redeploy | — |
| — | — | `--endpoint` | `endpoint` | Endpoint name or numeric ID | — |
| `PORTAINER_STACK_REDEPLOY_PRUNE` | `[stack_redeploy].prune` | `--prune` / `--no-prune` | `prune` | Prune services that are no longer referenced | `false` |
| `PORTAINER_STACK_REDEPLOY_PULL_IMAGE` | `[stack_redeploy].pull_image` | `--pull-image` / `--no-pull-image` | `pull-image` | Pull latest images before redeploying | `true` |

## Running the Web App (REST API)

### Built-in development server

Runs Flask with `debug=True` for local development:

```bash
uv run python -m portainer_utils app
```

| Env Var | RC File | CLI Arg | Web Query Param | Description | Default |
| --- | --- | --- | --- | --- | --- |
| `HOST` | `[app].host` | `host` | — | Host interface to bind | `127.0.0.1` |
| `PORT` | `[app].port` | `--port` | — | Port to listen on | `80` |

Example with a custom RC file, host, and port:

```bash
uv run python -m portainer_utils --config=.portainerutilsrc app 0.0.0.0 --port 8080
```

### Production WSGI server (Linux/macOS)

```bash
uv run --extra server gunicorn portainer_utils.app:app
```

### Endpoints

- `GET /` (alias of `GET /version`) — Returns app name and version as plaintext or JSON (`?json=true`).
- `GET /version` — Returns app name and version as plaintext or JSON (`?json=true`).
- `GET /help` — Returns documentation for all endpoints, query parameters, and outputs as plaintext or JSON (`?json=true`).
- `POST /stack-redeploy` — Redeploys a web-editor stack.
  - Query params: `name` (required), `endpoint`, `prune`, `pull-image` (also accepts `pull_image`), `timeout`, `json`.
  - Optional auth headers: `X-API-Key` or `Authorization: Bearer <token>`.

Example requests:

```bash
# Check service name and version (plaintext or JSON)
curl http://127.0.0.1/
curl "http://127.0.0.1/version?json=true"

# View endpoint, parameter, and output documentation
curl http://127.0.0.1/help

# Redeploy a stack using query parameters (with PORTAINER_URL and PORTAINER_TOKEN set)
curl -X POST "http://127.0.0.1/stack-redeploy?name=my-stack&endpoint=local&prune=true&json=true"
```

## Running Tests

```bash
uv run python -m unittest discover -s tests -v
```
