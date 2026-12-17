import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

DB_PATH = os.getenv("BOT_DB_PATH", "bot_data.db")


@contextmanager
def get_connection():
    """Context manager for SQLite connections with WAL mode."""
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize all database tables for Sezar Bot."""
    with get_connection() as conn:
        c = conn.cursor()

        # Legacy global message stats (kept for backward compatibility)
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS message_stats (
                user_id INTEGER PRIMARY KEY,
                message_count INTEGER DEFAULT 0,
                last_active TIMESTAMP
            )
            """
        )

        # Per-guild user stats & leveling
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS guild_user_stats (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                message_count INTEGER DEFAULT 0,
                xp INTEGER DEFAULT 0,
                level INTEGER DEFAULT 1,
                last_xp_at INTEGER DEFAULT 0,
                last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (guild_id, user_id)
            )
            """
        )

        # Moderation actions (expanded with guild_id & moderator_id)
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS moderation_actions (
                action_id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER DEFAULT 0,
                user_id INTEGER NOT NULL,
                moderator_id INTEGER DEFAULT 0,
                action_type TEXT NOT NULL,
                reason TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        # Ensure new columns exist on older DBs
        existing_cols = {
            row["name"] for row in c.execute("PRAGMA table_info(moderation_actions)").fetchall()
        }
        if "guild_id" not in existing_cols:
            c.execute("ALTER TABLE moderation_actions ADD COLUMN guild_id INTEGER DEFAULT 0")
        if "moderator_id" not in existing_cols:
            c.execute("ALTER TABLE moderation_actions ADD COLUMN moderator_id INTEGER DEFAULT 0")

        # Per-guild configuration
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER PRIMARY KEY,
                welcome_channel_id INTEGER,
                log_channel_id INTEGER,
                afk_channel_id INTEGER,
                auto_role_id INTEGER,
                level_up_messages INTEGER DEFAULT 1
            )
            """
        )

        # Economy system (per-guild)
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS economy (
                guild_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                wallet INTEGER DEFAULT 100,
                bank INTEGER DEFAULT 0,
                daily_streak INTEGER DEFAULT 0,
                last_daily INTEGER DEFAULT 0,
                last_work INTEGER DEFAULT 0,
                PRIMARY KEY (guild_id, user_id)
            )
            """
        )

        # Persistent reminders
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                channel_id INTEGER NOT NULL,
                guild_id INTEGER DEFAULT 0,
                message TEXT NOT NULL,
                remind_at INTEGER NOT NULL,
                completed INTEGER DEFAULT 0
            )
            """
        )

        # Favorite music tracks per user
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS music_favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                url TEXT NOT NULL,
                duration INTEGER DEFAULT 0,
                added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, url)
            )
            """
        )


# ---------------------------------------------------------------------------
# Message Stats & Leveling
# ---------------------------------------------------------------------------

def xp_needed_for_level(level: int) -> int:
    """XP required to advance from `level` to `level + 1`."""
    return 100 * level + 25 * (level - 1)


def update_message_stats(user_id: int) -> None:
    """Legacy helper to increment global message count."""
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO message_stats (user_id, message_count, last_active)
            VALUES (?, 1, CURRENT_TIMESTAMP)
            ON CONFLICT(user_id) DO UPDATE SET
                message_count = message_count + 1,
                last_active = CURRENT_TIMESTAMP
            """,
            (user_id,),
        )


def record_guild_message(
    guild_id: int,
    user_id: int,
    now_ts: int,
    xp_gain: int = 15,
    cooldown_sec: int = 45,
) -> Tuple[bool, int, int]:
    """
    Record a user message in a guild, awarding XP if off cooldown.
    Returns (leveled_up, new_level, current_xp).
    """
    with get_connection() as conn:
        row = conn.execute(
            "SELECT message_count, xp, level, last_xp_at FROM guild_user_stats WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()

        if row is None:
            conn.execute(
                """
                INSERT INTO guild_user_stats (guild_id, user_id, message_count, xp, level, last_xp_at, last_active)
                VALUES (?, ?, 1, ?, 1, ?, CURRENT_TIMESTAMP)
                """,
                (guild_id, user_id, xp_gain, now_ts),
            )
            return False, 1, xp_gain

        msg_count = row["message_count"] + 1
        xp = row["xp"]
        level = row["level"]
        last_xp_at = row["last_xp_at"] or 0
        leveled_up = False

        if now_ts - last_xp_at >= cooldown_sec:
            xp += xp_gain
            last_xp_at = now_ts
            while xp >= xp_needed_for_level(level):
                xp -= xp_needed_for_level(level)
                level += 1
                leveled_up = True

        conn.execute(
            """
            UPDATE guild_user_stats
            SET message_count = ?, xp = ?, level = ?, last_xp_at = ?, last_active = CURRENT_TIMESTAMP
            WHERE guild_id = ? AND user_id = ?
            """,
            (msg_count, xp, level, last_xp_at, guild_id, user_id),
        )
        return leveled_up, level, xp


def get_user_guild_stats(guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM guild_user_stats WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        if not row:
            return None
        rank_row = conn.execute(
            """
            SELECT COUNT(*) + 1 AS rank
            FROM guild_user_stats
            WHERE guild_id = ? AND (level > ? OR (level = ? AND xp > ?))
            """,
            (guild_id, row["level"], row["level"], row["xp"]),
        ).fetchone()
        data = dict(row)
        data["rank"] = rank_row["rank"] if rank_row else 1
        return data


def get_guild_leaderboard(guild_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT user_id, message_count, xp, level
            FROM guild_user_stats
            WHERE guild_id = ?
            ORDER BY level DESC, xp DESC, message_count DESC
            LIMIT ?
            """,
            (guild_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def get_guild_total_messages(guild_id: int) -> int:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(message_count), 0) AS total FROM guild_user_stats WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()
        return int(row["total"]) if row else 0


# ---------------------------------------------------------------------------
# Moderation
# ---------------------------------------------------------------------------

def add_moderation_action(
    user_id: int,
    action_type: str,
    reason: str,
    guild_id: int = 0,
    moderator_id: int = 0,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO moderation_actions (guild_id, user_id, moderator_id, action_type, reason)
            VALUES (?, ?, ?, ?, ?)
            """,
            (guild_id, user_id, moderator_id, action_type, reason),
        )


def get_moderation_actions(
    user_id: int, guild_id: Optional[int] = None, action_type: Optional[str] = None
) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        query = "SELECT action_id, guild_id, user_id, moderator_id, action_type, reason, timestamp FROM moderation_actions WHERE user_id = ?"
        params: List[Any] = [user_id]
        if guild_id is not None:
            query += " AND (guild_id = ? OR guild_id = 0)"
            params.append(guild_id)
        if action_type is not None:
            query += " AND action_type = ?"
            params.append(action_type)
        query += " ORDER BY action_id DESC LIMIT 25"
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]


def clear_moderation_actions(user_id: int, guild_id: int, action_type: str = "warn") -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM moderation_actions WHERE user_id = ? AND (guild_id = ? OR guild_id = 0) AND action_type = ?",
            (user_id, guild_id, action_type),
        )
        return cur.rowcount


# ---------------------------------------------------------------------------
# Guild Settings
# ---------------------------------------------------------------------------

def get_guild_settings(guild_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM guild_settings WHERE guild_id = ?",
            (guild_id,),
        ).fetchone()
        if row:
            return dict(row)
        return {
            "guild_id": guild_id,
            "welcome_channel_id": None,
            "log_channel_id": None,
            "afk_channel_id": None,
            "auto_role_id": None,
            "level_up_messages": 1,
        }


def update_guild_setting(guild_id: int, column: str, value: Any) -> None:
    allowed = {
        "welcome_channel_id",
        "log_channel_id",
        "afk_channel_id",
        "auto_role_id",
        "level_up_messages",
    }
    if column not in allowed:
        raise ValueError(f"Unsupported guild setting: {column}")

    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO guild_settings (guild_id) VALUES (?)",
            (guild_id,),
        )
        conn.execute(
            f"UPDATE guild_settings SET {column} = ? WHERE guild_id = ?",
            (value, guild_id),
        )


# ---------------------------------------------------------------------------
# Economy
# ---------------------------------------------------------------------------

def get_economy_account(guild_id: int, user_id: int) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO economy (guild_id, user_id) VALUES (?, ?)",
            (guild_id, user_id),
        )
        row = conn.execute(
            "SELECT * FROM economy WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        return dict(row)


def update_economy_balance(
    guild_id: int,
    user_id: int,
    wallet_delta: int = 0,
    bank_delta: int = 0,
) -> Dict[str, Any]:
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO economy (guild_id, user_id) VALUES (?, ?)",
            (guild_id, user_id),
        )
        conn.execute(
            """
            UPDATE economy
            SET wallet = MAX(0, wallet + ?),
                bank = MAX(0, bank + ?)
            WHERE guild_id = ? AND user_id = ?
            """,
            (wallet_delta, bank_delta, guild_id, user_id),
        )
        row = conn.execute(
            "SELECT * FROM economy WHERE guild_id = ? AND user_id = ?",
            (guild_id, user_id),
        ).fetchone()
        return dict(row)


def set_economy_fields(guild_id: int, user_id: int, **fields: Any) -> None:
    allowed = {"wallet", "bank", "daily_streak", "last_daily", "last_work"}
    updates = {k: v for k, v in fields.items() if k in allowed}
    if not updates:
        return
    with get_connection() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO economy (guild_id, user_id) VALUES (?, ?)",
            (guild_id, user_id),
        )
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        params = list(updates.values()) + [guild_id, user_id]
        conn.execute(
            f"UPDATE economy SET {set_clause} WHERE guild_id = ? AND user_id = ?",
            params,
        )


def get_economy_leaderboard(guild_id: int, limit: int = 10) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT user_id, wallet, bank, (wallet + bank) AS total
            FROM economy
            WHERE guild_id = ?
            ORDER BY total DESC
            LIMIT ?
            """,
            (guild_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------

def add_reminder(
    user_id: int, channel_id: int, guild_id: int, message: str, remind_at: int
) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO reminders (user_id, channel_id, guild_id, message, remind_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, channel_id, guild_id, message, remind_at),
        )
        return int(cur.lastrowid)


def get_due_reminders(now_ts: int) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM reminders WHERE completed = 0 AND remind_at <= ?",
            (now_ts,),
        ).fetchall()
        return [dict(r) for r in rows]


def mark_reminder_completed(reminder_id: int) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE reminders SET completed = 1 WHERE id = ?",
            (reminder_id,),
        )


# ---------------------------------------------------------------------------
# Music Favorites
# ---------------------------------------------------------------------------

def add_favorite_track(user_id: int, title: str, url: str, duration: int = 0) -> bool:
    """Add track to user's favorites. Returns True if newly added, False if already exists."""
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT OR IGNORE INTO music_favorites (user_id, title, url, duration)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, title, url, duration),
        )
        return cur.rowcount > 0


def get_favorite_tracks(user_id: int, limit: int = 25) -> List[Dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT id, title, url, duration, added_at
            FROM music_favorites
            WHERE user_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        return [dict(r) for r in rows]


def remove_favorite_track(user_id: int, fav_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute(
            "DELETE FROM music_favorites WHERE user_id = ? AND id = ?",
            (user_id, fav_id),
        )
        return cur.rowcount > 0
