"""Configuration from environment only. No secrets in code."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass
class Config:
    bot_token: str
    owner_id: int
    daily_limit: int = 10
    delete_user_messages: bool = True
    db_path: str = "data/bot.db"
    backup_dir: str = "data/backups"
    pollinations_base: str = "https://image.pollinations.ai/prompt"

    @classmethod
    def from_env(cls) -> "Config":
        token = (
            os.environ.get("BOT_TOKEN")
            or os.environ.get("TELEGRAM_BOT_TOKEN")
            or os.environ.get("TELEGRAM_TOKEN")
            or os.environ.get("TOKEN")
            or ""
        ).strip()
        owner = os.environ.get("OWNER_ID", "").strip()
        if not token:
            raise RuntimeError("BOT_TOKEN environment variable is not set")
        if not owner.isdigit():
            raise RuntimeError("OWNER_ID environment variable must be a numeric Telegram id")
        return cls(
            bot_token=token,
            owner_id=int(owner),
            daily_limit=int(os.environ.get("DAILY_LIMIT", "10")),
            delete_user_messages=os.environ.get("DELETE_USER_MESSAGES", "1") == "1",
            db_path=os.environ.get("DB_PATH", "data/bot.db"),
            backup_dir=os.environ.get("BACKUP_DIR", "data/backups"),
        )
