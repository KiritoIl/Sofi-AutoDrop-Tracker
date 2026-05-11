"""
core/scheduler.py
APScheduler-based task scheduler for drops, reports, and maintenance.
"""

import asyncio
from typing import Callable, Coroutine, Any, Optional
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from apscheduler.triggers.cron import CronTrigger
from core.logger import setup_logger

logger = setup_logger("scheduler")


class BotScheduler:
    """
    Centralized task scheduler wrapping APScheduler.
    Manages drop loops, report generation, and cleanup tasks.
    """

    def __init__(self):
        self.scheduler = AsyncIOScheduler(timezone="UTC")
        self._jobs: dict[str, Any] = {}
        logger.info("BotScheduler initialized.")

    def start(self) -> None:
        self.scheduler.start()
        logger.info("Scheduler started.")

    def stop(self) -> None:
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
            logger.info("Scheduler stopped.")

    def add_interval_job(
        self,
        job_id: str,
        func: Callable[..., Coroutine],
        seconds: int = 0,
        minutes: int = 0,
        hours: int = 0,
        *args,
        **kwargs,
    ) -> None:
        trigger = IntervalTrigger(seconds=seconds, minutes=minutes, hours=hours)
        job = self.scheduler.add_job(
            func,
            trigger=trigger,
            id=job_id,
            args=args,
            kwargs=kwargs,
            replace_existing=True,
            misfire_grace_time=60,
        )
        self._jobs[job_id] = job
        logger.info(
            f"Interval job added: [{job_id}] every "
            f"{hours}h {minutes}m {seconds}s"
        )

    def add_cron_job(
        self,
        job_id: str,
        func: Callable[..., Coroutine],
        hour: int = 0,
        minute: int = 0,
        *args,
        **kwargs,
    ) -> None:
        trigger = CronTrigger(hour=hour, minute=minute)
        job = self.scheduler.add_job(
            func,
            trigger=trigger,
            id=job_id,
            args=args,
            kwargs=kwargs,
            replace_existing=True,
            misfire_grace_time=300,
        )
        self._jobs[job_id] = job
        logger.info(f"Cron job added: [{job_id}] daily at {hour:02d}:{minute:02d} UTC")

    def remove_job(self, job_id: str) -> None:
        if job_id in self._jobs:
            self.scheduler.remove_job(job_id)
            del self._jobs[job_id]
            logger.info(f"Job removed: [{job_id}]")

    def pause_job(self, job_id: str) -> None:
        self.scheduler.pause_job(job_id)
        logger.info(f"Job paused: [{job_id}]")

    def resume_job(self, job_id: str) -> None:
        self.scheduler.resume_job(job_id)
        logger.info(f"Job resumed: [{job_id}]")

    def list_jobs(self) -> list[dict]:
        jobs = []
        for job in self.scheduler.get_jobs():
            jobs.append({
                "id": job.id,
                "next_run": str(job.next_run_time),
                "trigger": str(job.trigger),
            })
        return jobs

    @property
    def is_running(self) -> bool:
        return self.scheduler.running
