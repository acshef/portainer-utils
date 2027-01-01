from __future__ import annotations

import logging
import typing as t

import requests
import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import selector

from .api import PortainerClient
from .const import (
    CONF_TIMEOUT,
    CONF_TOKEN,
    CONF_URL,
    CONF_VERIFY_SSL,
    DEFAULT_STACK_REDEPLOY_PRUNE,
    DEFAULT_STACK_REDEPLOY_PULL_IMAGE,
    DEFAULT_TIMEOUT,
    DEFAULT_VERIFY_SSL,
    DOMAIN,
    OPT_STACK_REDEPLOY_PRUNE,
    OPT_STACK_REDEPLOY_PULL_IMAGE,
)


_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
        ),
        vol.Required(CONF_TOKEN): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
        vol.Optional(CONF_VERIFY_SSL, default=DEFAULT_VERIFY_SSL): bool,
        vol.Optional(CONF_TIMEOUT, default=DEFAULT_TIMEOUT): vol.All(
            vol.Coerce(float), vol.Range(min=1.0)
        ),
    }
)


def _defaults_schema(
    prune_default: bool = DEFAULT_STACK_REDEPLOY_PRUNE,
    pull_image_default: bool = DEFAULT_STACK_REDEPLOY_PULL_IMAGE,
) -> vol.Schema:
    return vol.Schema(
        {
            vol.Optional(OPT_STACK_REDEPLOY_PRUNE, default=prune_default): bool,
            vol.Optional(
                OPT_STACK_REDEPLOY_PULL_IMAGE, default=pull_image_default
            ): bool,
        }
    )


class CannotConnect(HomeAssistantError):
    """Error to indicate we cannot connect to Portainer."""


class InvalidAuth(HomeAssistantError):
    """Error to indicate invalid Portainer credentials."""


def _validate_connection(data: dict[str, t.Any]) -> None:
    """Validate the Portainer URL and access token synchronously."""
    try:
        with PortainerClient(
            data[CONF_URL],
            data[CONF_TOKEN],
            verify_ssl=data.get(CONF_VERIFY_SSL, DEFAULT_VERIFY_SSL),
            timeout=data.get(CONF_TIMEOUT, DEFAULT_TIMEOUT),
        ) as client:
            client.list_endpoints()
    except requests.exceptions.HTTPError as exc:
        if exc.response is not None and exc.response.status_code in (401, 403):
            raise InvalidAuth from exc
        raise CannotConnect from exc
    except requests.exceptions.RequestException as exc:
        raise CannotConnect from exc


async def async_validate_input(hass: HomeAssistant, data: dict[str, t.Any]) -> None:
    """Validate user input by calling the Portainer API in the executor."""
    await hass.async_add_executor_job(_validate_connection, data)


class PortainerUtilsConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Portainer Utils."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, t.Any] = {}

    async def async_step_user(
        self, user_input: dict[str, t.Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step (Portainer URL and access token)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            normalized_url = user_input[CONF_URL].strip().rstrip("/")
            cleaned_input = {
                **user_input,
                CONF_URL: normalized_url,
                CONF_TOKEN: user_input[CONF_TOKEN].strip(),
            }
            try:
                await async_validate_input(self.hass, cleaned_input)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except Exception:
                _LOGGER.exception("Unexpected exception validating Portainer connection")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(normalized_url.lower())
                self._abort_if_unique_id_configured()
                self._data = cleaned_input
                return await self.async_step_defaults()

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_DATA_SCHEMA, user_input
            ),
            errors=errors,
        )

    async def async_step_defaults(
        self, user_input: dict[str, t.Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the second step (default options for commands)."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._data[CONF_URL],
                data=self._data,
                options=user_input,
            )

        return self.async_show_form(
            step_id="defaults",
            data_schema=_defaults_schema(),
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> PortainerUtilsOptionsFlow:
        """Return the options flow handler."""
        return PortainerUtilsOptionsFlow()


class PortainerUtilsOptionsFlow(OptionsFlowWithReload):
    """Handle options flow for Portainer Utils."""

    async def async_step_init(
        self, user_input: dict[str, t.Any] | None = None
    ) -> ConfigFlowResult:
        """Manage default options for commands."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        opts = self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=_defaults_schema(
                prune_default=opts.get(
                    OPT_STACK_REDEPLOY_PRUNE, DEFAULT_STACK_REDEPLOY_PRUNE
                ),
                pull_image_default=opts.get(
                    OPT_STACK_REDEPLOY_PULL_IMAGE, DEFAULT_STACK_REDEPLOY_PULL_IMAGE
                ),
            ),
        )
