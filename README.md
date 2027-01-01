# Portainer Utils for Home Assistant

A custom Home Assistant integration for redeploying Portainer stacks.

## Installation

Copy `custom_components/portainer_utils` into the `custom_components` directory of your Home Assistant configuration, restart Home Assistant, and add **Portainer Utils** from **Settings > Devices & services > Add integration**.

The setup flow asks for the Portainer URL and access token, validates the connection, then lets you configure defaults for **Prune services** (on by default) and **Re-pull image and redeploy** (off by default). Defaults can be changed later in the integration's options.

## Action

The integration provides `portainer_utils.stack_redeploy`:

```yaml
action: portainer_utils.stack_redeploy
data:
  name: my-stack
  endpoint: local
```

`name` is required. `endpoint` can be omitted or set to an endpoint name or numeric ID. `prune` and `pull_image` are optional per-call overrides; when omitted, the selected Portainer instance's configured defaults are used.

When a response is requested, the action returns Portainer's updated Stack object directly (without a success wrapper). For example, a successful `esphome` redeploy returned this shape:

```json
{
  "AdditionalFiles": "<redacted>",
  "AutoUpdate": null,
  "CreatedBy": "<user>",
  "CreationDate": 1700000000,
  "DeploymentStartStatus": 1,
  "DeploymentStatus": [
    {
      "Status": 3,
      "Time": 1700000000
    }
  ],
  "EndpointId": 10,
  "EntryPoint": "docker-compose.yml",
  "Env": "<redacted>",
  "FromAppTemplate": false,
  "GitConfig": null,
  "Id": 123,
  "Name": "esphome",
  "Namespace": "",
  "Option": {
    "HelmAtomic": false,
    "Prune": true
  },
  "ProjectPath": "<project path>",
  "ResourceControl": null,
  "Status": 3,
  "SwarmId": "<swarm ID>",
  "Type": 1,
  "UpdateDate": 1700000000,
  "UpdatedBy": "<user>"
}
```

All top-level keys from the captured response are shown, including the nested `DeploymentStatus` and `Option` fields. `AdditionalFiles` and `Env` values are redacted; IDs, timestamps, and user values are illustrative.

Multiple Portainer instances are supported. `config_entry_id` can be omitted when exactly one instance is loaded. When multiple instances are loaded, select the desired instance in the action editor or supply its config entry ID:

```yaml
action: portainer_utils.stack_redeploy
data:
  config_entry_id: 0123456789abcdef0123456789abcdef
  name: my-stack
```

## Development

Requires Python 3.14.2+ and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run ruff check custom_components/portainer_utils
uv run python -m compileall -q custom_components/portainer_utils
uv run python -m unittest discover -s tests -v
```

`uv sync` creates the project virtual environment and installs Home Assistant for editor type completion, along with the integration's development tools.
