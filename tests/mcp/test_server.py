import asyncio

import pytest
from fastmcp import Client

from tariff_adviser.mcp.server import create_server

EXPECTED = {
    "lookup_postcode_usage", "get_ofgem_typical_usage", "get_actual_meter_usage",
    "list_meter_accounts", "estimate_customer_usage",
}


def call(name, args=None):
    async def go():
        async with Client(create_server()) as c:
            return await c.call_tool(name, args or {})
    return asyncio.run(go()).data


def test_tools_registered():
    async def go():
        async with Client(create_server()) as c:
            return {t.name for t in await c.list_tools()}
    assert asyncio.run(go()) == EXPECTED


def test_list_meter_accounts():
    assert len(call("list_meter_accounts")) == 20


def test_estimate_priority_actual_meter():
    r = call("estimate_customer_usage", {"customer_id": "P01", "postcode": "AB10 1AU"})
    assert r.source_kind == "actual_meter"


def test_estimate_postcode_then_ofgem():
    assert call("estimate_customer_usage", {"postcode": "AB10 1AU"}).source_kind == "desnz_postcode"
    assert call("estimate_customer_usage", {"postcode": "AB10 1AU", "meter_type": "economy7"}
                ).source_kind == "desnz_postcode"
    assert call("estimate_customer_usage", {"postcode": "AB10 1AU", "meter_type": "smart"}
                ).source_kind == "desnz_postcode"
    assert call("estimate_customer_usage", {}).source_kind == "ofgem_tdcv"


def test_direct_tools():
    assert call("get_ofgem_typical_usage", {"has_gas": False})
    assert call("lookup_postcode_usage", {"postcode": "AB10"})
    assert call("get_actual_meter_usage", {"customer_id": "P01"})


def test_resource():
    async def go():
        async with Client(create_server()) as c:
            return await c.read_resource("usage://ofgem/tdcv")
    assert asyncio.run(go())


def test_unknown_customer_errors():
    with pytest.raises((KeyError, ValueError, Exception), match="."):
        call("get_actual_meter_usage", {"customer_id": "NOPE"})
