"""Binärsensor: Alarmmeldung des Zählers (Leckage, Rückfluss, ...)."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DiginamicConfigEntry, DiginamicCoordinator
from .entity import DiginamicEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DiginamicConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Alarm-Sensor anlegen."""
    async_add_entities([DiginamicAlarmSensor(entry.runtime_data)])


class DiginamicAlarmSensor(DiginamicEntity, BinarySensorEntity):
    """An, sobald das Portal mindestens eine Meldung zum Zähler führt."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "alarm"

    def __init__(self, coordinator: DiginamicCoordinator) -> None:
        super().__init__(coordinator, "alarm")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.notifications)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"meldungen": self.coordinator.data.notifications}
