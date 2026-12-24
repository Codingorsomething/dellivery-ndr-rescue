import asyncio
from datetime import date

import httpx
import pytest

from app.tms import TMS, TMSRejected, valid_dates


def client(handler, key):
    return TMS("http://tms", key, transport=httpx.MockTransport(handler), backoff=0)


def test_lost_response_does_not_double_book():
    booked, calls = {}, []

    def handler(req):
        calls.append(1)
        booked.setdefault(req.headers["Idempotency-Key"], req.content)
        if len(calls) == 1:
            raise httpx.ReadTimeout("response lost", request=req)
        return httpx.Response(200, json={"ok": True})

    tms = client(handler, "k1")
    asyncio.run(tms.reattempt("A1", valid_dates()[0], "evening", "c1"))
    assert len(calls) == 2 and len(booked) == 1


def test_pagination_and_500_retry():
    seen = []

    def handler(req):
        seen.append(1)
        if len(seen) == 1:
            return httpx.Response(500)
        page = int(req.url.params["page"])
        return httpx.Response(200, json={"items": [page], "next_page": 2 if page == 1 else None})

    async def run():
        return [x async for x in client(handler, "k2").iter_ndr()]

    assert asyncio.run(run()) == [1, 2]


def test_4xx_is_not_retried():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(422, text="pincode not served")

    with pytest.raises(TMSRejected):
        asyncio.run(client(handler, "k3").pincode("999999"))
    assert len(calls) == 1


def test_no_sunday():
    assert date(2026, 12, 27) not in valid_dates(date(2026, 12, 24))
