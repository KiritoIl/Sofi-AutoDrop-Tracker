"""
core/cooldowns.py
Cooldown management system for drop commands.
"""

import asyncio
import random
import time
from typing import Dict, Optional
from core.logger import setup_logger

logger = setup_logger("cooldowns")


class CooldownManager:
    """
    Manages drop cooldowns across multiple channels/guilds.
    Supports randomized intervals to avoid detection patterns.
    """

    def __init__(
        self,
        interval_min: int = 435,
        interval_max: int = 520,
        buffer_seconds: int = 10,
    ):
        self.interval_min = interval_min
        self.interval_max = interval_max
        self.buffer_seconds = buffer_seconds

        self._last_drop: Dict[int, float] = {}
        self._next_drop: Dict[int, float] = {}
        self._locks: Dict[int, asyncio.Lock] = {}

        logger.info(
            f"CooldownManager initialized | "
            f"Interval: {interval_min}s–{interval_max}s | "
            f"Buffer: {buffer_seconds}s"
        )

    def _get_lock(self, channel_id: int) -> asyncio.Lock:
        if channel_id not in self._locks:
            self._locks[channel_id] = asyncio.Lock()
        return self._locks[channel_id]

    def _generate_interval(self) -> int:
        return random.randint(self.interval_min, self.interval_max) + self.buffer_seconds

    def record_drop(self, channel_id: int) -> float:
        now = time.time()
        interval = self._generate_interval()
        next_time = now + interval

        self._last_drop[channel_id] = now
        self._next_drop[channel_id] = next_time

        logger.info(
            f"[CH:{channel_id}] Drop recorded | "
            f"Next drop in {interval}s "
            f"(~{interval // 60}m {interval % 60}s)"
        )
        return next_time

    def time_until_next(self, channel_id: int) -> float:
        if channel_id not in self._next_drop:
            return 0.0
        remaining = self._next_drop[channel_id] - time.time()
        return max(0.0, remaining)

    def is_ready(self, channel_id: int) -> bool:
        return self.time_until_next(channel_id) == 0.0

    async def wait_until_ready(self, channel_id: int) -> None:
        async with self._get_lock(channel_id):
            wait_time = self.time_until_next(channel_id)
            if wait_time > 0:
                logger.info(
                    f"[CH:{channel_id}] Waiting {wait_time:.1f}s for cooldown..."
                )
                await asyncio.sleep(wait_time)

    def get_last_drop(self, channel_id: int) -> Optional[float]:
        return self._last_drop.get(channel_id)

    def get_all_status(self) -> Dict[int, Dict]:
        status = {}
        for ch_id in self._last_drop:
            remaining = self.time_until_next(ch_id)
            status[ch_id] = {
                "last_drop": self._last_drop.get(ch_id),
                "next_drop": self._next_drop.get(ch_id),
                "ready": remaining == 0.0,
                "wait_seconds": remaining,
            }
        return status

    def reset_channel(self, channel_id: int) -> None:
        self._last_drop.pop(channel_id, None)
        self._next_drop.pop(channel_id, None)
        logger.warning(f"[CH:{channel_id}] Cooldown manually reset.")
