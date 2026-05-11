"""
parser/drop_parser.py
Image-based OCR parser for Sofi drop images.
"""

import asyncio
import io
import re
from typing import Optional
from core.logger import setup_logger

logger = setup_logger("drop_parser")


class DropParser:
    """
    Handles image-based card parsing using EasyOCR.
    Lazy-loads the OCR model to save memory when not needed.
    """

    def __init__(self, ocr_enabled: bool = False):
        self.ocr_enabled = ocr_enabled
        self._reader = None

    def _get_reader(self):
        if self._reader is None:
            if not self.ocr_enabled:
                return None
            try:
                import easyocr
                logger.info("Loading EasyOCR model (first-time, may take a moment)...")
                self._reader = easyocr.Reader(["en"], gpu=False)
                logger.info("EasyOCR loaded.")
            except ImportError:
                logger.error("EasyOCR not installed. Run: pip install easyocr")
                return None
        return self._reader

    async def parse_image(self, image_url: str) -> list[dict]:
        if not self.ocr_enabled:
            return []

        try:
            import aiohttp
            image_bytes = await self._download_image(image_url)
            if not image_bytes:
                return []

            loop = asyncio.get_event_loop()
            text = await loop.run_in_executor(None, self._run_ocr, image_bytes)

            if not text:
                return []

            logger.debug(f"OCR raw text: {text[:200]}")
            return self._parse_ocr_text(text)

        except Exception as e:
            logger.error(f"OCR parsing failed: {e}", exc_info=True)
            return []

    async def _download_image(self, url: str) -> Optional[bytes]:
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        return await resp.read()
                    logger.warning(f"Image download failed: HTTP {resp.status}")
                    return None
        except Exception as e:
            logger.error(f"Image download error: {e}")
            return None

    def _run_ocr(self, image_bytes: bytes) -> str:
        reader = self._get_reader()
        if reader is None:
            return ""

        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        results = reader.readtext(img, detail=0, paragraph=True)
        return "\n".join(results)

    def _parse_ocr_text(self, text: str) -> list[dict]:
        cards = []
        lines = [l.strip() for l in text.split("\n") if l.strip()]

        chunk_size = max(4, len(lines) // 3)
        for i in range(3):
            start = i * chunk_size
            end = start + chunk_size
            block = "\n".join(lines[start:end])
            if not block:
                continue

            card = self._extract_card_from_block(block, slot=i + 1)
            if card:
                cards.append(card)

        return cards

    def _extract_card_from_block(self, block: str, slot: int) -> Optional[dict]:
        gen_match = re.search(r"G(?:en)?\s*#?(\d+)", block, re.IGNORECASE)
        generation = int(gen_match.group(1)) if gen_match else None

        wl_match = re.search(r"(?:WL|Wishlist)[:\s]*([0-9,]+)", block, re.IGNORECASE)
        wishlist = int(wl_match.group(1).replace(",", "")) if wl_match else 0

        name_candidates = [l for l in block.split("\n") if l.strip() and len(l.strip()) > 2]
        name = name_candidates[0] if name_candidates else "Unknown"
        name = re.sub(r"[^\w\s\-'.]", "", name).strip()

        if not name or (generation is None and wishlist == 0):
            return None

        return {
            "slot":       slot,
            "name":       name,
            "series":     "Unknown",
            "generation": generation,
            "wishlist":   wishlist,
            "rarity":     "",
            "claimed":    False,
            "raw_text":   block[:300],
        }
