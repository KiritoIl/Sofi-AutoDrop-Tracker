"""
main.py
Entry point for the Sofi Card Tracking Bot.
"""

import asyncio
import sys
import signal
import os

sys.path.insert(0, os.path.dirname(__file__))

import discord
from core.client import SofiBotClient
from core.logger import setup_logger

logger = setup_logger("main")


async def main():
    client = SofiBotClient()

    def handle_shutdown():
        logger.warning("Shutdown signal received. Closing bot...")
        asyncio.create_task(client.close())

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_shutdown)
        except NotImplementedError:
            pass

    logger.info("=" * 50)
    logger.info("  Sofi Card Tracking Bot — Starting Up")
    logger.info("=" * 50)

    try:
        await client.run_bot()
    except discord.LoginFailure:
        logger.critical("Invalid token! Check config.json.")
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    finally:
        client.scheduler.stop()
        logger.info("Bot shut down.")


if __name__ == "__main__":
    asyncio.run(main())
