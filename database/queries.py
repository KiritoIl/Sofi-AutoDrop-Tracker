"""
database/queries.py  — complete with all required methods
"""
import aiosqlite
from typing import Optional
from core.logger import setup_logger

logger = setup_logger("db.queries")


class DatabaseQueries:
    def __init__(self, db_path: str):
        self.db_path = db_path

    async def get_avg_wishlist_from_drops(self, drops: list[dict]) -> float:
        values = []
        for d in drops:
            for slot in ("card1_wishlist", "card2_wishlist", "card3_wishlist"):
                v = d.get(slot, 0)
                if v:
                    values.append(v)
        return sum(values) / len(values) if values else 0.0

    async def get_drops_last_n_hours(self, hours: int = 1) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM drops WHERE timestamp >= datetime('now', ? || ' hours') ORDER BY timestamp DESC",
                (f"-{hours}",),
            )
            return [dict(r) for r in await cursor.fetchall()]

    async def get_drops_last_n_days(self, days: int = 1) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM drops WHERE timestamp >= datetime('now', ? || ' days') ORDER BY timestamp DESC",
                (f"-{days}",),
            )
            return [dict(r) for r in await cursor.fetchall()]

    async def get_total_drops(self) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM drops")
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def get_best_wishlist_card(self, days: int = 1) -> Optional[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT name, wishlist, gen FROM (
                    SELECT card1_name AS name, card1_wishlist AS wishlist, card1_generation AS gen FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days')
                    UNION ALL
                    SELECT card2_name, card2_wishlist, card2_generation FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days')
                    UNION ALL
                    SELECT card3_name, card3_wishlist, card3_generation FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days')
                ) ORDER BY wishlist DESC LIMIT 1""",
                (f"-{days}", f"-{days}", f"-{days}"),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_lowest_gen_card(self, days: int = 1) -> Optional[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT name, gen, wishlist FROM (
                    SELECT card1_name AS name, card1_generation AS gen, card1_wishlist AS wishlist FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days') AND card1_generation IS NOT NULL
                    UNION ALL
                    SELECT card2_name, card2_generation, card2_wishlist FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days') AND card2_generation IS NOT NULL
                    UNION ALL
                    SELECT card3_name, card3_generation, card3_wishlist FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days') AND card3_generation IS NOT NULL
                ) ORDER BY gen ASC LIMIT 1""",
                (f"-{days}", f"-{days}", f"-{days}"),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_avg_wishlist(self, days: int = 1) -> float:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """SELECT AVG(wl) FROM (
                    SELECT card1_wishlist AS wl FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days') AND card1_wishlist > 0
                    UNION ALL
                    SELECT card2_wishlist FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days') AND card2_wishlist > 0
                    UNION ALL
                    SELECT card3_wishlist FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days') AND card3_wishlist > 0
                )""",
                (f"-{days}", f"-{days}", f"-{days}"),
            )
            row = await cursor.fetchone()
            return float(row[0]) if row and row[0] else 0.0

    async def get_top_recommended_cards(self, days: int = 1, limit: int = 5) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT recommended_name AS name, COUNT(*) AS times, AVG(recommended_score) AS avg_score
                FROM drops
                WHERE timestamp >= datetime('now', ? || ' days') AND recommended_name IS NOT NULL
                GROUP BY recommended_name ORDER BY times DESC LIMIT ?""",
                (f"-{days}", limit),
            )
            return [dict(r) for r in await cursor.fetchall()]

    async def get_missed_high_value_cards(self, days: int = 1, min_wishlist: int = 8000) -> list[dict]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT name, wishlist, gen FROM (
                    SELECT card1_name AS name, card1_wishlist AS wishlist,
                           card1_generation AS gen, recommended_name
                    FROM drops WHERE timestamp >= datetime('now', ? || ' days')
                    UNION ALL
                    SELECT card2_name, card2_wishlist, card2_generation, recommended_name
                    FROM drops WHERE timestamp >= datetime('now', ? || ' days')
                    UNION ALL
                    SELECT card3_name, card3_wishlist, card3_generation, recommended_name
                    FROM drops WHERE timestamp >= datetime('now', ? || ' days')
                )
                WHERE wishlist >= ? AND (name != recommended_name OR recommended_name IS NULL)
                ORDER BY wishlist DESC LIMIT 10""",
                (f"-{days}", f"-{days}", f"-{days}", min_wishlist),
            )
            return [dict(r) for r in await cursor.fetchall()]

    async def get_session_stats(self) -> dict:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                """SELECT COUNT(*) AS total_sessions,
                       SUM(total_drops) AS total_drops,
                       AVG(total_drops) AS avg_drops_per_session
                FROM sessions"""
            )
            row = await cursor.fetchone()
            return dict(row) if row else {}
