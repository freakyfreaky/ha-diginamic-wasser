"""Sensoren: Zählerstand, Tagesverbrauch, Zeitpunkt der letzten Messung."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DiginamicConfigEntry, DiginamicCoordinator, MeterData
from .entity import DiginamicEntity


@dataclass(frozen=True, kw_only=True)
class DiginamicSensorDescription(SensorEntityDescription):
    """Sensor-Beschreibung mit Wert-Funktion."""

    value_fn: Callable[[MeterData], float | datetime | None]
    attrs_fn: Callable[[MeterData], dict[str, Any]] | None = None


def _consumption_attrs(data: MeterData) -> dict[str, Any]:
    day: date | None = data.consumption_date
    return {"datum": day.isoformat() if day else None}


SENSORS: tuple[DiginamicSensorDescription, ...] = (
    DiginamicSensorDescription(
        key="meter_reading",
        translation_key="meter_reading",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        value_fn=lambda d: d.reading,
    ),
    DiginamicSensorDescription(
        key="daily_consumption",
        translation_key="daily_consumption",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.CUBIC_METERS,
        suggested_display_precision=3,
        value_fn=lambda d: d.consumption,
        attrs_fn=_consumption_attrs,
    ),
    DiginamicSensorDescription(
        key="last_reading_time",
        translation_key="last_reading_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda d: d.reading_time,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DiginamicConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen."""
    coordinator = entry.runtime_data
    async_add_entities(DiginamicSensor(coordinator, desc) for desc in SENSORS)


class DiginamicSensor(DiginamicEntity, SensorEntity):
    """Ein Sensor des Wasserzählers."""

    entity_description: DiginamicSensorDescription

    def __init__(
        self,
        coordinator: DiginamicCoordinator,
        description: DiginamicSensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | datetime | None:
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator.data)
