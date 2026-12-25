import asyncio
import logging

from app.poller import poll_open_ndrs

logger = logging.getLogger(__name__)


async def run_polling_worker(
    tms,
    session_factory,
    interval: int = 60,
    stop_event: asyncio.Event | None = None,
):
    if interval < 1:
        raise ValueError("Polling interval must be at least 1 second")

    stop_event = stop_event or asyncio.Event()

    while not stop_event.is_set():
        try:
            with session_factory() as db:
                stats = await poll_open_ndrs(tms, db)

            logger.info(
                "NDR polling completed: received=%s created=%s duplicates=%s rejected=%s",
                stats["received"],
                stats["created"],
                stats["duplicates"],
                stats["rejected"],
            )

        except asyncio.CancelledError:
            raise

        except Exception as exc:
            # Avoid logging customer data or raw TMS responses.
            logger.error(
                "NDR polling cycle failed: %s",
                type(exc).__name__,
            )

        try:
            await asyncio.wait_for(
                stop_event.wait(),
                timeout=interval,
            )
        except asyncio.TimeoutError:
            pass