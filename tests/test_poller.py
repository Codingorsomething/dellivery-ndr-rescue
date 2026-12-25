import asyncio

from app.ingestion import InvalidNDREvent
from app.poller import poll_open_ndrs


class FakeTMS:
    def __init__(self, records):
        self.records = records

    async def iter_ndr(self, status="open"):
        assert status == "open"
        for record in self.records:
            yield record


def test_poll_open_ndrs_counts_created_duplicates_and_rejected(monkeypatch):
    records = [
        {"ndr_id": "NEW-1"},
        {"ndr_id": "DUPLICATE-1"},
        {"ndr_id": "INVALID-1"},
        {"ndr_id": "NEW-2"},
    ]

    def fake_ingest(db, record):
        if record["ndr_id"] == "INVALID-1":
            raise InvalidNDREvent("Invalid test event")
        return None, None, record["ndr_id"] in {"NEW-1", "NEW-2"}

    monkeypatch.setattr("app.poller.ingest_ndr_record", fake_ingest)

    stats = asyncio.run(poll_open_ndrs(FakeTMS(records), db=None))

    assert stats == {
        "received": 4,
        "created": 2,
        "duplicates": 1,
        "rejected": 1,
    }
