"""
database/models.py
SQLite schema definitions and database initialization.
"""

import aiosqlite
import os
from core.logger import setup_logger

logger = setup_logger("db.models")

CREATE_DROPS_TABLE = """
CREATE TABLE IF NOT EXISTS drops (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp     DATETIME NOT NULL DEFAULT (datetime('now')),
    guild_id      INTEGER NOT NULL,
    channel_id    INTEGER NOT NULL,
    session_id    INTEGER,
    card1_name       TEXT,
    card1_series     TEXT,
    card1_generation INTEGER,
    card1_wishlist   INTEGER DEFAULT 0,
    card1_rarity     TEXT,
    card1_claimed    BOOLEAN DEFAULT 0,
    card2_name       TEXT,
    card2_series     TEXT,
    card2_generation INTEGER,
    card2_wishlist   INTEGER DEFAULT 0,
    card2_rarity     TEXT,
    card2_claimed    BOOLEAN DEFAULT 0,
    card3_name       TEXT,
    card3_series     TEXT,
    card3_generation INTEGER,
    card3_wishlist   INTEGER DEFAULT 0,
    card3_rarity     TEXT,
    card3_claimed    BOOLEAN DEFAULT 0,
    recommended_slot INTEGER,
    recommended_name TEXT,
    recommended_score REAL,
    recommended_reason TEXT
);
"""

CREATE_CLAIMS_TABLE = """
CREATE TABLE IF NOT EXISTS claims (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    drop_id     INTEGER REFERENCES drops(id),
    timestamp   DATETIME NOT NULL DEFAULT (datetime('now')),
    guild_id    INTEGER NOT NULL,
    channel_id  INTEGER NOT NULL,
    card_name   TEXT NOT NULL,
    card_series TEXT,
    generation  INTEGER,
    wishlist    INTEGER DEFAULT 0,
    rarity      TEXT,
    score       REAL
);
"""

CREATE_USERS_TABLE = """
CREATE TABLE IF NOT EXISTS users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER UNIQUE NOT NULL,
    username        TEXT,
    total_drops     INTEGER DEFAULT 0,
    total_claims    INTEGER DEFAULT 0,
    best_gen        INTEGER,
    best_wishlist   INTEGER DEFAULT 0,
    created_at      DATETIME DEFAULT (datetime('now')),
    last_active     DATETIME DEFAULT (datetime('now'))
);
"""

CREATE_STATISTICS_TABLE = """
CREATE TABLE IF NOT EXISTS statistics (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    period          TEXT NOT NULL,
    period_start    DATETIME NOT NULL,
    guild_id        INTEGER,
    channel_id      INTEGER,
    total_drops     INTEGER DEFAULT 0,
    avg_wishlist    REAL DEFAULT 0,
    max_wishlist    INTEGER DEFAULT 0,
    min_generation  INTEGER,
    best_card_name  TEXT,
    best_card_score REAL
);
"""

CREATE_SESSIONS_TABLE = """
CREATE TABLE IF NOT EXISTS sessions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at  DATETIME NOT NULL DEFAULT (datetime('now')),
    ended_at    DATETIME,
    guild_id    INTEGER,
    channel_id  INTEGER,
    total_drops INTEGER DEFAULT 0,
    status      TEXT DEFAULT 'active'
);
"""

CREATE_INDEXES = [
    "CREATE INDEX IF NOT EXISTS idx_drops_timestamp ON drops(timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_drops_channel ON drops(channel_id);",
    "CREATE INDEX IF NOT EXISTS idx_drops_guild ON drops(guild_id);",
    "CREATE INDEX IF NOT EXISTS idx_claims_timestamp ON claims(timestamp);",
    "CREATE INDEX IF NOT EXISTS idx_stats_period ON statistics(period, period_start);",
]

ALL_SCHEMAS = [
    CREATE_DROPS_TABLE,
    CREATE_CLAIMS_TABLE,
    CREATE_USERS_TABLE,
    CREATE_STATISTICS_TABLE,
    CREATE_SESSIONS_TABLE,
]


async def initialize_database(db_path: str) -> None:
    db_dir = os.path.dirname(os.path.abspath(db_path))
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(db_path) as db:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA foreign_keys=ON;")

        for schema in ALL_SCHEMAS:
            await db.execute(schema)

        for index_sql in CREATE_INDEXES:
            await db.execute(index_sql)

        await db.commit()

    logger.info(f"Database initialized: {db_path}")
