import logging
from datetime import datetime, timezone

from aiogram import Bot
from apscheduler.jobstores.base import JobLookupError
from apscheduler.schedulers.asyncio import AsyncIOScheduler

import texts
from config import Settings
from database.groups import GroupRepository
from database.repository import Poll, PollRepository, PollStatus, ScheduleType
from services.access import AccessService
from services.formatting import format_datetime
from services.publisher import notify_admins, publish_poll
from services.scheduling import RestoreAction, build_trigger, classify_restore

logger = logging.getLogger(__name__)

MISSED_ERROR = "missed while bot was offline"


def job_id(poll_id: int) -> str:
    return f"poll:{poll_id}"


class PollScheduler:

    def __init__(
        self,
        bot: Bot,
        repo: PollRepository,
        groups: GroupRepository,
        access: AccessService,
        settings: Settings,
    ) -> None:
        self._bot = bot
        self._repo = repo
        self._groups = groups
        self._access = access
        self._settings = settings
        self._scheduler = AsyncIOScheduler(timezone=settings.tz)

    def start(self) -> None:
        self._scheduler.start()

    def shutdown(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)

    async def _run(self, poll_id: int) -> None:
        await publish_poll(self._bot, self._repo, self._groups, self._access, poll_id)

    def add_poll_job(self, poll: Poll) -> None:
        trigger = build_trigger(poll.schedule_type, poll.day_of_week, poll.time_of_day, poll.run_at, self._settings.tz)
        self._scheduler.add_job(
            self._run,
            trigger=trigger,
            args=[poll.id],
            id=job_id(poll.id),
            replace_existing=True,
            misfire_grace_time=self._settings.misfire_grace_seconds,
            coalesce=True,
            max_instances=1,
        )
        logger.info("Scheduled poll %s, next run %s", poll.id, self.next_run_time(poll.id))

    def run_now(self, poll_id: int) -> None:
        self._scheduler.add_job(
            self._run,
            args=[poll_id],
            id=job_id(poll_id),
            replace_existing=True,
            misfire_grace_time=self._settings.misfire_grace_seconds,
            max_instances=1,
        )

    def remove_poll_job(self, poll_id: int) -> None:
        try:
            self._scheduler.remove_job(job_id(poll_id))
        except JobLookupError:
            pass

    def next_run_time(self, poll_id: int) -> datetime | None:
        job = self._scheduler.get_job(job_id(poll_id))
        return job.next_run_time if job is not None else None

    async def restore_jobs(self, now: datetime | None = None) -> None:
        now = now or datetime.now(timezone.utc)
        polls = await self._repo.list_active()
        for poll in polls:
            try:
                await self._restore_one(poll, now)
            except Exception:
                logger.exception("Failed to restore poll %s", poll.id)
        logger.info("Restored %d active poll(s)", len(polls))

    async def _restore_one(self, poll: Poll, now: datetime) -> None:
        if poll.is_paused:
            return
        if poll.schedule_type is ScheduleType.WEEKLY:
            self.add_poll_job(poll)
            return
        if poll.run_at is None:
            raise ValueError(f"one-time poll {poll.id} has no run_at")

        action = classify_restore(poll.run_at, now, self._settings.misfire_grace_seconds)
        if action is RestoreAction.SCHEDULE:
            self.add_poll_job(poll)
        elif action is RestoreAction.SEND_NOW:
            logger.info("Poll %s is within the grace period, sending now", poll.id)
            self.run_now(poll.id)
        else:
            logger.warning("Poll %s was missed while offline (run_at %s)", poll.id, poll.run_at)
            await self._repo.record_error(poll.id, MISSED_ERROR, new_status=PollStatus.FAILED)
            await notify_admins(
                self._bot,
                await self._access.admin_ids(),
                texts.ADMIN_MISSED.format(poll_id=poll.id, date=format_datetime(poll.run_at, self._settings.tz)),
            )
