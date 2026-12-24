"""Run once: saves real sandbox responses to probe_out/ so we code against facts."""
import json, pathlib, time
from datetime import datetime, timedelta, timezone
import httpx

BASE = "https://d2fx6o52qv8n2b.cloudfront.net"
out = pathlib.Path("probe_out"); out.mkdir(exist_ok=True)


def call(name, method, path, **kw):
    for _ in range(6):
        r = c.request(method, path, **kw)
        if r.status_code < 500 and r.status_code != 429:
            break
        time.sleep(float(r.headers.get("Retry-After", 2)))
    (out / f"{name}.json").write_text(f"{r.status_code}\n{r.text}")
    print(name, r.status_code, r.text[:200])
    return r


c = httpx.Client(base_url=BASE, timeout=20)
tenant = call("tenant", "POST", "/v1/sandbox/tenants", json={"name": "probe"}).json()
print("\nLook in probe_out/tenant.json for your key.")
key = next(v for k, v in tenant.items() if "key" in k.lower())
c.headers["Authorization"] = f"Bearer {key}"

new = call("new_ndr", "POST", "/v1/sandbox/ndr", json={
    "reason_code": "customer_unavailable", "language": "en", "customer_name": "Test"})
lst = call("list", "GET", "/v1/ndr", params={"status": "open", "per_page": 2}).json()
awb = next(v for v in lst.values() if isinstance(v, list))[0]["awb"]
call("by_awb", "GET", "/v1/ndr", params={"awb": awb})
call("pin_ok", "GET", "/v1/pincodes/560001")
call("pin_bad", "GET", "/v1/pincodes/999999")

day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
body = {"date": day.isoformat(), "slot": "evening", "note": "probe"}
for n in (1, 2):
    call(f"reattempt_{n}", "POST", f"/v1/shipments/{awb}/reattempt",
         json=body, headers={"Idempotency-Key": "probe-same-key"})
call("shipment_after", "GET", f"/v1/shipments/{awb}")
