"""TMS client: rate limit, retries, pagination, idempotent writes."""
import asyncio, hashlib, json, random, time
from collections import deque
from datetime import date, datetime, timedelta, timezone

import httpx

IST = timezone(timedelta(hours=5, minutes=30))


class TMSRejected(Exception):
    """The TMS said no (4xx). Retrying will not help."""


class TMSUnavailable(Exception):
    """Retries ran out. A write may or may not have landed; repeat the same call."""


class RateLimiter:
    def __init__(self, limit=28, window=60.0):
        self.limit = limit
        self.window = window
        self.calls = deque()
        self.lock = asyncio.Lock()

    async def acquire(self):
        while True:
            async with self.lock:
                now = time.monotonic()

                while self.calls and now - self.calls[0] >= self.window:
                    self.calls.popleft()

                if len(self.calls) < self.limit:
                    self.calls.append(now)
                    return

                wait_time = self.window - (now - self.calls[0])

            await asyncio.sleep(wait_time)


_limiters: dict[str, RateLimiter] = {}  # one per API key


def valid_dates(today: date | None = None) -> list[date]:
    """Today to 3 days ahead (IST), never Sunday."""
    today = today or datetime.now(IST).date()
    days = (today + timedelta(d) for d in range(4))
    return [d for d in days if d.weekday() != 6]


class TMS:
    def __init__(self, base_url, api_key, transport=None, max_tries=6, backoff=0.5):
        self.http = httpx.AsyncClient(
            base_url=base_url, headers={"Authorization": f"Bearer {api_key}"},
            timeout=15, transport=transport)
        self.api_key = api_key
        self.limiter = _limiters.setdefault(api_key, RateLimiter())
        self.max_tries, self.backoff = max_tries, backoff
    async def aclose(self):
        await self.http.aclose()
    async def _request(self, method, path, **kw):
        last = None
        for attempt in range(self.max_tries):
            await self.limiter.acquire()
            wait = self.backoff * 2 ** attempt + random.uniform(0, self.backoff)
            try:
                r = await self.http.request(method, path, **kw)
            except httpx.TransportError as e:  # includes timeouts and lost responses
                last = repr(e)
            else:
                if r.status_code == 429:
                   try:
                       wait = max(0.0, float(r.headers.get("Retry-After", wait)))
                   except (TypeError, ValueError):
                       pass
                elif r.status_code < 400:
                    try:
                        return r.json()
                    except ValueError:
                        last = "Invalid JSON response"
                elif r.status_code < 500:
                    raise TMSRejected(f"TMS rejected request with HTTP {r.status_code}")
                else:
                    last = f"HTTP {r.status_code}"
            if attempt < self.max_tries - 1:
                await asyncio.sleep(wait)
        raise TMSUnavailable(f"{method} {path}: {last}")

    async def iter_ndr(self, status="open"):
        page = 1
        while page:
            data = await self._request("GET", "/v1/ndr", params={
                "status": status, "page": page, "per_page": 50
            })

            records = data.get("data")

            if not isinstance(records, list):
                raise TMSUnavailable("Unexpected NDR pagination response")

            for item in records:
                yield item

            page = data.get("next_page")

    async def ndr(self, awb):
        return await self._request("GET", "/v1/ndr", params={"awb": awb})

    async def shipment(self, awb):
        return await self._request("GET", f"/v1/shipments/{awb}")

    async def pincode(self, pin):
        return await self._request("GET", f"/v1/pincodes/{pin}")

    async def _write(self, awb, action, body, conversation_id):
        # Same decision -> same key, even after a crash or restart.
        raw = json.dumps([self.api_key, conversation_id, awb, action, body], sort_keys=True)
        key = hashlib.sha256(raw.encode()).hexdigest()
        return await self._request("POST", f"/v1/shipments/{awb}/{action}",
                                   json=body, headers={"Idempotency-Key": key})

    async def reattempt(self, awb, day: date, slot, conversation_id, note=""):
        if day not in valid_dates() or slot not in ("morning", "afternoon", "evening"):
            raise TMSRejected("invalid date or slot")
        return await self._write(awb, "reattempt",
                                 {"date": day.isoformat(), "slot": slot, "note": note},
                                 conversation_id)
    async def address(self, awb, line1, landmark, city, pincode, conversation_id):
            serviceability = await self.pincode(pincode)

            if not serviceability.get("valid") or not serviceability.get("serviceable"):
                raise TMSRejected("Pincode is invalid or not serviceable")

            return await self._write(awb, "address", {
                "line1": line1,
                "landmark": landmark,
                "city": city,
                "pincode": pincode
            }, conversation_id)
    async def prepaid(self, awb, conversation_id):
        return await self._write(awb, "payment-mode", {"mode": "prepaid"}, conversation_id)

    async def rto(self, awb, reason, conversation_id):
        return await self._write(awb, "rto", {"reason": reason}, conversation_id)

    async def opt_out(self, awb, conversation_id):
        return await self._write(awb, "opt-out", {}, conversation_id)

    async def reattempt_verified(
        self,
        awb: str,
        day: date,
        slot: str,
        conversation_id: str,
        note: str = "",
    ):
        """
        Schedule a reattempt and independently verify the shipment state.
        An uncertain write is never reported as successful.
        """
        try:
            write_result = await self.reattempt(
                awb=awb,
                day=day,
                slot=slot,
                conversation_id=conversation_id,
                note=note,
            )
        except TMSUnavailable:
            # The write may have landed despite a lost response.
            pass

        try:
            shipment = await self.shipment(awb)
        except (TMSUnavailable, TMSRejected) as exc:
            raise TMSUnavailable(
                "Reattempt outcome could not be independently verified"
            ) from exc

        next_attempt = shipment.get("next_attempt")

        if (
            isinstance(next_attempt, dict)
            and next_attempt.get("date") == day.isoformat()
            and next_attempt.get("slot") == slot
        ):
            return shipment

        raise TMSUnavailable(
            "TMS did not confirm the requested reattempt details"
        )
