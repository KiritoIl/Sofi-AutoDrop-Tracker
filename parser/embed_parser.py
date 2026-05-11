"""
parser/embed_parser.py
Parses Discord embed messages from Sofi bot.
"""

import re
from typing import Optional
import discord
from core.logger import setup_logger

logger = setup_logger("embed_parser")

# FIXED: handles G•629, G·629, G.629, G#629, Gen 629, etc.
GENERATION_PATTERN = re.compile(r"G(?:en(?:eration)?)?[\s•·.]?#?(\d+)", re.IGNORECASE)

# Sofi doesn't always put "WL" in text — wishlist may be on buttons only
WISHLIST_PATTERN = re.compile(r"(?:WL|Wishlist)[:\s]*([0-9,]+)", re.IGNORECASE)
RARITY_PATTERN = re.compile(
    r"\b(common|uncommon|rare|epic|legendary|ultra rare|sr|ur|r|c)\b",
    re.IGNORECASE,
)
CLAIMED_PATTERN = re.compile(r"claimed", re.IGNORECASE)


class EmbedParser:
    """
    Parses Sofi bot drop embeds from Discord messages.
    """

    def parse(self, message: discord.Message) -> list[dict]:
        if not message.embeds:
            return []

        # Extract wishlist counts from button labels if available
        button_wls = self._extract_button_wishlists(message)

        all_cards = []
        for embed in message.embeds:
            cards = self._parse_embed(embed, button_wls)
            all_cards.extend(cards)

        if all_cards:
            logger.info(f"Parsed {len(all_cards)} card(s) from embed.")
        return all_cards

    def _extract_button_wishlists(self, message: discord.Message) -> list[int]:
        """
        Sofi puts wishlist counts on the heart claim buttons.
        Returns [wl1, wl2, wl3] parsed from button labels.
        """
        wishlists = []
        if not message.components:
            return wishlists

        for row in message.components:
            for component in row.children:
                if hasattr(component, 'label') and component.label:
                    # Label looks like "❤️ 34" or "0" or "34"
                    # Extract number from end
                    match = re.search(r'(\d+)$', str(component.label).strip())
                    if match:
                        wishlists.append(int(match.group(1)))
        return wishlists

    def _parse_embed(self, embed: discord.Embed, button_wls: list[int]) -> list[dict]:
        cards = []

        if embed.description:
            cards = self._parse_description(embed.description, button_wls)

        if not cards and embed.fields:
            cards = self._parse_fields(embed.fields, button_wls)

        if not cards and embed.title:
            card = self._parse_single_card(
                name=embed.title,
                body=embed.description or "",
                slot=1,
                button_wl=button_wls[0] if len(button_wls) > 0 else 0,
            )
            if card:
                cards = [card]

        return cards

    def _parse_description(self, description: str, button_wls: list[int]) -> list[dict]:
        cards = []
        # Split by double newlines or numbered prefixes like "1. ", "2. ", "3. "
        blocks = re.split(r"\n{2,}|(?=\n\d+[.)\s])", description.strip())

        for i, block in enumerate(blocks[:3], start=1):
            if not block.strip():
                continue
            wl = button_wls[i - 1] if len(button_wls) >= i else 0
            card = self._parse_single_card(
                name=self._extract_name(block),
                body=block,
                slot=i,
                button_wl=wl,
            )
            if card:
                cards.append(card)

        return cards

    def _parse_fields(self, fields: list, button_wls: list[int]) -> list[dict]:
        cards = []
        for i, field in enumerate(fields[:3], start=1):
            combined = f"{field.name}\n{field.value}"
            wl = button_wls[i - 1] if len(button_wls) >= i else 0
            card = self._parse_single_card(
                name=self._extract_name(field.name),
                body=combined,
                slot=i,
                button_wl=wl,
            )
            if card:
                cards.append(card)
        return cards

    def _parse_single_card(
        self,
        name: str,
        body: str,
        slot: int,
        button_wl: int = 0,
    ) -> Optional[dict]:
        if not name:
            return None

        generation = self._extract_generation(body)
        wishlist = self._extract_wishlist(body) or button_wl
        rarity = self._extract_rarity(body)
        claimed = bool(CLAIMED_PATTERN.search(body))
        series = self._extract_series(body, name)

        # Sofi cards always have a generation — use that as validity check
        if generation is None:
            return None

        return {
            "slot": slot,
            "name": name.strip(),
            "series": series,
            "generation": generation,
            "wishlist": wishlist,
            "rarity": rarity,
            "claimed": claimed,
            "raw_text": body[:500],
        }

    def _extract_name(self, text: str) -> str:
        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if not lines:
            return ""
        # Remove slot numbers and emoji prefixes
        name = re.sub(r"^\d+[.)\s]+", "", lines[0]).strip()
        name = re.sub(r"^[^\w]*", "", name).strip()
        # Remove generation marker like "G•629" from name line
        name = re.sub(r"G[•·.]?\d+", "", name, flags=re.IGNORECASE).strip()
        # Remove leading pipe/bar separators
        name = re.sub(r"^[\s|•·]+", "", name).strip()
        return name

    def _extract_series(self, text: str, name: str) -> str:
        match = re.search(r"[\|\(]([^\|\)]+)[\|\)]", text)
        if match:
            return match.group(1).strip()

        lines = [l.strip() for l in text.split("\n") if l.strip()]
        if len(lines) > 1 and name.lower() not in lines[1].lower():
            return lines[1][:50]

        return "Unknown"

    def _extract_generation(self, text: str) -> Optional[int]:
        match = GENERATION_PATTERN.search(text)
        if match:
            return int(match.group(1))
        return None

    def _extract_wishlist(self, text: str) -> int:
        match = WISHLIST_PATTERN.search(text)
        if match:
            raw = match.group(1).replace(",", "")
            return int(raw)
        return 0

    def _extract_rarity(self, text: str) -> str:
        match = RARITY_PATTERN.search(text)
        if match:
            return match.group(1).lower()
        return ""