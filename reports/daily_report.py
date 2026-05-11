"""
reports/daily_report.py
Generates human-readable daily summary reports.
"""

from datetime import datetime
from database.queries import DatabaseQueries
from core.logger import setup_logger

logger = setup_logger("daily_report")


class DailyReporter:
    """Generates and formats the daily drop summary report."""

    def __init__(self, db_path: str):
        self.queries = DatabaseQueries(db_path)

    async def generate(self, days: int = 1) -> str:
        total      = await self.queries.get_total_drops()
        best_wl    = await self.queries.get_best_wishlist_card(days=days)
        lowest_gen = await self.queries.get_lowest_gen_card(days=days)
        avg_wl     = await self.queries.get_avg_wishlist(days=days)
        top_recs   = await self.queries.get_top_recommended_cards(days=days, limit=5)
        missed     = await self.queries.get_missed_high_value_cards(days=days, min_wishlist=8000)

        lines = [
            "",
            "╔══════════════════════════════════════════╗",
            "║          📊  DAILY SUMMARY REPORT        ║",
            f"║  {datetime.now().strftime('%Y-%m-%d  %H:%M UTC'):<40}║",
            "╚══════════════════════════════════════════╝",
            "",
            f"  📦 Total Drops:    {total:,}",
        ]

        if best_wl:
            wl = best_wl.get("wishlist", 0)
            lines.append(f"  💎 Best WL Card:   {best_wl['name']} ({wl:,} WL)")

        if lowest_gen:
            lines.append(f"  ⚡ Lowest Gen:     {lowest_gen['name']} (G{lowest_gen['gen']})")

        lines.append(f"  📈 Average WL:     {avg_wl:,.0f}")
        lines.append("")

        if top_recs:
            lines.append("  🏆 Top Recommended Picks:")
            for i, rec in enumerate(top_recs, 1):
                lines.append(
                    f"     {i}. {rec['name']} "
                    f"(×{rec['times']} | avg score {rec.get('avg_score', 0):.1f})"
                )
            lines.append("")

        if missed:
            lines.append("  ⚠️  Missed High-Value Cards:")
            for card in missed[:5]:
                lines.append(
                    f"     • {card['name']} — WL {card.get('wishlist', 0):,} | G{card.get('gen', '?')}"
                )
            lines.append("")

        lines.append("═" * 46)
        report = "\n".join(lines)
        logger.info("Daily report generated.")
        return report

    async def export_csv(self, output_path: str, days: int = 1) -> None:
        try:
            import pandas as pd
            import aiosqlite

            async with aiosqlite.connect(self.queries.db_path) as db:
                db.row_factory = aiosqlite.Row
                cursor = await db.execute(
                    """
                    SELECT * FROM drops
                    WHERE timestamp >= datetime('now', ? || ' days')
                    ORDER BY timestamp DESC
                    """,
                    (f"-{days}",),
                )
                rows = await cursor.fetchall()

            if not rows:
                logger.warning("No data to export.")
                return

            df = pd.DataFrame([dict(r) for r in rows])
            df.to_csv(output_path, index=False)
            logger.info(f"Exported {len(df)} rows to {output_path}")

        except ImportError:
            logger.error("pandas not installed. Run: pip install pandas")
        except Exception as e:
            logger.error(f"CSV export failed: {e}", exc_info=True)
