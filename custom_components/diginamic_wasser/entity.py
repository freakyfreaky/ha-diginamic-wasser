"""Basisklasse der Entitäten."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_METER_NUMBER, DOMAIN
from .coordinator import DiginamicCoordinator


class DiginamicEntity(CoordinatorEntity[DiginamicCoordinator]):
    """Gemeinsame Basis: ein Gerät je Zähler."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DiginamicCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        meter_number = entry.data[CONF_METER_NUMBER]
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        # Die Zählernummer ist zugleich das Portal-Passwort: nur die letzten
        # vier Stellen erscheinen in Gerätenamen und damit in Entitäts-IDs.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id or meter_number)},
            name=f"Wasserzähler …{meter_number[-4:]}",
            manufacturer="Netze BW diginamic",
            model=coordinator.data.meter.get("meter_type"),
        )
