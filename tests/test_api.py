"""Tests des API-Clients gegen einen lokalen Mock-Server (echte Antworten)."""

from datetime import date
from pathlib import Path
import sys
import types

import pytest
from aiohttp import web
from aiohttp.test_utils import TestServer
import aiohttp

# api.py ohne Home Assistant laden (das Paket-__init__ würde HA importieren)
PKG_DIR = Path(__file__).parent.parent / "custom_components" / "diginamic_wasser"
pkg = types.ModuleType("dw")
pkg.__path__ = [str(PKG_DIR)]
sys.modules["dw"] = pkg
from dw import api  # noqa: E402

# Diese Tests sprechen mit einem lokalen Mock-Server (echter Socket auf 127.0.0.1)
pytestmark = pytest.mark.enable_socket

METER = "ABCD1234567890"
TENANT = "rietheim-weilheim"

READINGS = [
    {"meter": "x", "meter_reading": 76.634, "unit": "m³",
     "timestamp": "2026-12-12T22:59:59.999999Z", "meter_reading_type": "A", "lifecycle_event": None},
    {"meter": "x", "meter_reading": 77.178, "unit": "m³",
     "timestamp": "2026-12-14T22:59:59.999999Z", "meter_reading_type": "A", "lifecycle_event": None},
    {"meter": "x", "meter_reading": 77.112, "unit": "m³",
     "timestamp": "2026-12-13T22:59:59.999999Z", "meter_reading_type": "A", "lifecycle_event": None},
]
CONSUMPTION = [
    {"meter": "x", "consumption": 0.07575000000132093, "timestamp": "2026-12-10", "unit": "m³"},
    {"meter": "x", "consumption": 0.4608333333285515, "timestamp": "2026-12-13", "unit": "m³"},
    {"meter": "x", "consumption": 0.18149999999903343, "timestamp": "2026-12-11", "unit": "m³"},
]


def make_app(calls):
    base = f"/{TENANT}/citizen/api/v1/meters"

    def guard(handler):
        async def wrapper(request):
            calls.append((request.path, dict(request.query), request.headers.get("Authorization")))
            if request.headers.get("Authorization") != f"Bearer {METER}":
                return web.json_response({"detail": "Falsche Anmeldedaten."}, status=403)
            return await handler(request)
        return wrapper

    async def meter(_):
        return web.json_response({"meter_number": METER, "meter_size": "Q3=4",
                                  "branch": 8, "meter_type": "ZENNER IUWS"})

    async def readings(request):
        if not {"from", "to"} <= set(request.query):
            return web.json_response({"detail": "Params"}, status=400)
        return web.json_response(READINGS)

    async def consumption(_):
        return web.json_response(CONSUMPTION)

    async def notifications(_):
        return web.json_response([])

    app = web.Application()
    app.router.add_get(f"{base}/{{m}}", guard(meter))
    app.router.add_get(f"{base}/{{m}}/meter_readings", guard(readings))
    app.router.add_get(f"{base}/{{m}}/consumption", guard(consumption))
    app.router.add_get(f"{base}/{{m}}/notifications", guard(notifications))
    return app


async def run(coro_fn):
    async def main():
        calls = []
        server = TestServer(make_app(calls))
        await server.start_server()
        api.API_BASE = str(server.make_url("")).rstrip("/")
        try:
            async with aiohttp.ClientSession() as session:
                return await coro_fn(session, calls)
        finally:
            await server.close()
    return await main()


async def test_meter_and_readings():
    async def go(session, calls):
        c = api.DiginamicClient(session, TENANT, METER)
        meter = await c.get_meter()
        readings = await c.get_meter_readings(date(2026, 12, 8), date(2026, 12, 15))
        return meter, readings, calls

    meter, readings, calls = await run(go)
    assert meter["meter_type"] == "ZENNER IUWS"
    assert len(readings) == 3
    assert all(auth == f"Bearer {METER}" for _, _, auth in calls)
    path, query, _ = calls[1]
    assert path.endswith("/meter_readings")
    assert query == {"from": "2026-12-08", "to": "2026-12-15"}


def test_latest_reading_picks_newest_even_if_unsorted():
    r = api.latest_reading(READINGS)
    assert r["meter_reading"] == 77.178
    assert api.parse_timestamp(r["timestamp"]).isoformat().startswith("2026-12-14T22:59:59")


def test_latest_consumption_picks_newest():
    c = api.latest_consumption(CONSUMPTION)
    assert c["timestamp"] == "2026-12-13"
    assert abs(c["consumption"] - 0.46083) < 1e-4


def test_empty_lists():
    assert api.latest_reading([]) is None
    assert api.latest_consumption([]) is None
    assert api.latest_reading([{"meter_reading": None, "timestamp": "2026-12-14T22:59:59Z"}]) is None


async def test_consumption_and_notifications():
    async def go(session, calls):
        c = api.DiginamicClient(session, TENANT, METER)
        cons = await c.get_consumption(date(2026, 12, 8), date(2026, 12, 15))
        notes = await c.get_notifications()
        return cons, notes, calls

    cons, notes, calls = await run(go)
    assert len(cons) == 3 and notes == []
    assert calls[0][1]["granularity"] == "d"


async def test_wrong_meter_raises_auth_error():
    async def go(session, calls):
        c = api.DiginamicClient(session, TENANT, "XXXXXXXXXXXXXX")
        try:
            await c.get_meter()
        except api.DiginamicAuthError:
            return "auth"
        return "no error"

    assert await run(go) == "auth"


async def test_unknown_path_raises_not_found():
    async def go(session, calls):
        c = api.DiginamicClient(session, "gibts-nicht", METER)
        try:
            await c.get_meter()
        except api.DiginamicNotFoundError:
            return "notfound"
        return "no error"

    assert await run(go) == "notfound"


async def test_connection_error():
    async def main():
        api.API_BASE = "http://127.0.0.1:1"
        async with aiohttp.ClientSession() as session:
            c = api.DiginamicClient(session, TENANT, METER)
            try:
                await c.get_meter()
            except api.DiginamicConnectionError:
                return "conn"
            return "no error"

    assert await main() == "conn"
