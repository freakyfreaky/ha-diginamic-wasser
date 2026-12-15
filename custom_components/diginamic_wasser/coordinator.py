"""DataUpdateCoordinator für den diginamic-Wasserzähler."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    DiginamicClient,
    DiginamicError,
    latest_consumption,
    latest_reading,
    parse_timestamp,
)
from .const import CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS, DOMAIN

_LOGGER = logging.getLogger(__name__)

type DiginamicConfigEntry = ConfigEntry[DiginamicCoordinator]


@dataclass
class MeterData:
    """Aufbereitete Daten des Zählers."""

    meter: dict[str, Any]
    reading: float | None = None
    reading_time: datetime | None = None
    consumption: float | None = None
    consumption_date: date | None = None
    notifications: list[dict[str, Any]] = field(default_factory=list)


class DiginamicCoordinator(DataUpdateCoordinator[MeterData]):
    """Holt Zählerstand, Tagesverbrauch und Alarme in einem Rutsch."""

    config_entry: DiginamicConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: DiginamicConfigEntry,
        client: DiginamicClient,
    ) -> None:
        hours = entry.options.get(CONF_SCAN_INTERVAL_HOURS, DEFAULT_SCAN_INTERVAL_HOURS)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(hours=hours),
        )
        self.client = client

    async def _async_update_data(self) -> MeterData:
        today = dt_util.now().date()
        try:
            meter = await self.client.get_meter()
            readings = await self.client.get_meter_readings(
                today - timedelta(days=7), today
            )
            if not readings:
                # Funkloch o. ä.: Fenster vergrößern, damit der Sensor nicht leer bleibt
                readings = await self.client.get_meter_readings(
                    today - timedelta(days=90), today
                )
        except DiginamicError as err:
            raise UpdateFailed(f"Abruf fehlgeschlagen: {err}") from err

        previous = self.data
        data = MeterData(meter=meter)

        if (reading := latest_reading(readings)) is not None:
            data.reading = float(reading["meter_reading"])
            data.reading_time = parse_timestamp(reading["timestamp"])

        # Verbrauch und Alarme sind nachrangig: bei Fehlern alte Werte behalten
        try:
            items = await self.client.get_consumption(
                today - timedelta(days=7), today, "d"
            )
            if (item := latest_consumption(items)) is not None:
                data.consumption = float(item["consumption"])
                data.consumption_date = date.fromisoformat(item["timestamp"][:10])
        except DiginamicError as err:
            _LOGGER.debug("Tagesverbrauch nicht abrufbar: %s", err)
            if previous:
                data.consumption = previous.consumption
                data.consumption_date = previous.consumption_date

        try:
            data.notifications = await self.client.get_notifications()
        except DiginamicError as err:
            _LOGGER.debug("Alarme nicht abrufbar: %s", err)
            if previous:
                data.notifications = previous.notifications

        return data
