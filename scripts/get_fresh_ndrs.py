import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
from app.tms import TMS

load_dotenv()

async def main():
    tms = TMS(os.getenv("TMS_BASE_URL"), os.getenv("TMS_API_KEY"))
    skipped = 0
    found = 0

    try:
        async for record in tms.iter_ndr(status="open"):
            awb = record["awb"]

            try:
                shipment = await tms.shipment(awb)

                if shipment.get("status") != "NDR":
                    continue

                pincode = shipment.get("address", {}).get("pincode")
                if not pincode:
                    continue

                if skipped < 10:
                    skipped += 1
                    continue

                print(f"AWB: {awb} | PINCODE: {pincode}")
                found += 1

                if found >= 10:
                    break

            except Exception as error:
                print(f"Skipped: {type(error).__name__}")

    finally:
        await tms.aclose()

    print(f"\nFound {found} next-batch shipments.")

asyncio.run(main())