import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
from app.tms import TMS


async def main():
    load_dotenv()

    tms = TMS(
        os.environ["TMS_BASE_URL"],
        os.environ["TMS_API_KEY"],
    )

    async for record in tms.iter_ndr():
        print("NDR fields:", sorted(record.keys()))
        print(
            "Field types:",
            {key: type(value).__name__ for key, value in record.items()}
        )
        break


if __name__ == "__main__":
    asyncio.run(main())