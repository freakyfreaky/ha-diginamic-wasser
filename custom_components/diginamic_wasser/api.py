"""Asynchroner Client für die Bürger-API des diginamic-Portals (Netze BW).

Dieses Modul importiert bewusst nichts aus Home Assistant, damit es
eigenständig getestet werden kann.

Die API ist nicht offiziell dokumentiert. Das Bürgerportal nutzt die
Zählernummer selbst als Bearer-Token (``Authorization: Bearer <Zählernummer>``).
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import API_BASE

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


class DiginamicError(Exception):
    """Allgemeiner Fehler der API."""


class DiginamicConnectionError(DiginamicError):
    """Server nicht erreichbar oder Zeitüberschreitung."""


class DiginamicAuthError(DiginamicError):
    """Zählernummer wurde vom Portal abgelehnt."""


class DiginamicNotFoundError(DiginamicError):
    """Mandant (Gemeinde) oder Pfad nicht gefunden."""


class DiginamicClient:
    """Dünner Client um die Bürger-API."""

    def __init__(
        self, session: aiohttp.ClientSession, tenant: str, meter_number: str
    ) -> None:
        self._session = session
        self._tenant = tenant
        self._meter_number = meter_number

    async def _get(self, path: str, params: dict[str, str] | None = None) -> Any:
        url = f"{API_BASE}/{quote(self._tenant, safe='')}/citizen/api/v1/{path}"
        headers = {
            "Authorization": f"Bearer {self._meter_number}",
            "Accept": "application/json",
        }
        try:
            async with self._session.get(
                url, params=params, headers=headers, timeout=REQUEST_TIMEOUT
            ) as resp:
                if resp.status in (401, 403):
                    raise DiginamicAuthError("Zählernummer wurde abgelehnt")
                if resp.status == 404:
                    raise DiginamicNotFoundError("Mandant oder Zähler nicht gefunden")
                if resp.status >= 400:
                    raise DiginamicError(f"HTTP-Fehler {resp.status}")
                return await resp.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise DiginamicConnectionError(str(err)) from err
        except ValueError as err:  # ungültiges JSON
            raise DiginamicError("Ungültige Antwort des Portals") from err

    @property
    def _meter_path(self) -> str:
        return f"meters/{quote(self._meter_number, safe='')}"

    async def get_meter(self) -> dict[str, Any]:
        """Stammdaten des Zählers (Typ, Größe, ...)."""
        data = await self._get(self._meter_path)
        if not isinstance(data, dict):
            raise DiginamicError("Unerwartete Antwort für Zählerdaten")
        return data

    async def get_meter_readings(
        self, date_from: date, date_to: date
    ) -> list[dict[str, Any]]:
        """Zählerstände (ein Wert pro Tag, zum Tagesende)."""
        data = await self._get(
            f"{self._meter_path}/meter_readings",
            {"from": date_from.isoformat(), "to": date_to.isoformat()},
        )
        return data if isinstance(data, list) else []

    async def get_consumption(
        self, date_from: date, date_to: date, granularity: str = "d"
    ) -> list[dict[str, Any]]:
        """Verbrauch je Tag (``d``) oder Monat (``mo``)."""
        data = await self._get(
            f"{self._meter_path}/consumption",
            {
                "from": date_from.isoformat(),
                "to": date_to.isoformat(),
                "granularity": granularity,
            },
        )
        return data if isinstance(data, list) else []

    async def get_notifications(self) -> list[dict[str, Any]]:
        """Aktive Alarmmeldungen des Zählers."""
        data = await self._get(f"{self._meter_path}/notifications")
        return data if isinstance(data, list) else []


def parse_timestamp(value: str) -> datetime:
    """ISO-Zeitstempel (mit ``Z``) in ein datetime wandeln."""
    return datetime.fromisoformat(value)


def latest_reading(readings: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Neuesten gültigen Zählerstand aus der Liste wählen."""
    valid = [
        r
        for r in readings
        if r.get("meter_reading") is not None and r.get("timestamp")
    ]
    if not valid:
        return None
    return max(valid, key=lambda r: parse_timestamp(r["timestamp"]))


def latest_consumption(items: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Neuesten Tagesverbrauch aus der Liste wählen."""
    valid = [
        i for i in items if i.get("consumption") is not None and i.get("timestamp")
    ]
    if not valid:
        return None
    return max(valid, key=lambda i: i["timestamp"])
