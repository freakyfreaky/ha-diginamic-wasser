"""Integration für Wasserzähler im diginamic-Bürgerportal (Netze BW)."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DiginamicClient
from .const import CONF_METER_NUMBER, CONF_TENANT
from .coordinator import DiginamicConfigEntry, DiginamicCoordinator

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: DiginamicConfigEntry) -> bool:
    """Integration aus einem Config-Eintrag einrichten."""
    client = DiginamicClient(
        async_get_clientsession(hass),
        entry.data[CONF_TENANT],
        entry.data[CONF_METER_NUMBER],
    )
    coordinator = DiginamicCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DiginamicConfigEntry) -> bool:
    """Einträge entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_options_updated(
    hass: HomeAssistant, entry: DiginamicConfigEntry
) -> None:
    """Bei geänderten Optionen (Abfrageintervall) neu laden."""
    await hass.config_entries.async_reload(entry.entry_id)
