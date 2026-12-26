import httpx
import json
import time
from datetime import datetime, timedelta, timezone

BASE = "https://d2fx6o52qv8n2b.cloudfront.net"

def call(client, method, path, **kwargs):
    for attempt in range(6):
        response = client.request(method, path, **kwargs)

        if response.status_code < 500 and response.status_code != 429:
            break

        time.sleep(2)

    print(f"{method} {path}: HTTP {response.status_code}")
    print(response.text[:500])
    return response

with httpx.Client(base_url=BASE, timeout=20) as client:

    print("\n1. Creating fresh tenant...")
    response = call(
        client,
        "POST",
        "/v1/sandbox/tenants",
        json={"name": "dellivery-diagnostic"}
    )

    if not response.is_success:
        raise SystemExit("Tenant creation failed.")

    tenant = response.json()
    key = next(
        value for name, value in tenant.items()
        if "key" in name.lower()
    )

    client.headers["Authorization"] = f"Bearer {key}"

    print("\n2. Creating synthetic NDR...")
    response = call(
        client,
        "POST",
        "/v1/sandbox/ndr",
        json={
            "reason_code": "customer_unavailable",
            "language": "en",
            "customer_name": "Test"
        }
    )

    print("\n3. Fetching NDR list...")
    response = call(
        client,
        "GET",
        "/v1/ndr",
        params={"status": "open", "per_page": 2}
    )

    if not response.is_success:
        raise SystemExit("NDR list failed.")

    data = response.json()
    records = data.get("data", [])

    if not records:
        raise SystemExit("No NDR record found.")

    awb = records[0]["awb"]
    print("\nTest AWB:", awb)

    day = (
        datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
        + timedelta(days=1)
    )

    while day.weekday() == 6:
        day += timedelta(days=1)

    print("\n4. Testing reattempt...")
    call(
        client,
        "POST",
        f"/v1/shipments/{awb}/reattempt",
        json={
            "date": day.isoformat(),
            "slot": "afternoon",
            "note": "Fresh tenant diagnostic"
        },
        headers={"Idempotency-Key": "fresh-tenant-diagnostic-001"}
    )

    print("\n5. Checking shipment...")
    call(client, "GET", f"/v1/shipments/{awb}")