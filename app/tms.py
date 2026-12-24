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
        self.limit, self.window, self.calls = limit, window, deque()
        self.lock = asyncio.Lock()

    async def acquire(self):
        async with self.lock:
            while True:
                now = time.monotonic()
                while self.calls and now - self.calls[0] >= self.window:
                    self.calls.popleft()
                if len(self.calls) < self.limit:
                    self.calls.append(now)
                    return
                await asyncio.sleep(self.window - (now - self.calls[0]))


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
                    wait = float(r.headers.get("Retry-After", wait))
                elif r.status_code < 400:
                    return r.json()
                elif r.status_code < 500:
                    raise TMSRejected(f"{r.status_code}: {r.text}")
                last = f"HTTP {r.status_code}"
            if attempt < self.max_tries - 1:
                await asyncio.sleep(wait)
        raise TMSUnavailable(f"{method} {path}: {last}")

    async def iter_ndr(self, status="open"):
        page = 1
        while page:
            data = await self._request("GET", "/v1/ndr", params={
                "status": status, "page": page, "per_page": 50})
            # The list's field name is undocumented; confirm with scripts/probe.py
            for item in next(v for v in data.values() if isinstance(v, list)):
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
        return await self._write(awb, "address", {
            "line1": line1, "landmark": landmark, "city": city, "pincode": pincode},
            conversation_id)

    async def prepaid(self, awb, conversation_id):
        return await self._write(awb, "payment-mode", {"mode": "prepaid"}, conversation_id)

    async def rto(self, awb, reason, conversation_id):
        return await self._write(awb, "rto", {"reason": reason}, conversation_id)

    async def opt_out(self, awb, conversation_id):
        return await self._write(awb, "opt-out", {}, conversation_id)
