import asyncio
import os
import sys
from pathlib import Path
from datetime import date

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
from app.tms import TMS

load_dotenv()

async def main():
    tms = TMS(
        os.getenv("TMS_BASE_URL"),
        os.getenv("TMS_API_KEY")
    )

    try:
        print("Creating synthetic NDR...")

        result = await tms._request(
            "POST",
            "/v1/sandbox/ndr",
            json={
                "reason_code": "customer_unavailable",
                "language": "en",
                "customer_name": "Test"
            }
        )

        print("Creation response:", result)

        awb = result.get("awb")

        if not awb and isinstance(result.get("data"), dict):
            awb = result["data"].get("awb")

        if not awb:
            print("Could not identify AWB in creation response.")
            return

        print("Synthetic AWB:", awb)

        write = await tms.reattempt(
            awb=awb,
            day=date(2026, 12, 28),
            slot="afternoon",
            conversation_id="synthetic-diagnostic-001",
            note="Controlled test"
        )

        print("REATTEMPT RESPONSE:", write)

        shipment = await tms.shipment(awb)
        print("VERIFIED STATUS:", shipment.get("status"))
        print("NEXT ATTEMPT:", shipment.get("next_attempt"))

    except Exception as error:
        print("ERROR:", type(error).__name__, str(error))

    finally:
        await tms.aclose()

asyncio.run(main())