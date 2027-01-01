from __future__ import annotations

import typing as t

import requests
import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .api import PortainerClient
from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_ENDPOINT,
    ATTR_NAME,
    ATTR_PRUNE,
    ATTR_PULL_IMAGE,
    DEFAULT_STACK_REDEPLOY_PRUNE,
    DEFAULT_STACK_REDEPLOY_PULL_IMAGE,
    DOMAIN,
    OPT_STACK_REDEPLOY_PRUNE,
    OPT_STACK_REDEPLOY_PULL_IMAGE,
    SERVICE_STACK_REDEPLOY,
)


type PortainerConfigEntry = ConfigEntry[PortainerClient]


def _validate_endpoint(value: t.Any) -> str | int:
    if isinstance(value, bool):
        raise vol.Invalid("endpoint must be a string or integer, not a boolean")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip():
        return value
    raise vol.Invalid("endpoint must be a non-empty string or integer")


STACK_REDEPLOY_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_NAME): cv.string,
        vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Optional(ATTR_ENDPOINT): _validate_endpoint,
        vol.Optional(ATTR_PRUNE): cv.boolean,
        vol.Optional(ATTR_PULL_IMAGE): cv.boolean,
    }
)


def _get_config_entry(hass: HomeAssistant, call: ServiceCall) -> PortainerConfigEntry:
    """Resolve an explicitly selected entry or the sole loaded entry."""
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    entry_id = call.data.get(ATTR_CONFIG_ENTRY_ID)

    if entry_id is not None:
        for entry in entries:
            if entry.entry_id == entry_id:
                return t.cast(PortainerConfigEntry, entry)
        raise HomeAssistantError(f"Portainer Utils config entry '{entry_id}' is not loaded.")

    if not entries:
        raise HomeAssistantError("No Portainer Utils integration entry is loaded.")
    if len(entries) > 1:
        raise HomeAssistantError("Specify config_entry_id when more than one Portainer Utils entry is loaded.")

    return t.cast(PortainerConfigEntry, entries[0])


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration actions."""

    async def handle_stack_redeploy(call: ServiceCall) -> ServiceResponse:
        entry = _get_config_entry(hass, call)
        opts = entry.options

        name: str = call.data[ATTR_NAME]
        endpoint: str | int | None = call.data.get(ATTR_ENDPOINT)
        prune: bool = call.data.get(
            ATTR_PRUNE,
            opts.get(OPT_STACK_REDEPLOY_PRUNE, DEFAULT_STACK_REDEPLOY_PRUNE),
        )
        pull_image: bool = call.data.get(
            ATTR_PULL_IMAGE,
            opts.get(OPT_STACK_REDEPLOY_PULL_IMAGE, DEFAULT_STACK_REDEPLOY_PULL_IMAGE),
        )

        try:
            result = await hass.async_add_executor_job(
                lambda: entry.runtime_data.redeploy_stack(
                    name,
                    endpoint=endpoint,
                    prune=prune,
                    pull_image=pull_image,
                )
            )
        except (RuntimeError, requests.RequestException) as exc:
            raise HomeAssistantError(str(exc)) from exc

        return result

    hass.services.async_register(
        DOMAIN,
        SERVICE_STACK_REDEPLOY,
        handle_stack_redeploy,
        schema=STACK_REDEPLOY_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
