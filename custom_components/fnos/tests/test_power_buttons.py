"""Tests for the fnOS shutdown and reboot buttons.

The tests execute the production code paths of ``coordinator.py`` and
``button.py`` with stub modules for Home Assistant and pyfnos, so they run
without a Home Assistant installation and without a real NAS.
"""

import asyncio
import importlib
import sys
import types
import unittest
from pathlib import Path

COMPONENT_PATH = Path(__file__).resolve().parents[1]
PACKAGE_NAME = "fnos_power_under_test"


def _install_module(name: str, **attributes):
    """Register a stub module and expose it on its parent package."""
    module = types.ModuleType(name)
    for key, value in attributes.items():
        setattr(module, key, value)

    sys.modules[name] = module

    parent_name, _, child_name = name.rpartition(".")
    if parent_name:
        parent = sys.modules.get(parent_name)
        if parent is None:
            parent = types.ModuleType(parent_name)
            sys.modules[parent_name] = parent
        setattr(parent, child_name, module)

    return module


class HomeAssistantError(Exception):
    """Stub of ``homeassistant.exceptions.HomeAssistantError``."""


class ConfigEntryAuthFailed(HomeAssistantError):
    """Stub of ``homeassistant.exceptions.ConfigEntryAuthFailed``."""


class NotConnectedError(Exception):
    """Stub of ``fnos.NotConnectedError``."""


class DataUpdateCoordinator:
    """Stub of ``DataUpdateCoordinator`` keeping the config entry."""

    def __init__(self, hass, logger, **kwargs):  # pylint: disable=unused-argument
        self.hass = hass
        self.config_entry = kwargs.get("config_entry")


class CoordinatorEntity:
    """Stub of ``CoordinatorEntity`` storing the coordinator."""

    def __init__(self, coordinator):
        self.coordinator = coordinator

    def __class_getitem__(cls, item):  # pylint: disable=unused-argument
        return cls


class ButtonEntity:
    """Stub of ``ButtonEntity`` exposing its public entity properties."""

    @property
    def entity_category(self):
        """Return the entity category declared by the entity."""
        return getattr(self, "_attr_entity_category", None)

    @property
    def device_class(self):
        """Return the button device class declared by the entity."""
        return getattr(self, "_attr_device_class", None)

    @property
    def unique_id(self):
        """Return the unique id declared by the entity."""
        return getattr(self, "_attr_unique_id", None)

    @property
    def translation_key(self):
        """Return the translation key declared by the entity."""
        return getattr(self, "_attr_translation_key", None)


class ButtonDeviceClass:
    """Stub of ``ButtonDeviceClass``."""

    RESTART = "restart"


class EntityCategory:
    """Stub of ``EntityCategory``."""

    CONFIG = "config"


def _install_stubs():
    """Register the Home Assistant and pyfnos stubs once."""
    if PACKAGE_NAME in sys.modules:
        return

    _install_module("homeassistant")
    _install_module("homeassistant.core", HomeAssistant=object)
    _install_module("homeassistant.const", EntityCategory=EntityCategory)
    _install_module(
        "homeassistant.exceptions",
        HomeAssistantError=HomeAssistantError,
        ConfigEntryAuthFailed=ConfigEntryAuthFailed,
    )
    _install_module(
        "homeassistant.config_entries", ConfigEntry=object
    )
    _install_module(
        "homeassistant.helpers",
    )
    _install_module(
        "homeassistant.helpers.update_coordinator",
        DataUpdateCoordinator=DataUpdateCoordinator,
        CoordinatorEntity=CoordinatorEntity,
    )
    _install_module("homeassistant.helpers.device_registry", DeviceInfo=dict)
    _install_module(
        "homeassistant.helpers.entity_platform",
        AddEntitiesCallback=object,
    )
    _install_module(
        "homeassistant.components",
    )
    _install_module(
        "homeassistant.components.button",
        ButtonEntity=ButtonEntity,
        ButtonDeviceClass=ButtonDeviceClass,
    )
    _install_module(
        "fnos",
        SystemInfo=lambda client: client,
        ResourceMonitor=lambda client: client,
        Store=lambda client: client,
        NotConnectedError=NotConnectedError,
    )

    package = types.ModuleType(PACKAGE_NAME)
    package.__path__ = [str(COMPONENT_PATH)]
    package.FnosData = object
    sys.modules[PACKAGE_NAME] = package


_install_stubs()
COORDINATOR = importlib.import_module(f"{PACKAGE_NAME}.coordinator")
BUTTON = importlib.import_module(f"{PACKAGE_NAME}.button")


class FakeClient:
    """Minimal stand-in for ``fnos.FnosClient``.

    ``requests`` is a queue of outcomes: a dict is returned as the response,
    an exception instance is raised instead.
    """

    def __init__(self, connected=True, requests=(), reconnect_error=None):
        self.connected = connected
        self.requests = list(requests)
        self.reconnect_error = reconnect_error
        self.sent = []
        self.reconnects = 0

    async def reconnect(self):
        """Record the reconnect attempt and apply the configured behaviour."""
        self.reconnects += 1
        if self.reconnect_error is not None:
            raise self.reconnect_error
        self.connected = True
        return True

    async def request_payload_with_response(self, req, payload, timeout):
        """Record the request and return or raise the scripted outcome."""
        del payload, timeout
        self.sent.append(req)
        outcome = self.requests.pop(0)
        if isinstance(outcome, NotConnectedError):
            # pyfnos only raises this while the client reports disconnection.
            self.connected = False
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


def _make_coordinator(api):
    entry = types.SimpleNamespace(title="test-nas", options={})
    return COORDINATOR.FnosSystemCoordinator(None, entry, api)


def _run(coroutine):
    return asyncio.run(coroutine)


class PowerRequestTests(unittest.TestCase):
    """Behaviour of the coordinator power request helper."""

    def test_poweroff_is_accepted(self):
        api = FakeClient(requests=[{"result": "succ", "reqid": "1"}])
        coordinator = _make_coordinator(api)

        _run(coordinator.async_poweroff())

        self.assertEqual(api.sent, ["power.poweroff"])
        self.assertEqual(api.reconnects, 0)

    def test_reboot_is_accepted(self):
        api = FakeClient(requests=[{"result": "succ"}])
        coordinator = _make_coordinator(api)

        _run(coordinator.async_reboot())

        self.assertEqual(api.sent, ["power.reboot"])

    def test_failed_result_is_reported_as_error(self):
        api = FakeClient(
            requests=[{"result": "fail", "errmsg": "permission denied"}]
        )
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerError) as context:
            _run(coordinator.async_poweroff())

        self.assertIn("permission denied", str(context.exception))
        self.assertNotIsInstance(
            context.exception, COORDINATOR.FnosPowerResultUncertain
        )

    def test_errno_is_reported_as_error(self):
        api = FakeClient(requests=[{"errno": 65534, "errmsg": "denied"}])
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerError):
            _run(coordinator.async_reboot())

    def test_reconnects_before_sending_when_disconnected(self):
        api = FakeClient(connected=False, requests=[{"result": "succ"}])
        coordinator = _make_coordinator(api)

        _run(coordinator.async_poweroff())

        self.assertEqual(api.reconnects, 1)
        self.assertEqual(api.sent, ["power.poweroff"])

    def test_reconnect_failure_is_reported_and_nothing_is_sent(self):
        api = FakeClient(connected=False, reconnect_error=OSError("timeout"))
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerError):
            _run(coordinator.async_poweroff())

        self.assertEqual(api.sent, [])

    def test_reconnect_auth_failure_is_not_swallowed(self):
        api = FakeClient(
            connected=False, reconnect_error=ConfigEntryAuthFailed("reauth")
        )
        coordinator = _make_coordinator(api)

        with self.assertRaises(ConfigEntryAuthFailed):
            _run(coordinator.async_poweroff())

        self.assertEqual(api.sent, [])

    def test_retry_after_dropped_connection_still_not_connected(self):
        api = FakeClient(
            requests=[NotConnectedError("closed"), NotConnectedError("closed")]
        )
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerError):
            _run(coordinator.async_poweroff())

        self.assertEqual(len(api.sent), 2)
        self.assertEqual(api.reconnects, 1)

    def test_send_failure_is_reported_as_uncertain(self):
        api = FakeClient(requests=[RuntimeError("socket closed")])
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerResultUncertain):
            _run(coordinator.async_poweroff())

        self.assertEqual(len(api.sent), 1)

    def test_response_timeout_is_reported_as_uncertain(self):
        api = FakeClient(requests=[Exception("request timed out")])
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerResultUncertain):
            _run(coordinator.async_poweroff())

        self.assertEqual(len(api.sent), 1)
        self.assertEqual(api.reconnects, 0)

    def test_uncertain_outcome_is_never_retried(self):
        api = FakeClient(
            requests=[RuntimeError("socket closed"), {"result": "succ"}]
        )
        coordinator = _make_coordinator(api)

        with self.assertRaises(COORDINATOR.FnosPowerResultUncertain):
            _run(coordinator.async_poweroff())

        self.assertEqual(api.sent, ["power.poweroff"])

    def test_unexpected_responses_are_reported_as_uncertain(self):
        for response in (None, {}, [], {"result": "weird"}, {"data": {}}):
            with self.subTest(response=response):
                api = FakeClient(requests=[response])
                coordinator = _make_coordinator(api)

                with self.assertRaises(
                    COORDINATOR.FnosPowerResultUncertain
                ):
                    _run(coordinator.async_poweroff())


class PowerButtonTests(unittest.TestCase):
    """Behaviour of the button entities."""

    def _button(self, api, key="shutdown", action_name="async_poweroff"):
        coordinator = _make_coordinator(api)
        return BUTTON.FnosPowerButton(
            coordinator,
            key=key,
            action=getattr(coordinator, action_name),
            icon="mdi:power",
        )

    def test_setup_entry_adds_both_buttons(self):
        api = FakeClient()
        coordinator = _make_coordinator(api)
        entry = types.SimpleNamespace(
            title="test-nas",
            runtime_data=types.SimpleNamespace(coordinator=coordinator),
        )
        added = []

        _run(BUTTON.async_setup_entry(None, entry, added.extend))

        self.assertEqual(
            [entity.translation_key for entity in added],
            ["shutdown", "reboot"],
        )
        for entity in added:
            self.assertEqual(entity.entity_category, EntityCategory.CONFIG)
            self.assertEqual(entity.unique_id, f"None_{entity.translation_key}")
        self.assertIsNone(added[0].device_class)
        self.assertEqual(added[1].device_class, ButtonDeviceClass.RESTART)

    def test_press_succeeds_without_error(self):
        api = FakeClient(requests=[{"result": "succ"}])
        button = self._button(api)

        _run(button.async_press())

        self.assertEqual(api.sent, ["power.poweroff"])

    def test_press_rejected_request_raises_home_assistant_error(self):
        api = FakeClient(requests=[{"result": "fail", "errmsg": "denied"}])
        button = self._button(api, key="reboot", action_name="async_reboot")

        with self.assertRaises(HomeAssistantError):
            _run(button.async_press())

    def test_press_uncertain_outcome_raises_home_assistant_error(self):
        api = FakeClient(requests=[RuntimeError("socket closed")])
        button = self._button(api)

        with self.assertRaises(HomeAssistantError):
            _run(button.async_press())


if __name__ == "__main__":
    unittest.main()
