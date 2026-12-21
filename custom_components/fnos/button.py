"""fnOS button platform."""
from __future__ import annotations

from collections.abc import Awaitable, Callable
import logging

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import FnosData
from .coordinator import FnosSystemCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,  # pylint: disable=unused-argument
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up fnOS buttons based on a config entry."""
    _LOGGER.debug("[%s] button.async_setup_entry called", entry.title)

    data: FnosData = entry.runtime_data
    coordinator = data.coordinator

    async_add_entities(
        [
            FnosPowerButton(
                coordinator,
                key="shutdown",
                action=coordinator.async_poweroff,
                icon="mdi:power",
            ),
            FnosPowerButton(
                coordinator,
                key="reboot",
                action=coordinator.async_reboot,
                icon="mdi:restart",
                device_class=ButtonDeviceClass.RESTART,
            ),
        ]
    )


class FnosPowerButton(CoordinatorEntity[FnosSystemCoordinator], ButtonEntity):
    """Button that sends a power action to fnOS."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: FnosSystemCoordinator,
        key: str,
        action: Callable[[], Awaitable[None]],
        icon: str,
        device_class: ButtonDeviceClass | None = None,
    ) -> None:
        """Initialize the button."""
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_device_class = device_class
        self._attr_unique_id = f"{coordinator.machine_id}_{key}"
        self._attr_device_info = coordinator.device_info
        self._key = key
        self._action = action

    async def async_press(self) -> None:
        """Send the power action request to fnOS.

        Failures surface as HomeAssistantError subclasses, so Home Assistant
        reports them to the user instead of swallowing them.
        """
        _LOGGER.info(
            "[%s] %s requested from Home Assistant",
            self.coordinator.config_entry.title,
            self._key,
        )

        await self._action()
