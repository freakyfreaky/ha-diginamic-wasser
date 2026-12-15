"""Tests des Historien-Imports gegen eine echte Recorder-Datenbank."""

from datetime import UTC, datetime

import pytest
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from .test_integration import READINGS, entity_id, make_entry, portal

# Echte Anfangswerte des Zählers (Installation, manuelle Ablesung, erster Tageswert)
HISTORY = [
    {"meter_reading": 0, "timestamp": "2025-11-23T23:00:00Z", "meter_reading_type": "M",
     "lifecycle_event": "I"},
    {"meter_reading": 7.394, "timestamp": "2026-01-07T15:39:00Z", "meter_reading_type": "D",
     "lifecycle_event": None},
    {"meter_reading": 10.334, "timestamp": "2026-01-27T22:59:59.999999Z",
     "meter_reading_type": "A", "lifecycle_event": None},
    *READINGS,
]
LIVE_START = datetime(2026, 12, 15, 19, tzinfo=UTC)


def _metadata(eid: str) -> StatisticMetaData:
    return StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=None,
        source="recorder",
        statistic_id=eid,
        unit_class="volume",
        unit_of_measurement="m³",
    )


async def _setup(hass, live_state=77.178, with_live_row=True):
    entry = make_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    eid = entity_id(hass, "sensor", "meter_reading")
    if with_live_row:
        # erste Live-Zeile: HA beginnt die Summe bei 0
        async_import_statistics(
            hass, _metadata(eid), [StatisticData(start=LIVE_START, state=live_state, sum=0.0)]
        )
        await async_wait_recording_done(hass)
    return eid


async def _press(hass):
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": entity_id_button(hass)},
        blocking=True,
    )
    await async_wait_recording_done(hass)


def entity_id_button(hass):
    return entity_id(hass, "button", "import_history")


async def _rows(hass, eid):
    stats = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        {eid},
        "hour",
        None,
        {"state", "sum"},
    )
    return stats[eid]


async def test_history_connects_to_live_sums(recorder_mock, enable_custom_integrations, hass):
    with portal(history=HISTORY):
        eid = await _setup(hass, live_state=77.3)
        await _press(hass)
        rows = await _rows(hass, eid)

    assert len(rows) == len(HISTORY) + 1
    k = 0.0 - 77.3  # Summe - Zählerstand der Live-Zeile
    for row in rows[:-1]:
        assert row["sum"] == pytest.approx(row["state"] + k)
    # Anschluss: Verbrauch zwischen letztem Portalwert und erster Live-Zeile bleibt erhalten
    assert rows[-1]["sum"] - rows[-2]["sum"] == pytest.approx(77.3 - 77.178)
    # Gesamtverbrauch seit Zählerstart = letzter Stand - 0
    assert rows[-2]["sum"] - rows[0]["sum"] == pytest.approx(77.178)
    # Die Differenzen entsprechen den echten Zählerständen (ungleichmäßige Abstände!)
    assert rows[1]["sum"] - rows[0]["sum"] == pytest.approx(7.394)
    assert rows[2]["sum"] - rows[1]["sum"] == pytest.approx(10.334 - 7.394)


async def test_second_run_changes_nothing(recorder_mock, enable_custom_integrations, hass):
    with portal(history=HISTORY):
        eid = await _setup(hass)
        await _press(hass)
        first = await _rows(hass, eid)
        await _press(hass)
        second = await _rows(hass, eid)
    assert first == second


async def test_existing_live_hours_are_not_overwritten(recorder_mock, enable_custom_integrations, hass):
    with portal(history=HISTORY):
        eid = await _setup(hass, with_live_row=False)
        # Live-Zeile mitten in der Historie (gleiche Stunde wie ein Portalwert)
        clash = datetime(2026, 12, 13, 22, tzinfo=UTC)
        async_import_statistics(
            hass, _metadata(eid), [StatisticData(start=clash, state=77.112, sum=5.0)]
        )
        await async_wait_recording_done(hass)
        await _press(hass)
        rows = await _rows(hass, eid)

    live = next(r for r in rows if r["start"] == clash.timestamp())
    assert live["sum"] == 5.0  # unverändert
    assert len(rows) == len(HISTORY)  # Stunde nicht doppelt


async def test_error_without_statistics(recorder_mock, enable_custom_integrations, hass):
    with portal(history=HISTORY):
        await _setup(hass, with_live_row=False)
        with pytest.raises(HomeAssistantError) as err:
            await hass.services.async_call(
                "button", "press", {"entity_id": entity_id_button(hass)}, blocking=True
            )
    assert err.value.translation_key == "no_statistics"


async def test_error_when_portal_down(recorder_mock, enable_custom_integrations, hass):
    from custom_components.diginamic_wasser.api import DiginamicConnectionError
    from unittest.mock import AsyncMock, patch

    with portal(history=HISTORY):
        await _setup(hass)
        with patch(
            "custom_components.diginamic_wasser.api.DiginamicClient.get_meter_readings",
            AsyncMock(side_effect=DiginamicConnectionError("offline")),
        ):
            with pytest.raises(HomeAssistantError) as err:
                await hass.services.async_call(
                    "button", "press", {"entity_id": entity_id_button(hass)}, blocking=True
                )
    assert err.value.translation_key == "portal_error"
