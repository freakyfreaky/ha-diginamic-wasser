"""Historie aus dem Portal in die Langzeitstatistik nachtragen.

Der Zählerstand-Sensor ist ein ``total_increasing``-Sensor. Home Assistant führt
dafür eine Summe, die beim ersten Wert bei 0 beginnt und danach mit dem Zählerstand
mitläuft. Die Differenz ``Summe - Zählerstand`` bleibt dabei konstant (``k``).

Die historischen Werte werden mit genau diesem ``k`` geschrieben
(``Summe = Zählerstand + k``). Dadurch schließt die Historie ohne Sprung an die
Live-Statistik an, und die Verbrauchsdifferenzen im Energie-Dashboard stimmen.
Die Summen vor dem Start des Live-Sensors sind deshalb negativ, das ist gewollt.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import logging
from typing import Any

from homeassistant.components import persistent_notification
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    get_last_short_term_statistics,
    get_last_statistics,
    statistics_during_period,
)
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import VolumeConverter

from .api import DiginamicError, parse_timestamp
from .const import DOMAIN
from .coordinator import DiginamicConfigEntry

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class HistoryResult:
    """Ergebnis eines Imports."""

    imported: int
    first: datetime | None = None
    last: datetime | None = None


def _error(key: str, **placeholders: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _hour_start(value: datetime) -> datetime:
    return dt_util.as_utc(value).replace(minute=0, second=0, microsecond=0)


def _row_start(value: Any) -> datetime:
    if isinstance(value, datetime):
        return dt_util.as_utc(value)
    return dt_util.utc_from_timestamp(value)


def _find_anchor(
    hass: HomeAssistant, entity_id: str
) -> tuple[float, set[datetime]] | None:
    """Konstante ``k`` (Summe - Zählerstand) und vorhandene Stundenzeilen ermitteln."""
    row: dict[str, Any] | None = None
    for getter in (get_last_short_term_statistics, get_last_statistics):
        rows = getter(hass, 1, entity_id, False, {"state", "sum"}).get(entity_id)
        if rows and rows[0].get("state") is not None and rows[0].get("sum") is not None:
            row = rows[0]
            break
    if row is None:
        return None

    existing = statistics_during_period(
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        {entity_id},
        "hour",
        None,
        {"state"},
    ).get(entity_id, [])
    return float(row["sum"]) - float(row["state"]), {
        _row_start(r["start"]) for r in existing
    }


async def async_import_history(
    hass: HomeAssistant, entry: DiginamicConfigEntry
) -> HistoryResult:
    """Alle Zählerstände des Portals als Langzeitstatistik nachtragen."""
    coordinator = entry.runtime_data
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{entry.unique_id}_meter_reading"
    )
    if entity_id is None:
        raise _error("sensor_missing")

    try:
        readings = await coordinator.client.get_meter_readings(
            date(2000, 1, 1), dt_util.now().date()
        )
    except DiginamicError as err:
        raise _error("portal_error", error=str(err)) from err

    # Eine Zeile je Stunde (bei Doppelten gewinnt der spätere Wert)
    points: dict[datetime, float] = {}
    for reading in sorted(
        (r for r in readings if r.get("meter_reading") is not None and r.get("timestamp")),
        key=lambda r: parse_timestamp(r["timestamp"]),
    ):
        hour = _hour_start(parse_timestamp(reading["timestamp"]))
        points[hour] = float(reading["meter_reading"])
    if not points:
        raise _error("no_readings")

    anchor = await get_instance(hass).async_add_executor_job(
        _find_anchor, hass, entity_id
    )
    if anchor is None:
        raise _error("no_statistics")
    k, existing_hours = anchor

    statistics = [
        StatisticData(start=hour, state=value, sum=value + k)
        for hour, value in sorted(points.items())
        if hour not in existing_hours
    ]
    if not statistics:
        return HistoryResult(imported=0)

    metadata = StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=None,
        source="recorder",
        statistic_id=entity_id,
        unit_class=VolumeConverter.UNIT_CLASS,
        unit_of_measurement=UnitOfVolume.CUBIC_METERS,
    )
    async_import_statistics(hass, metadata, statistics)
    _LOGGER.info(
        "%s Zählerstände für %s in die Langzeitstatistik importiert",
        len(statistics),
        entity_id,
    )
    return HistoryResult(
        imported=len(statistics),
        first=statistics[0]["start"],
        last=statistics[-1]["start"],
    )


def notify_result(
    hass: HomeAssistant, entry: DiginamicConfigEntry, result: HistoryResult
) -> None:
    """Dauerhafte Benachrichtigung mit dem Ergebnis anzeigen."""
    german = hass.config.language.startswith("de")
    if result.imported == 0:
        message = (
            "Es gab nichts nachzutragen: Für alle Zählerstände des Portals "
            "existiert bereits eine Statistik."
            if german
            else "Nothing to import: statistics already exist for every portal reading."
        )
    else:
        first = dt_util.as_local(result.first).strftime("%d.%m.%Y")
        last = dt_util.as_local(result.last).strftime("%d.%m.%Y")
        message = (
            f"{result.imported} Zählerstände ({first} bis {last}) wurden in die "
            "Langzeitstatistik übernommen. Im Energie-Dashboard erscheinen sie "
            "nach wenigen Augenblicken."
            if german
            else f"{result.imported} meter readings ({first} to {last}) were added "
            "to the long-term statistics. They show up in the Energy dashboard "
            "within moments."
        )
    persistent_notification.async_create(
        hass,
        message,
        title="diginamic Wasserzähler",
        notification_id=f"{DOMAIN}_history_{entry.entry_id}",
    )
