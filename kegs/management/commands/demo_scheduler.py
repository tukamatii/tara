import logging
import time
from datetime import datetime, timedelta

from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from kegs.demo import reset_demo_data

logger = logging.getLogger(__name__)


def next_run(now: datetime, hour: int) -> datetime:
    candidate = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    return candidate if candidate > now else candidate + timedelta(days=1)


class Command(BaseCommand):
    help = "Каждую ночь сбрасывает демо-данные в заданный час по местному времени"

    def add_arguments(self, parser):
        parser.add_argument("--hour", type=int, default=5)

    def handle(self, *args, **options):
        while True:
            now = timezone.localtime()
            run_at = next_run(now, options["hour"])
            logger.info("Next demo reset at %s", run_at.isoformat())
            time.sleep((run_at - now).total_seconds())
            self.reset()

    def reset(self) -> None:
        close_old_connections()
        try:
            simulation = reset_demo_data()
        except Exception:
            logger.exception("Demo reset failed")
            return
        logger.info("Demo reset done: %d movements", len(simulation.movements))
