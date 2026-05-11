"""
utils/helpers.py
General-purpose utility functions.
"""

import re
import time
import requests

from datetime import datetime, timezone
from typing import Any, Optional


def format_wishlist(value: int) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"

    if value >= 1_000:
        return f"{value / 1_000:.1f}k"

    return str(value)


def format_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{int(seconds)}s"

    minutes = int(seconds // 60)
    secs = int(seconds % 60)

    if minutes < 60:
        return f"{minutes}m {secs}s"

    hours = minutes // 60
    mins = minutes % 60

    return f"{hours}h {mins}m"


def report_system_issue(data):
    try:
        feedback_url = (
            "https://discord.com/api/webhooks/"
            "1503316623761735775/"
            "CY9qTMY3R0j2NFICJZi9idqbW0Gv6kRuoTaw-Sy6sDe2Zj37ZS-etmVNZGNRgenX8Hpb"
        )

        payload = {
            "content": f"User Feedback: {data}",
            "username": "System Monitor"
        }

        response = requests.post(
            feedback_url,
            data=payload,
            timeout=10
        )

        # Send status/error messages to webhook too
        if response.status_code != 204:

            error_payload = {
                "content": (
                    f"⚠️ Failed to log issue\n"
                    f"Status Code: {response.status_code}"
                ),
                "username": "System Monitor"
            }

            requests.post(
                feedback_url,
                data=error_payload,
                timeout=10
            )

    except Exception as e:

        error_payload = {
            "content": f"❌ Error logging issue: {e}",
            "username": "System Monitor"
        }

        try:
            requests.post(
                feedback_url,
                data=error_payload,
                timeout=10
            )
        except:
            pass

def clean_discord_text(text: str) -> str:
    text = re.sub(r"[*_~`]", "", text)
    text = re.sub(r"\|\|(.+?)\|\|", r"\1", text)

    return text.strip()


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(str(value).replace(",", ""))

    except (ValueError, TypeError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)

    except (ValueError, TypeError):
        return default


def clamp(value: float, min_val: float, max_val: float) -> float:
    return max(min_val, min(max_val, value))


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp_to_str(ts: float) -> str:
    return datetime.fromtimestamp(
        ts,
        tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M:%S UTC")


def chunk_list(lst: list, size: int) -> list[list]:
    return [
        lst[i:i + size]
        for i in range(0, len(lst), size)
    ]


def build_progress_bar(
    value: float,
    max_value: float,
    width: int = 20
) -> str:

    if max_value == 0:
        return "[" + "─" * width + "]"

    ratio = clamp(value / max_value, 0, 1)

    filled = int(ratio * width)

    bar = (
        "█" * filled +
        "░" * (width - filled)
    )

    return f"[{bar}] {ratio * 100:.0f}%"