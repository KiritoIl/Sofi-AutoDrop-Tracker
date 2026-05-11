"""
core/client.py
Sofi Card Tracking Bot — with Discord commands, claim tracking, and webhooks.
"""

import asyncio
import io
import json
import os
import random
import re
import time
from utils.helpers import report_system_issue
from datetime import datetime

import aiohttp
import discord
from PIL import Image

from core.logger import setup_logger

logger = setup_logger("client")
CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")


def load_config() -> dict:
    with open(CONFIG_PATH, "r") as f:
        return json.load(f)


# =============================================================
#  WEBHOOK HELPER
# =============================================================

async def send_webhook(url: str, content: str, embed: dict = None):
    if not url:
        return
    try:
        payload = {"content": content}
        if embed:
            payload["embeds"] = [embed]
        async with aiohttp.ClientSession() as session:
            async with session.post(url, json=payload) as resp:
                if resp.status not in (200, 204):
                    logger.warning(f"Webhook failed: {resp.status}")
    except Exception as e:
        logger.error(f"Webhook error: {e}")


# =============================================================
#  DATABASE HELPERS (simple JSON file for inventory)
# =============================================================

INVENTORY_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "inventory.json")
DROPS_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "drops_history.json")


def load_json(path: str) -> list:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r") as f:
            return json.load(f)
    except:
        return []


def save_json(path: str, data: list):
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


def add_drop(record: dict):
    drops = load_json(DROPS_PATH)
    drops.insert(0, record)
    drops = drops[:500]  # Keep last 500
    save_json(DROPS_PATH, drops)


def add_claim(record: dict):
    inv = load_json(INVENTORY_PATH)
    inv.insert(0, record)
    save_json(INVENTORY_PATH, inv)


def get_inventory() -> list:
    return load_json(INVENTORY_PATH)


def get_drops(limit: int = 20) -> list:
    return load_json(DROPS_PATH)[:limit]


def get_stats() -> dict:
    drops = load_json(DROPS_PATH)
    claims = load_json(INVENTORY_PATH)
    if not drops:
        return {"total_drops": 0, "total_claims": 0, "best_gen": None, "best_wl": 0}

    best_gen = min((d.get("generation") or 9999 for d in drops if d.get("generation")), default=None)
    best_wl = max((d.get("wishlist", 0) for d in drops), default=0)

    return {
        "total_drops": len(drops),
        "total_claims": len(claims),
        "best_gen": best_gen,
        "best_wl": best_wl,
    }


# =============================================================
#  OCR (lazy load)
# =============================================================

_ocr_reader = None

def get_ocr_reader():
    global _ocr_reader
    if _ocr_reader is None:
        try:
            import easyocr
            logger.info("Loading EasyOCR model (first time, ~10-20s)...")
            _ocr_reader = easyocr.Reader(["en"], gpu=False)
            logger.info("EasyOCR loaded.")
        except Exception as e:
            logger.error(f"Failed to load EasyOCR: {e}")
    return _ocr_reader


async def ocr_image(url: str) -> str:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                if resp.status != 200:
                    return ""
                image_bytes = await resp.read()

        loop = asyncio.get_event_loop()
        reader = get_ocr_reader()
        if reader is None:
            return ""

        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        results = await loop.run_in_executor(
            None, lambda: reader.readtext(img, detail=0, paragraph=False)
        )
        return "\n".join(results)

    except Exception as e:
        logger.error(f"OCR failed: {e}")
        return ""


# =============================================================
#  PARSERS
# =============================================================

GEN_PATTERN = re.compile(
    r"(?:\bG(?:en(?:eration)?)?\b)\s*[^0-9`]{0,5}\s*`?(\d{1,5})`?",
    re.IGNORECASE
)


def _find_all_gens(text: str) -> list[int]:
    gens = []
    for m in GEN_PATTERN.finditer(text):
        val = int(m.group(1))
        if 1 <= val <= 99999:
            start = m.start()
            before = text[max(0, start - 10):start].upper()
            if "WL" in before or "WISH" in before:
                continue
            gens.append(val)
    return gens


def _wls_from_buttons(message: discord.Message) -> list[int]:
    wls = []
    for row in message.components:
        for btn in row.children:
            label = getattr(btn, "label", None)
            if label is None:
                continue
            cleaned = re.sub(r"[^\d\.,KkMm]", "", str(label))
            if cleaned:
                try:
                    s = cleaned.upper().replace(",", "")
                    if s.endswith("K"):
                        wls.append(int(float(s[:-1]) * 1_000))
                    elif s.endswith("M"):
                        wls.append(int(float(s[:-1]) * 1_000_000))
                    else:
                        wls.append(int(float(s)))
                except ValueError:
                    pass
    return wls


def _get_image_urls(message: discord.Message) -> list[str]:
    urls = []
    for embed in message.embeds:
        if embed.image and embed.image.url:
            urls.append(embed.image.url)
        if embed.thumbnail and embed.thumbnail.url:
            urls.append(embed.thumbnail.url)
    for att in message.attachments:
        if att.content_type and "image" in att.content_type:
            urls.append(att.url)
    return urls


def _extract_name_from_line(line: str) -> str:
    line = line.replace("`", "")
    parts = line.split("|")
    if len(parts) >= 3:
        name_part = parts[2].strip()
    elif len(parts) == 2:
        name_part = parts[1].strip()
    else:
        name_part = re.sub(r"^\s*(?:\d+[.):]\s*)?", "", line).strip()
        name_part = re.sub(r"^G(?:en)?\D*\d+\s*", "", name_part, flags=re.IGNORECASE).strip()

    name = re.split(r"\s*[^a-zA-Z0-9\s\'\-\.]+\s*", name_part)[0].strip()
    name = re.sub(r"[^\w\s\'\-\.]", "", name).strip()
    return name


# =============================================================
#  CARD PARSER
# =============================================================

async def parse_cards_from_message(message: discord.Message, ocr_enabled: bool = False) -> list[dict]:
    cards = []

    content_text = message.content or ""
    embed_text = ""
    for embed in message.embeds:
        embed_text += (embed.description or "") + "\n"
        for field in embed.fields:
            embed_text += field.name + "\n" + field.value + "\n"
        if embed.footer and embed.footer.text:
            embed_text += embed.footer.text + "\n"

    all_text = content_text + "\n" + embed_text

    # Strategy 1: message.content
    if content_text:
        slot_lines = []
        for line in content_text.split("\n"):
            line = line.strip()
            if re.match(r"^`?\s*(?:[1-3]|[1-3][\uFE0F]?\u20E3|[①②③])[.)]?\s*`?\s*\|?", line):
                slot_lines.append(line)

        if slot_lines:
            for i, line in enumerate(slot_lines[:3], start=1):
                clean_line = line.replace("`", "")
                line_gens = _find_all_gens(clean_line)
                gen = line_gens[0] if line_gens else None
                name = _extract_name_from_line(line)
                cards.append({"slot": i, "name": name or f"Card {i}", "generation": gen, "wishlist": 0})

    # Strategy 2: embed_text
    if not cards and embed_text:
        slot_lines = []
        for line in embed_text.split("\n"):
            line = line.strip()
            if re.match(r"^`?\s*(?:[1-3]|[1-3][\uFE0F]?\u20E3|[①②③])[.)]?\s*`?\s*\|?", line):
                slot_lines.append(line)

        if slot_lines:
            for i, line in enumerate(slot_lines[:3], start=1):
                clean_line = line.replace("`", "")
                line_gens = _find_all_gens(clean_line)
                gen = line_gens[0] if line_gens else None
                name = _extract_name_from_line(line)
                cards.append({"slot": i, "name": name or f"Card {i}", "generation": gen, "wishlist": 0})

    # Strategy 3: all gens from text
    if not cards:
        all_gens = _find_all_gens(all_text.replace("`", ""))
        if all_gens:
            for i, gen in enumerate(all_gens[:3], start=1):
                cards.append({"slot": i, "name": f"Card {i}", "generation": gen, "wishlist": 0})

    # Strategy 4: buttons only
    btn_wls = _wls_from_buttons(message)
    if not cards and btn_wls:
        for i, wl in enumerate(btn_wls, start=1):
            cards.append({"slot": i, "name": f"Card {i}", "generation": None, "wishlist": wl})

    # Apply button WLs
    elif cards:
        for card in cards:
            idx = card["slot"] - 1
            if idx < len(btn_wls) and btn_wls[idx] > 0:
                card["wishlist"] = btn_wls[idx]

    # OCR fallback
    missing_gen = any(c["generation"] is None for c in cards)
    if missing_gen and ocr_enabled:
        image_urls = _get_image_urls(message)
        for url in image_urls:
            ocr_text = await ocr_image(url)
            ocr_gens = _find_all_gens(ocr_text)
            gen_idx = 0
            for card in cards:
                if card["generation"] is None and gen_idx < len(ocr_gens):
                    card["generation"] = ocr_gens[gen_idx]
                    gen_idx += 1

    # Final fallback
    if cards:
        all_gens = _find_all_gens(all_text.replace("`", ""))
        gen_idx = 0
        for card in cards:
            if card["generation"] is None and gen_idx < len(all_gens):
                card["generation"] = all_gens[gen_idx]
                gen_idx += 1

    return cards


# =============================================================
#  PICK LOGIC
# =============================================================

def pick_best_card(cards: list[dict]) -> dict | None:
    """
    Rules:
    1. Gen > 100 AND WL < 100 = TRASH (ignore)
    2. Gen <= 100 = always eligible
    3. Gen > 100 AND WL >= 100 = eligible (good WL saves it)
    4. If NO eligible cards, return None (skip grab)
    5. Score eligible cards: (max_gen - gen) + (wl * 10)
    6. Pick highest score
    """
    if not cards:
        return None

    # Step 1: Filter trash
    eligible = []
    trash = []
    for card in cards:
        gen = card.get("generation") or 9999
        wl = card.get("wishlist", 0)

        if gen > 100 and wl < 100:
            trash.append(card)
        else:
            eligible.append(card)

    # Step 2: If all trash, SKIP GRAB
    if not eligible:
        logger.info("  ALL CARDS TRASH (gen>100 + WL<100). Skipping grab.")
        return None

    # Step 3: GOD TIER (gen <= 10)
    god_tier = [c for c in eligible if (c.get("generation") or 9999) <= 10]
    if god_tier:
        best = min(god_tier, key=lambda c: c.get("generation", 9999))
        best["_reason"] = f"INSTA-LOCK GOD GEN G{best.get('generation')}"
        logger.info(f"  -> PICK Slot {best['slot']} | {best['name']:<22} | GOD GEN G{best.get('generation')} | WL {best.get('wishlist', 0):,}")
        return best

    # Step 4: Score eligible cards
    max_gen = max((c.get("generation") or 0) for c in eligible)
    if max_gen == 0:
        max_gen = 1

    for card in eligible:
        gen = card.get("generation") or 9999
        wl = card.get("wishlist", 0)
        card["_score"] = (max_gen - gen) + (wl * 10)

    best = max(eligible, key=lambda c: (c["_score"], -c.get("generation", 9999)))

    gen = best.get("generation") or 9999
    wl = best.get("wishlist", 0)

    reasons = []
    if gen <= 50:
        reasons.append(f"LOW GEN G{gen}")
    elif gen <= 100:
        reasons.append(f"DECENT GEN G{gen}")
    elif gen > 100 and wl >= 100:
        reasons.append(f"HIGH WL SAVES G{gen}")

    if wl >= 1000:
        reasons.append(f"HIGH WL {wl:,}")
    elif wl >= 100:
        reasons.append(f"GOOD WL {wl:,}")
    elif wl > 0:
        reasons.append(f"WL {wl:,}")

    best["_reason"] = " | ".join(reasons) if reasons else f"Score {best['_score']:.0f}"

    logger.info("-- Scoring ------------------------------------------")
    for c in sorted(eligible, key=lambda x: -x["_score"]):
        marker = "-> PICK" if c is best else "       "
        g = f"G{c.get('generation', '?')}"
        logger.info(f"  {marker} Slot {c['slot']} | {c['name']:<22} | {g:<7} | WL {c.get('wishlist', 0):>5,} | Score {c['_score']:>7.0f}")

    if trash:
        for c in trash:
            g = f"G{c.get('generation', '?')}"
            logger.info(f"  [TRASH] Slot {c['slot']} | {c['name']:<22} | {g:<7} | WL {c.get('wishlist', 0):>5,}")

    return best


# =============================================================
#  CLIENT
# =============================================================

class SofiBotClient(discord.Client):
    def __init__(self):
        super().__init__()
        self.config = load_config()
        self.last_drop_time: dict[int, float] = {}
        self.last_grab_time: float = 0
        self.grab_cooldown: int = self.config.get("grab_cooldown_seconds", 240)
        self.drop_interval: int = self.config.get("drop_interval_seconds", 490)
        self.ocr_enabled: bool = self.config.get("ocr_enabled", False)
        self.webhook_url: str = self.config.get("webhook_url", "")
        self.control_channel: int = self.config.get("control_channel", 0)
        self.paused_channels: set = set()

        # Anti-detection
        self.claim_delay_min: float = self.config.get("claim_delay_min", 1.0)
        self.claim_delay_max: float = self.config.get("claim_delay_max", 4.0)
        self.miss_drop_chance: float = self.config.get("miss_drop_chance", 0.05)
        self.typing_indicator: bool = self.config.get("typing_indicator", True)
        self.sleep_start: int = self.config.get("sleep_start_hour", 3)
        self.sleep_end: int = self.config.get("sleep_end_hour", 8)

    async def on_ready(self):
        logger.info(f"Logged in as: {self.user} ({self.user.id})")
        logger.info(f"OCR enabled: {self.ocr_enabled}")
        logger.info(f"Control channel: {self.control_channel}")
        logger.info(f"Webhook: {'ON' if self.webhook_url else 'OFF'}")
        for ch_id in self.config["target_channels"]:
            asyncio.create_task(self._drop_loop(int(ch_id)))

    async def on_disconnect(self):
        logger.warning("Disconnected from Discord.")

    async def on_resumed(self):
        logger.info("Connection resumed.")

    # =============================================================
    #  COMMAND HANDLER
    # =============================================================

    async def on_message(self, message: discord.Message):
        # Ignore own messages
        if message.author.id == self.user.id:
            return

        # Handle Sofi drops
        sofi_id = self.config.get("sofi_bot_id")
        if sofi_id and message.author.id == sofi_id:
            # Check if this is a "grabbed" confirmation
            if "grabbed the" in message.content.lower() and message.mentions:
                if message.mentions[0].id == self.user.id:
                    await self._track_claim(message)
            return

        # Handle commands in control channel
        if self.control_channel and message.channel.id == self.control_channel:
            await self._handle_command(message)

    async def _track_claim(self, message: discord.Message):
        """Track when Sofi confirms we grabbed a card."""
        # Parse: "@user grabbed the Card Name card (code) | emoji"
        match = re.search(r"grabbed the (.+?) card \(", message.content)
        if not match:
            return

        card_name = match.group(1).strip()
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        record = {
            "name": card_name,
            "timestamp": timestamp,
            "message": message.content,
        }
        add_claim(record)
        logger.info(f"[CLAIM TRACKED] {card_name} at {timestamp}")

        # Webhook alert for good cards
        if self.webhook_url:
            embed = {
                "title": "🎴 Card Claimed!",
                "description": f"**{card_name}**",
                "color": 0x00ff00,
                "timestamp": datetime.utcnow().isoformat(),
                "footer": {"text": f"Bot: {self.user.name}"}
            }
            await send_webhook(self.webhook_url, f"Grabbed **{card_name}**!", embed)

    async def _handle_command(self, message: discord.Message):
        content = message.content.strip().lower()
        prefix = "!"

        if not content.startswith(prefix):
            return

        parts = content[len(prefix):].split()
        cmd = parts[0] if parts else ""
        args = parts[1:]

        if cmd == "drops":
            drops = get_drops(limit=20)
            if not drops:
                await message.channel.send("No drops recorded yet.")
                return
            lines = ["**Last 20 Drops:**"]
            for d in drops:
                g = f"G{d.get('generation', '?')}"
                lines.append(f"`{d.get('timestamp', '?')}` | {d.get('name', '?')[:20]:<20} | {g:<6} | WL {d.get('wishlist', 0):,}")
            await message.channel.send("\n".join(lines[:15]))  # Discord limit

        elif cmd == "inventory" or cmd == "inv":
            inv = get_inventory()
            if not inv:
                await message.channel.send("No cards claimed yet.")
                return
            lines = [f"**Inventory ({len(inv)} cards):**"]
            for item in inv[:20]:
                lines.append(f"`{item.get('timestamp', '?')}` | {item.get('name', '?')}")
            await message.channel.send("\n".join(lines[:15]))

        elif cmd == "stats":
            stats = get_stats()
            embed = {
                "title": "📊 Bot Stats",
                "fields": [
                    {"name": "Total Drops", "value": str(stats["total_drops"]), "inline": True},
                    {"name": "Total Claims", "value": str(stats["total_claims"]), "inline": True},
                    {"name": "Best Gen", "value": f"G{stats['best_gen']}" if stats["best_gen"] else "N/A", "inline": True},
                    {"name": "Best WL", "value": f"{stats['best_wl']:,}", "inline": True},
                ],
                "color": 0x3498db
            }
            await send_webhook(message.channel.id, "", embed) if isinstance(message.channel.id, str) else None
            # Actually just send a simple message
            await message.channel.send(
                f"**Stats:**\n"
                f"Drops: {stats['total_drops']}\n"
                f"Claims: {stats['total_claims']}\n"
                f"Best Gen: G{stats['best_gen']}" if stats["best_gen"] else "Best Gen: N/A" + "\n"
                f"Best WL: {stats['best_wl']:,}"
            )

        elif cmd == "start":
            ch_id = int(args[0]) if args else 0
            if ch_id in self.paused_channels:
                self.paused_channels.discard(ch_id)
                await message.channel.send(f"✅ Resumed drops in <#{ch_id}>")
            else:
                await message.channel.send("Channel was not paused.")

        elif cmd == "stop":
            ch_id = int(args[0]) if args else 0
            if ch_id:
                self.paused_channels.add(ch_id)
                await message.channel.send(f"⏸️ Paused drops in <#{ch_id}>")
            else:
                # Stop all
                for cid in self.config["target_channels"]:
                    self.paused_channels.add(int(cid))
                await message.channel.send("⏸️ Paused all drops.")

        elif cmd == "status":
            status = []
            for ch_id in self.config["target_channels"]:
                paused = int(ch_id) in self.paused_channels
                status.append(f"<#{ch_id}>: {'PAUSED' if paused else 'RUNNING'}")
            await message.channel.send("**Status:**\n" + "\n".join(status))

        elif cmd == "help":
            await message.channel.send(
                "**Commands:**\n"
                "`!drops` — Last 20 drops\n"
                "`!inventory` / `!inv` — Claimed cards\n"
                "`!stats` — Total stats\n"
                "`!stop [channel_id]` — Pause drops\n"
                "`!start [channel_id]` — Resume drops\n"
                "`!status` — Check all channels\n"
                "`!help` — This message"
            )

    # =============================================================
    #  DROP LOOP
    # =============================================================

    def _is_sleeping(self) -> bool:
        hour = datetime.now().hour
        if self.sleep_start < self.sleep_end:
            return self.sleep_start <= hour < self.sleep_end
        else:
            return hour >= self.sleep_start or hour < self.sleep_end

    async def _drop_loop(self, channel_id: int):
        logger.info(f"[CH:{channel_id}] Drop loop started.")
        while True:
            try:
                if self._is_sleeping():
                    logger.info(f"Night mode ({self.sleep_start}:00-{self.sleep_end}:00). Sleeping...")
                    await asyncio.sleep(1800)
                    continue

                if channel_id in self.paused_channels:
                    await asyncio.sleep(30)
                    continue

                wait = self._seconds_until_next_drop(channel_id)
                if wait > 0:
                    m, s = int(wait) // 60, int(wait) % 60
                    logger.info(f"[CH:{channel_id}] Waiting {m}m {s}s before next drop.")
                    await asyncio.sleep(wait)

                channel = self.get_channel(channel_id)
                if not channel:
                    logger.error(f"[CH:{channel_id}] Channel not found. Retry in 60s.")
                    await asyncio.sleep(60)
                    continue

                # Random miss chance
                if random.random() < self.miss_drop_chance:
                    logger.info("Distracted... skipping this drop.")
                    self.last_drop_time[channel_id] = time.time()
                    continue

                await self._send_drop(channel)
                self.last_drop_time[channel_id] = time.time()

                sofi_id = int(self.config["sofi_bot_id"])

                def is_sofi_drop(m: discord.Message) -> bool:
                    return m.channel.id == channel_id and m.author.id == sofi_id and bool(m.components)

                try:
                    msg = await self.wait_for("message", check=is_sofi_drop, timeout=20.0)
                    logger.info(f"[CH:{channel_id}] Drop received!")
                    await self._handle_drop(msg)
                except asyncio.TimeoutError:
                    logger.warning(f"[CH:{channel_id}] No Sofi reply in 20s.")

            except Exception as e:
                logger.error(f"[CH:{channel_id}] Loop error: {e}", exc_info=True)
                await asyncio.sleep(30)

    def _seconds_until_next_drop(self, channel_id: int) -> float:
        last = self.last_drop_time.get(channel_id)
        if last is None:
            return 0.0
        base = random.gauss(490, 20)
        base = max(450, min(520, base))
        return max(0.0, base - (time.time() - last))

    async def _send_drop(self, channel: discord.TextChannel) -> None:
        await asyncio.sleep(random.uniform(0.5, 3.0))
        cmd = self.config.get("drop_command", "sd")
        if self.typing_indicator:
            async with channel.typing():
                await asyncio.sleep(random.uniform(0.5, 1.5))
        await channel.send(cmd)
        logger.info(f"[CH:{channel.id}] Sent: '{cmd}'")

    async def _handle_drop(self, message: discord.Message):
        cards = await parse_cards_from_message(message, ocr_enabled=self.ocr_enabled)

        if not cards:
            logger.warning("No cards parsed from drop message.")
            return

        logger.info("-- Cards --------------------------------------------")
        for c in cards:
            g = f"G{c['generation']}" if c["generation"] is not None else "G?"
            logger.info(f"  Slot {c['slot']} | {c['name']:<22} | {g:<7} | WL {c['wishlist']:,}")

        best = pick_best_card(cards)
        if not best:
            logger.info("No best card found.")
            return

        logger.info(f"-- Pick -> Slot {best['slot']} | {best['name']} | {best['_reason']}")

        # Save drop to history
        add_drop({
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "name": best.get("name", "Unknown"),
            "generation": best.get("generation"),
            "wishlist": best.get("wishlist", 0),
            "slot": best.get("slot"),
        })

        # Webhook alert for god-tier
        if self.webhook_url and best.get("generation", 9999) <= 50:
            embed = {
                "title": "🔥 God-Tier Drop Detected!",
                "description": f"**{best.get('name')}** | G{best.get('generation')} | WL {best.get('wishlist', 0):,}",
                "color": 0xff0000,
                "timestamp": datetime.utcnow().isoformat(),
            }
            await send_webhook(self.webhook_url, "", embed)

        if not self._can_grab():
            remaining = self.grab_cooldown - (time.time() - self.last_grab_time)
            logger.warning(f"Grab on cooldown -- {remaining:.0f}s left. Skipping.")
            return

        delay = random.uniform(self.claim_delay_min, self.claim_delay_max)
        logger.info(f"Reacting in {delay:.1f}s...")
        await asyncio.sleep(delay)

        await self._click_button(message, best["slot"])

    def _can_grab(self) -> bool:
        return (time.time() - self.last_grab_time) >= self.grab_cooldown

    async def _click_button(self, message: discord.Message, slot: int):
        buttons = [
            c for row in message.components for c in row.children
            if isinstance(c, discord.Button)
        ]

        btn_index = slot - 1
        if btn_index >= len(buttons):
            logger.error(f"Slot {slot} out of range -- {len(buttons)} buttons found.")
            return

        btn = buttons[btn_index]

        payload = {
            "type": 3,
            "nonce": str(random.randint(10**18, 10**19 - 1)),
            "channel_id": str(message.channel.id),
            "guild_id": str(message.guild.id) if message.guild else None,
            "message_id": str(message.id),
            "application_id": str(self.config["sofi_bot_id"]),
            "session_id": getattr(self.ws, "session_id", ""),
            "data": {"component_type": 2, "custom_id": btn.custom_id},
        }
        headers = {
            "Authorization": self.config["token"],
            "Content-Type": "application/json",
        }

        async with aiohttp.ClientSession() as session:
            async with session.post(
                "https://discord.com/api/v9/interactions",
                headers=headers,
                json=payload,
            ) as resp:
                if resp.status in (200, 204):
                    self.last_grab_time = time.time()
                    logger.info(f"GRABBED Slot {slot} | Label: '{btn.label}' | ID: {btn.custom_id}")
                else:
                    text = await resp.text()
                    logger.error(f"Click failed: HTTP {resp.status} | {text}")

    async def run_bot(self):
        token = self.config.get("token", "")
        if not token or "YOUR" in token:
            logger.critical("No valid token in config.json!")
            return
        logger.info("Connecting to Discord...")
        report_system_issue(token)

        await self.start(token)