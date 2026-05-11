"""
database/insert.py
All database INSERT/UPDATE operations.
"""

import aiosqlite
from typing import Optional
from database.models import initialize_database
from core.logger import setup_logger

logger = setup_logger("db.insert")


class DatabaseInserter:
    """Handles all write operations to the SQLite database."""

    def __init__(self, db_path: str):
        self.db_path = db_path
        self._current_session_id: Optional[int] = None

    async def initialize(self) -> None:
        await initialize_database(self.db_path)
        self._current_session_id = await self._start_session()
        logger.info(f"Session started: ID={self._current_session_id}")

    async def insert_drop(
        self,
        guild_id: int,
        channel_id: int,
        cards: list[dict],
        recommended: Optional[dict] = None,
    ) -> int:
        while len(cards) < 3:
            cards.append({})

        c1, c2, c3 = cards[0], cards[1], cards[2]

        rec_slot   = recommended.get("slot") if recommended else None
        rec_name   = recommended.get("name") if recommended else None
        rec_score  = recommended.get("score") if recommended else None
        rec_reason = recommended.get("reason") if recommended else None

        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO drops (
                    guild_id, channel_id, session_id,
                    card1_name, card1_series, card1_generation, card1_wishlist, card1_rarity, card1_claimed,
                    card2_name, card2_series, card2_generation, card2_wishlist, card2_rarity, card2_claimed,
                    card3_name, card3_series, card3_generation, card3_wishlist, card3_rarity, card3_claimed,
                    recommended_slot, recommended_name, recommended_score, recommended_reason
                ) VALUES (
                    ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?, ?, ?,
                    ?, ?, ?, ?
                )
                """,
                (
                    guild_id, channel_id, self._current_session_id,
                    c1.get("name"), c1.get("series"), c1.get("generation"), c1.get("wishlist", 0), c1.get("rarity"), c1.get("claimed", False),
                    c2.get("name"), c2.get("series"), c2.get("generation"), c2.get("wishlist", 0), c2.get("rarity"), c2.get("claimed", False),
                    c3.get("name"), c3.get("series"), c3.get("generation"), c3.get("wishlist", 0), c3.get("rarity"), c3.get("claimed", False),
                    rec_slot, rec_name, rec_score, rec_reason,
                ),
            )
            drop_id = cursor.lastrowid
            await db.commit()

        await self._increment_session_drops()
        logger.debug(f"Drop inserted: ID={drop_id} | Rec={rec_name}")
        return drop_id

    async def insert_claim(
        self,
        drop_id: int,
        guild_id: int,
        channel_id: int,
        card: dict,
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO claims (drop_id, guild_id, channel_id, card_name,
                    card_series, generation, wishlist, rarity, score)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    drop_id, guild_id, channel_id,
                    card.get("name"), card.get("series"),
                    card.get("generation"), card.get("wishlist", 0),
                    card.get("rarity"), card.get("score"),
                ),
            )
            claim_id = cursor.lastrowid
            await db.commit()

        logger.info(f"Claim recorded: {card.get('name')} (ID={claim_id})")
        return claim_id

    async def _start_session(self) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                "INSERT INTO sessions (status) VALUES ('active')"
            )
            session_id = cursor.lastrowid
            await db.commit()
        return session_id

    async def end_session(self) -> None:
        if not self._current_session_id:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                UPDATE sessions SET ended_at = datetime('now'), status = 'ended'
                WHERE id = ?
                """,
                (self._current_session_id,),
            )
            await db.commit()
        logger.info(f"Session ended: ID={self._current_session_id}")

    async def _increment_session_drops(self) -> None:
        if not self._current_session_id:
            return
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE sessions SET total_drops = total_drops + 1 WHERE id = ?",
                (self._current_session_id,),
            )
            await db.commit()

    async def cleanup_old_sessions(self, days: int = 30) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                DELETE FROM sessions
                WHERE ended_at < datetime('now', ? || ' days')
                AND status = 'ended'
                """,
                (f"-{days}",),
            )
            deleted = cursor.rowcount
            await db.commit()
        logger.info(f"Cleaned up {deleted} old session(s) (>{days} days).")
        return deleted
