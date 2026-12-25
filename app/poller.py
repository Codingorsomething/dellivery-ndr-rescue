from sqlalchemy.orm import Session

from app.ingestion import InvalidNDREvent, ingest_ndr_record


async def poll_open_ndrs(tms, db: Session) -> dict:
    stats = {
        "received": 0,
        "created": 0,
        "duplicates": 0,
        "rejected": 0,
    }

    async for record in tms.iter_ndr(status="open"):
        stats["received"] += 1

        try:
            _, _, created = ingest_ndr_record(db, record)

            if created:
                stats["created"] += 1
            else:
                stats["duplicates"] += 1

        except InvalidNDREvent:
            stats["rejected"] += 1

    return stats