import json
import httpx
from pathlib import Path

BASE = "https://d2fx6o52qv8n2b.cloudfront.net"

# Read existing TMS key without displaying it
env = Path(".env").read_text()
key = next(
    line.split("=", 1)[1].strip().strip('"').strip("'")
    for line in env.splitlines()
    if line.startswith("TMS_API_KEY=")
)

headers = {"Authorization": f"Bearer {key}"}

with httpx.Client(base_url=BASE, headers=headers, timeout=30) as client:
    response = client.get(
        "/v1/ndr",
        params={"status": "open", "page": 2, "per_page": 50}
    )
    response.raise_for_status()
    result = response.json()

records = result.get("data", [])

Path("probe_out").mkdir(exist_ok=True)
Path("probe_out/ndr_page2.json").write_text(
    json.dumps(result, indent=2)
)

print(f"Records fetched: {len(records)}")
print("\nAvailable AWBs:")
for record in records:
    print(record.get("awb"))