import unittest
from types import SimpleNamespace

from homeassistant.exceptions import HomeAssistantError

from custom_components.portainer_utils.const import (
    ATTR_CONFIG_ENTRY_ID,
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
from custom_components.portainer_utils.services import async_setup_services


class _FakeClient:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []

    def redeploy_stack(self, name: str, **kwargs: object) -> dict[str, str]:
        self.calls.append((name, kwargs))
        return {"Name": name}


class _FakeEntry:
    def __init__(self, entry_id: str, options: dict) -> None:
        self.entry_id = entry_id
        self.options = options
        self.runtime_data = _FakeClient()


class _FakeConfigEntries:
    def __init__(self, entries: list[_FakeEntry]) -> None:
        self._entries = entries

    def async_loaded_entries(self, domain: str) -> list[_FakeEntry]:
        assert domain == DOMAIN
        return self._entries


class _FakeServices:
    def async_register(self, domain: str, service: str, handler, **kwargs: object) -> None:
        assert domain == DOMAIN
        assert service == SERVICE_STACK_REDEPLOY
        self.handler = handler
        self.registration_options = kwargs


class _FakeHass:
    def __init__(self, entries: list[_FakeEntry]) -> None:
        self.config_entries = _FakeConfigEntries(entries)
        self.services = _FakeServices()

    async def async_add_executor_job(self, target):
        return target()


class StackRedeployServiceTests(unittest.IsolatedAsyncioTestCase):
    async def _call_service(
        self, entries: list[_FakeEntry], data: dict
    ) -> tuple[_FakeHass, dict]:
        hass = _FakeHass(entries)
        async_setup_services(hass)
        response = await hass.services.handler(SimpleNamespace(data=data))
        return hass, response

    async def test_uses_only_entry_and_its_configured_defaults(self) -> None:
        entry = _FakeEntry(
            "entry-1",
            {
                OPT_STACK_REDEPLOY_PRUNE: False,
                OPT_STACK_REDEPLOY_PULL_IMAGE: True,
            },
        )

        hass, response = await self._call_service([entry], {ATTR_NAME: "web"})

        self.assertEqual(response, {"Name": "web"})
        self.assertEqual(
            entry.runtime_data.calls,
            [
                (
                    "web",
                    {
                        "endpoint": None,
                        "prune": False,
                        "pull_image": True,
                    },
                )
            ],
        )
        self.assertIsNotNone(hass.services.registration_options["schema"])

    async def test_uses_integration_defaults_when_entry_options_are_empty(self) -> None:
        entry = _FakeEntry("entry-1", {})

        await self._call_service([entry], {ATTR_NAME: "web"})

        self.assertEqual(
            entry.runtime_data.calls[0][1],
            {
                "endpoint": None,
                "prune": DEFAULT_STACK_REDEPLOY_PRUNE,
                "pull_image": DEFAULT_STACK_REDEPLOY_PULL_IMAGE,
            },
        )

    async def test_selects_requested_entry_and_allows_per_call_overrides(self) -> None:
        first = _FakeEntry("entry-1", {})
        second = _FakeEntry(
            "entry-2",
            {
                OPT_STACK_REDEPLOY_PRUNE: True,
                OPT_STACK_REDEPLOY_PULL_IMAGE: True,
            },
        )

        await self._call_service(
            [first, second],
            {
                ATTR_CONFIG_ENTRY_ID: "entry-2",
                ATTR_NAME: "web",
                ATTR_PRUNE: False,
                ATTR_PULL_IMAGE: False,
            },
        )

        self.assertEqual(first.runtime_data.calls, [])
        self.assertEqual(
            second.runtime_data.calls[0][1],
            {"endpoint": None, "prune": False, "pull_image": False},
        )

    async def test_requires_entry_id_when_multiple_entries_are_loaded(self) -> None:
        first = _FakeEntry("entry-1", {})
        second = _FakeEntry("entry-2", {})
        hass = _FakeHass([first, second])
        async_setup_services(hass)

        with self.assertRaisesRegex(HomeAssistantError, "Specify config_entry_id"):
            await hass.services.handler(SimpleNamespace(data={ATTR_NAME: "web"}))

        self.assertEqual(first.runtime_data.calls, [])
        self.assertEqual(second.runtime_data.calls, [])

    async def test_rejects_an_entry_id_that_is_not_loaded(self) -> None:
        entry = _FakeEntry("entry-1", {})
        hass = _FakeHass([entry])
        async_setup_services(hass)

        with self.assertRaisesRegex(HomeAssistantError, "is not loaded"):
            await hass.services.handler(
                SimpleNamespace(data={ATTR_CONFIG_ENTRY_ID: "missing", ATTR_NAME: "web"})
            )


if __name__ == "__main__":
    unittest.main()
