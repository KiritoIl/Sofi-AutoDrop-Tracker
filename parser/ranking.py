"""
parser/ranking.py
Card scoring and ranking engine.
"""

from typing import Optional
from core.logger import setup_logger

logger = setup_logger("ranking")

RARITY_BONUSES: dict[str, float] = {
    "legendary":  50.0,
    "ultra rare": 40.0,
    "ur":         40.0,
    "epic":       25.0,
    "rare":       15.0,
    "sr":         15.0,
    "uncommon":    5.0,
    "r":          10.0,
    "common":      0.0,
    "c":           0.0,
}


class RankingEngine:
    """
    Scores and ranks cards based on a configurable formula.
    """

    def __init__(self, scoring_config: dict, priority_generation: int = 20):
        self.priority_generation   = priority_generation
        self.wishlist_multiplier   = scoring_config.get("wishlist_multiplier", 2.5)
        self.low_gen_threshold     = scoring_config.get("low_gen_threshold", 20)
        self.low_gen_bonus         = scoring_config.get("low_gen_bonus", 50.0)
        self.ultra_low_gen_threshold = scoring_config.get("ultra_low_gen_threshold", 10)
        self.ultra_low_gen_bonus   = scoring_config.get("ultra_low_gen_bonus", 100.0)

        logger.info(
            f"RankingEngine ready | "
            f"WL×{self.wishlist_multiplier} | "
            f"PriorityGen≤{self.priority_generation}"
        )

    def score_card(self, card: dict) -> tuple[float, str]:
        generation = card.get("generation") or 9999
        wishlist   = card.get("wishlist", 0)
        rarity_str = card.get("rarity", "").lower()

        score = wishlist * self.wishlist_multiplier

        rarity_bonus = RARITY_BONUSES.get(rarity_str, 0.0)
        score += rarity_bonus

        gen_bonus = 0.0
        if generation <= self.ultra_low_gen_threshold:
            gen_bonus = self.ultra_low_gen_bonus
            reason = f"Ultra-low generation (G{generation}) + WL {wishlist:,}"
        elif generation <= self.low_gen_threshold:
            gen_bonus = self.low_gen_bonus
            reason = f"Low generation (G{generation}) + WL {wishlist:,}"
        elif wishlist >= 10000:
            reason = f"High wishlist ({wishlist:,}) | G{generation}"
        else:
            reason = f"WL {wishlist:,} | G{generation}"

        score += gen_bonus

        if rarity_bonus > 0:
            reason += f" | {rarity_str.title()} rarity"

        return score, reason

    def rank(self, cards: list[dict]) -> list[dict]:
        if not cards:
            return []

        scored = []
        for card in cards:
            score, reason = self.score_card(card)
            enriched = {**card, "score": round(score, 2), "reason": reason}
            scored.append(enriched)

        ranked = sorted(scored, key=lambda c: c["score"], reverse=True)

        logger.debug(
            "Rankings: " + " | ".join(
                f"{c['name']} → {c['score']:.1f}" for c in ranked
            )
        )

        return ranked

    def get_best(self, cards: list[dict]) -> Optional[dict]:
        ranked = self.rank(cards)
        return ranked[0] if ranked else None

    def format_ranking_table(self, ranked_cards: list[dict]) -> str:
        if not ranked_cards:
            return "No cards to display."

        lines = [f"{'#':<3} {'Name':<22} {'Series':<18} {'WL':>7} {'Gen':>5} {'Score':>8}",
                 "─" * 70]
        for i, card in enumerate(ranked_cards, 1):
            lines.append(
                f"{i:<3} "
                f"{card.get('name', 'Unknown')[:21]:<22} "
                f"{card.get('series', '?')[:17]:<18} "
                f"{card.get('wishlist', 0):>7,} "
                f"{'G' + str(card.get('generation', '?')):>5} "
                f"{card.get('score', 0):>8.1f}"
            )
        return "\n".join(lines)
