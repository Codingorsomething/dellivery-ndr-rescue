import asyncio
from datetime import date
from app.tms import valid_dates

import httpx
import pytest

from app.tms import TMS, TMSRejected, TMSUnavailable, valid_dates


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
        return httpx.Response(200, json={"data": [page], "next_page": 2 if page == 1 else None})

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
def test_address_rejects_unserviceable_pincode():
    calls = []

    def handler(req):
        calls.append(req.url.path)

        if req.url.path == "/v1/pincodes/999999":
            return httpx.Response(
                200,
                json={
                    "pincode": "999999",
                    "valid": True,
                    "serviceable": False
                }
            )

        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "k4")
        with pytest.raises(TMSRejected):
            await tms.address(
                "A1", "Test House", "Test Park",
                "Mumbai", "999999", "c1"
            )

    asyncio.run(run())

    assert calls == ["/v1/pincodes/999999"]


def test_address_writes_only_after_pincode_validation():
    calls = []

    def handler(req):
        calls.append(req.url.path)

        if req.url.path == "/v1/pincodes/400013":
            return httpx.Response(
                200,
                json={
                    "pincode": "400013",
                    "valid": True,
                    "serviceable": True
                }
            )

        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "k5")
        return await tms.address(
            "A1", "Test House", "Test Park",
            "Mumbai", "400013", "c1"
        )

    result = asyncio.run(run())

    assert result == {"ok": True}
    assert calls == [
        "/v1/pincodes/400013",
        "/v1/shipments/A1/address"
    ]
def test_429_respects_retry_after():
    calls = []

    def handler(req):
        calls.append(1)

        if len(calls) == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"}
            )

        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "k6")
        return await tms.pincode("400013")

    result = asyncio.run(run())

    assert result == {"ok": True}
    assert len(calls) == 2
def test_repeated_500_errors_recover():
    calls = []

    def handler(req):
        calls.append(1)

        if len(calls) <= 2:
            return httpx.Response(500, text="Temporary server error")

        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "k7")
        return await tms.pincode("400013")

    result = asyncio.run(run())

    assert result == {"ok": True}
    assert len(calls) == 3
def test_500_retry_exhaustion_fails_safely():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(500)

    async def run():
        tms = client(handler, "k8")
        return await tms.pincode("400013")

    try:
        asyncio.run(run())
        assert False, "Expected TMSUnavailable after retries"
    except TMSUnavailable:
        pass

    assert len(calls) == 6
def test_sunday_reattempt_is_rejected_without_tms_write():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "k9")
        return await tms.reattempt(
            awb="A1",
            day=date(2026, 12, 27),
            slot="afternoon",
            conversation_id="conv-1",
            note="Customer requested reattempt",
        )

    try:
        asyncio.run(run())
        assert False, "Sunday reattempt should have been rejected"
    except TMSRejected:
        pass

    assert len(calls) == 0
def test_invalid_slot_is_rejected_without_tms_write():
    calls = []

    def handler(req):
        calls.append(req)
        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "k10")
        return await tms.reattempt(
            awb="A1",
            day=valid_dates(date(2026, 12, 24))[0],
            slot="midnight",
            conversation_id="conv-1",
            note="Customer requested reattempt",
        )

    try:
        asyncio.run(run())
        assert False, "Invalid slot should have been rejected"
    except TMSRejected:
        pass

    assert len(calls) == 0

def test_reattempt_verified_checks_independent_shipment_state():
    calls = []

    def handler(req):
        calls.append(req.url.path)

        if req.method == "POST":
            return httpx.Response(200, json={"ok": True})

        if req.method == "GET" and req.url.path == "/v1/shipments/A1":
            return httpx.Response(
                200,
                json={
                    "awb": "A1",
                    "status": "REATTEMPT_SCHEDULED",
                    "next_attempt": {
                        "date": valid_dates()[0].isoformat(),
                        "slot": "evening",
                    },
                },
            )

        return httpx.Response(404)

    async def run():
        tms = client(handler, "verify-key")
        return await tms.reattempt_verified(
            "A1",
            valid_dates()[0],
            "evening",
            "conversation-verify",
        )

    result = asyncio.run(run())

    assert result["status"] == "REATTEMPT_SCHEDULED"
    assert calls == [
        "/v1/shipments/A1/reattempt",
        "/v1/shipments/A1",
    ]
def test_reattempt_verification_rejects_wrong_date_or_slot():
    def handler(req):
        if req.method == "POST":
            return httpx.Response(200, json={"ok": True})

        return httpx.Response(
            200,
            json={
                "awb": "A1",
                "status": "REATTEMPT_SCHEDULED",
                "next_attempt": {
                    "date": valid_dates()[0].isoformat(),
                    "slot": "morning",
                },
            },
        )

    async def run():
        tms = client(handler, "wrong-details-key")
        requested_day = valid_dates()[0]

        with pytest.raises(TMSUnavailable):
            await tms.reattempt_verified(
                "A1", requested_day, "evening", "conversation-1"
            )

    asyncio.run(run())


def test_reattempt_verification_get_failure_fails_safely():
    def handler(req):
        if req.method == "POST":
            return httpx.Response(200, json={"ok": True})

        return httpx.Response(500, text="Server error")

    async def run():
        tms = client(handler, "verification-failure-key")

        with pytest.raises(TMSUnavailable):
            await tms.reattempt_verified(
                "A1",
                valid_dates()[0],
                "evening",
                "conversation-2",
            )

    asyncio.run(run())


def test_repeated_identical_reattempt_uses_same_idempotency_key():
    keys = []

    def handler(req):
        keys.append(req.headers["Idempotency-Key"])
        return httpx.Response(200, json={"ok": True})

    async def run():
        tms = client(handler, "repeat-write-key")
        day = valid_dates()[0]

        await tms.reattempt("A1", day, "evening", "conversation-3")
        await tms.reattempt("A1", day, "evening", "conversation-3")

    asyncio.run(run())

    assert len(keys) == 2
    assert keys[0] == keys[1]
def test_malformed_retry_after_fails_safely():
    def handler(req):
        return httpx.Response(
            429,
            headers={"Retry-After": "not-a-number"},
        )

    async def run():
        tms = client(handler, "malformed-retry-key")

        with pytest.raises(TMSUnavailable):
            await tms.pincode("400013")

    asyncio.run(run())


def test_malformed_success_json_fails_safely():
    def handler(req):
        return httpx.Response(
            200,
            content=b"this is not valid json",
            headers={"Content-Type": "application/json"},
        )

    async def run():
        tms = client(handler, "malformed-json-key")

        with pytest.raises(TMSUnavailable):
            await tms.pincode("400013")

    asyncio.run(run())
