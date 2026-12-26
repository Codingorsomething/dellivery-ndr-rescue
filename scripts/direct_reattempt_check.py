import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import os
import asyncio
from datetime import date
from dotenv import load_dotenv
from app.tms import TMS

load_dotenv()

async def main():
    tms = TMS(
        os.getenv("TMS_BASE_URL"),
        os.getenv("TMS_API_KEY")
    )

    awb = "DLV44E5100015"

    try:
        print("Checking shipment before write...")
        before = await tms.shipment(awb)
        print("Before:", before.get("status"), before.get("next_attempt"))

        print("\nSending direct reattempt request...")

        result = await tms.reattempt(
            awb=awb,
            day=date(2026, 12, 28),
            slot="afternoon",
            conversation_id="direct-diagnostic-001",
            note="Controlled TMS diagnostic"
        )

        print("WRITE RESPONSE:", result)

        after = await tms.shipment(awb)
        print("\nAfter:", after.get("status"), after.get("next_attempt"))

    except Exception as error:
        print("ERROR:", type(error).__name__, str(error))

    finally:
        await tms.aclose()

asyncio.run(main())