"""Tests der Integration in einer echten Home-Assistant-Testumgebung.

Das Portal wird dabei durch die echten Antworten von heute ersetzt.
"""

from unittest.mock import AsyncMock, patch

import pytest

from homeassistant.config_entries import ConfigEntryState
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.diginamic_wasser.api import DiginamicAuthError, DiginamicConnectionError
from custom_components.diginamic_wasser.const import (
    CONF_METER_NUMBER,
    CONF_SCAN_INTERVAL_HOURS,
    CONF_TENANT,
    DOMAIN,
)

pytestmark = pytest.mark.usefixtures("enable_custom_integrations")

METER = "ABCD1234567890"
TENANT = "rietheim-weilheim"
UNIQUE = f"{TENANT}_{METER}".lower()
CLIENT = "custom_components.diginamic_wasser.api.DiginamicClient"

METER_INFO = {"meter_number": METER, "meter_size": "Q3=4", "branch": 8, "meter_type": "ZENNER IUWS"}
READINGS = [
    {"meter_reading": 77.112, "unit": "m³", "timestamp": "2026-12-13T22:59:59.999999Z"},
    {"meter_reading": 77.178, "unit": "m³", "timestamp": "2026-12-14T22:59:59.999999Z"},
    {"meter_reading": 76.634, "unit": "m³", "timestamp": "2026-12-12T22:59:59.999999Z"},
]
CONSUMPTION = [
    {"consumption": 0.1167, "timestamp": "2026-12-12", "unit": "m³"},
    {"consumption": 0.4608333333285515, "timestamp": "2026-12-13", "unit": "m³"},
]


def portal(notifications=None, history=None):
    """Portal-Ersatz; ``history`` wird für Abfragen ab dem Jahr 2000 geliefert."""

    async def readings(date_from, date_to):
        return history if history is not None and date_from.year == 2000 else READINGS

    return patch.multiple(
        CLIENT,
        get_meter=AsyncMock(return_value=METER_INFO),
        get_meter_readings=AsyncMock(side_effect=readings),
        get_consumption=AsyncMock(return_value=CONSUMPTION),
        get_notifications=AsyncMock(return_value=notifications or []),
    )


def make_entry(options=None):
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=UNIQUE,
        data={CONF_METER_NUMBER: METER, CONF_TENANT: TENANT},
        options=options or {},
    )


def entity_id(hass, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{UNIQUE}_{key}")


async def test_flow_creates_entry(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert result["type"] is FlowResultType.FORM

    with portal(), patch("custom_components.diginamic_wasser.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_METER_NUMBER: f" {METER} ", CONF_TENANT: "Rietheim-Weilheim"}
        )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Wasserzähler …7890"
    assert result["data"] == {CONF_METER_NUMBER: METER, CONF_TENANT: TENANT}
    assert METER not in result["title"]


async def test_flow_errors_then_recovers(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    user_input = {CONF_METER_NUMBER: METER, CONF_TENANT: TENANT}

    with patch(f"{CLIENT}.get_meter", AsyncMock(side_effect=DiginamicAuthError)):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_meter"}

    with patch(f"{CLIENT}.get_meter", AsyncMock(side_effect=DiginamicConnectionError)):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert result["errors"] == {"base": "cannot_connect"}

    with portal(), patch("custom_components.diginamic_wasser.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_flow_rejects_duplicate(hass):
    make_entry().add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    with portal():
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_METER_NUMBER: METER, CONF_TENANT: TENANT}
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_sensors_have_expected_values(hass):
    entry = make_entry()
    entry.add_to_hass(hass)
    with portal():
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    reading = hass.states.get(entity_id(hass, "sensor", "meter_reading"))
    assert reading.state == "77.178"
    assert reading.attributes["unit_of_measurement"] == "m³"
    assert reading.attributes["device_class"] == "water"
    assert reading.attributes["state_class"] == "total_increasing"

    consumption = hass.states.get(entity_id(hass, "sensor", "daily_consumption"))
    assert abs(float(consumption.state) - 0.4608333) < 1e-5
    assert consumption.attributes["datum"] == "2026-12-13"

    ts = hass.states.get(entity_id(hass, "sensor", "last_reading_time"))
    assert ts.state.startswith("2026-12-14T22:59:59")

    alarm = hass.states.get(entity_id(hass, "binary_sensor", "alarm"))
    assert alarm.state == "off"


async def test_alarm_turns_on_with_notification(hass):
    entry = make_entry()
    entry.add_to_hass(hass)
    with portal(notifications=[{"type": "leak"}]):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    alarm = hass.states.get(entity_id(hass, "binary_sensor", "alarm"))
    assert alarm.state == "on"
    assert alarm.attributes["meldungen"] == [{"type": "leak"}]


async def test_setup_retries_when_portal_down(hass):
    entry = make_entry()
    entry.add_to_hass(hass)
    with patch(f"{CLIENT}.get_meter", AsyncMock(side_effect=DiginamicConnectionError)):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_options_flow_sets_interval(hass):
    entry = make_entry()
    entry.add_to_hass(hass)
    with portal():
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.FORM
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {CONF_SCAN_INTERVAL_HOURS: 12}
        )
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options[CONF_SCAN_INTERVAL_HOURS] == 12
    assert entry.runtime_data.update_interval.total_seconds() == 12 * 3600


async def test_unload(hass):
    entry = make_entry()
    entry.add_to_hass(hass)
    with portal():
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
