"""
reports/analytics.py
Real-time analytics engine.
"""

from database.queries import DatabaseQueries
from core.logger import setup_logger

logger = setup_logger("analytics")


class AnalyticsEngine:
    """Aggregates and surfaces card tracking statistics."""

    def __init__(self, db_path: str):
        self.queries = DatabaseQueries(db_path)

    async def get_hourly_stats(self) -> dict:
        drops = await self.queries.get_drops_last_n_hours(hours=1)
        avg_wl = await self.queries.get_avg_wishlist_from_drops(drops) if drops else 0

        total = len(drops)
        best_wl = max(
            (max(d.get("card1_wishlist", 0), d.get("card2_wishlist", 0), d.get("card3_wishlist", 0)) for d in drops),
            default=0,
        )

        return {
            "total_drops":   total,
            "avg_wishlist":  avg_wl,
            "best_wishlist": best_wl,
        }

    async def get_daily_stats(self) -> dict:
        total      = await self.queries.get_total_drops()
        best_wl    = await self.queries.get_best_wishlist_card(days=1)
        lowest_gen = await self.queries.get_lowest_gen_card(days=1)
        avg_wl     = await self.queries.get_avg_wishlist(days=1)
        top_recs   = await self.queries.get_top_recommended_cards(days=1, limit=5)
        missed     = await self.queries.get_missed_high_value_cards(days=1, min_wishlist=8000)

        return {
            "total_drops":   total,
            "best_wl_card":  best_wl,
            "lowest_gen":    lowest_gen,
            "avg_wishlist":  avg_wl,
            "top_recommended": top_recs,
            "missed_high_value": missed,
        }

    async def get_all_time_stats(self) -> dict:
        total      = await self.queries.get_total_drops()
        best_wl    = await self.queries.get_best_wishlist_card(days=36500)
        lowest_gen = await self.queries.get_lowest_gen_card(days=36500)
        sessions   = await self.queries.get_session_stats()

        return {
            "total_drops": total,
            "best_wl_card": best_wl,
            "lowest_gen": lowest_gen,
            "sessions": sessions,
        }
