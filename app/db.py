"""SQLite storage: users, generations, favorites, saved, emoji usage, settings."""
from __future__ import annotations

import os
import shutil
import sqlite3
import threading
import time
from datetime import date

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  user_id INTEGER PRIMARY KEY, username TEXT, lang TEXT DEFAULT 'ar',
  welcomed INTEGER DEFAULT 0, created_at INTEGER);
CREATE TABLE IF NOT EXISTS generations(
  id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, kind TEXT,
  prompt TEXT, style TEXT, size TEXT, file_id TEXT, url TEXT,
  favorite INTEGER DEFAULT 0, saved INTEGER DEFAULT 0, created_at INTEGER);
CREATE TABLE IF NOT EXISTS emoji_usage(
  user_id INTEGER, code INTEGER, used_at INTEGER, PRIMARY KEY(user_id, code));
CREATE TABLE IF NOT EXISTS emoji_saved(
  user_id INTEGER, code INTEGER, kind TEXT, PRIMARY KEY(user_id, code, kind));
CREATE TABLE IF NOT EXISTS custom_emojis(
  user_id INTEGER, code INTEGER, emoji_id TEXT, PRIMARY KEY(user_id, code));
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS design_text(user_id INTEGER PRIMARY KEY, text TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS points(
  user_id INTEGER PRIMARY KEY, points INTEGER DEFAULT 0, updated_at INTEGER);
CREATE TABLE IF NOT EXISTS spins(
  user_id INTEGER, day TEXT, reward INTEGER, at INTEGER, PRIMARY KEY(user_id, day));
CREATE TABLE IF NOT EXISTS bans(
  user_id INTEGER PRIMARY KEY, reason TEXT, at INTEGER);
CREATE TABLE IF NOT EXISTS texts(
  key TEXT PRIMARY KEY, value TEXT);
"""


class DB:
    def __init__(self, path: str):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.path = path
        self.lock = threading.Lock()
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock, self.conn:
            self.conn.executescript(SCHEMA)

    # users -------------------------------------------------------------
    def ensure_user(self, user_id: int, username: str | None, lang: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO users(user_id,username,lang,created_at) VALUES(?,?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET username=excluded.username, lang=excluded.lang",
                (user_id, username, lang, int(time.time())))

    def welcomed(self, user_id: int) -> bool:
        with self.lock:
            row = self.conn.execute("SELECT welcomed FROM users WHERE user_id=?", (user_id,)).fetchone()
        return bool(row and row["welcomed"])

    def set_welcomed(self, user_id: int) -> None:
        with self.lock, self.conn:
            self.conn.execute("UPDATE users SET welcomed=1 WHERE user_id=?", (user_id,))

    def user_lang(self, user_id: int) -> str:
        with self.lock:
            row = self.conn.execute("SELECT lang FROM users WHERE user_id=?", (user_id,)).fetchone()
        return row["lang"] if row else "ar"

    def set_lang(self, user_id: int, lang: str) -> None:
        with self.lock, self.conn:
            self.conn.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, user_id))

    # generations -------------------------------------------------------
    def add_generation(self, user_id, kind, prompt, style, size, file_id=None, url=None) -> int:
        with self.lock, self.conn:
            cur = self.conn.execute(
                "INSERT INTO generations(user_id,kind,prompt,style,size,file_id,url,created_at)"
                " VALUES(?,?,?,?,?,?,?,?)",
                (user_id, kind, prompt, style, size, file_id, url, int(time.time())))
            return cur.lastrowid

    def today_count(self, user_id: int) -> int:
        start = int(time.mktime(date.today().timetuple()))
        with self.lock:
            row = self.conn.execute(
                "SELECT COUNT(*) c FROM generations WHERE user_id=? AND created_at>=?",
                (user_id, start)).fetchone()
        return row["c"]

    def reset_today(self, user_id: int) -> None:
        start = int(time.mktime(date.today().timetuple()))
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM generations WHERE user_id=? AND created_at>=?", (user_id, start))

    def list_generations(self, user_id: int, kind_filter: str = "recent", limit: int = 10):
        where = {"recent": "", "favorite": "AND favorite=1", "saved": "AND saved=1"}[kind_filter]
        with self.lock:
            return self.conn.execute(
                f"SELECT * FROM generations WHERE user_id=? {where} ORDER BY id DESC LIMIT ?",
                (user_id, limit)).fetchall()

    def get_generation(self, gen_id: int):
        with self.lock:
            return self.conn.execute("SELECT * FROM generations WHERE id=?", (gen_id,)).fetchone()

    def delete_generation(self, gen_id: int, user_id: int) -> bool:
        with self.lock, self.conn:
            cur = self.conn.execute("DELETE FROM generations WHERE id=? AND user_id=?", (gen_id, user_id))
            return cur.rowcount > 0

    def toggle_flag(self, gen_id: int, user_id: int, flag: str) -> bool | None:
        assert flag in ("favorite", "saved")
        with self.lock, self.conn:
            row = self.conn.execute(
                f"SELECT {flag} v FROM generations WHERE id=? AND user_id=?", (gen_id, user_id)).fetchone()
            if row is None:
                return None
            new = 0 if row["v"] else 1
            self.conn.execute(f"UPDATE generations SET {flag}=? WHERE id=?", (new, gen_id))
            return bool(new)

    # emojis ------------------------------------------------------------
    def record_emoji_use(self, user_id: int, code: int) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO emoji_usage(user_id,code,used_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id,code) DO UPDATE SET used_at=excluded.used_at",
                (user_id, code, int(time.time())))

    def recent_emojis(self, user_id: int, limit: int = 16) -> list[int]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT code FROM emoji_usage WHERE user_id=? ORDER BY used_at DESC LIMIT ?",
                (user_id, limit)).fetchall()
        return [r["code"] for r in rows]

    def toggle_emoji_saved(self, user_id: int, code: int, kind: str) -> bool:
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT 1 FROM emoji_saved WHERE user_id=? AND code=? AND kind=?",
                (user_id, code, kind)).fetchone()
            if row:
                self.conn.execute("DELETE FROM emoji_saved WHERE user_id=? AND code=? AND kind=?",
                                  (user_id, code, kind))
                return False
            self.conn.execute("INSERT INTO emoji_saved VALUES(?,?,?)", (user_id, code, kind))
            return True

    def saved_emojis(self, user_id: int, kind: str) -> list[int]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT code FROM emoji_saved WHERE user_id=? AND kind=? ORDER BY code",
                (user_id, kind)).fetchall()
        return [r["code"] for r in rows]

    def add_custom_emoji(self, user_id: int, emoji_id: str) -> int:
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT COALESCE(MAX(code),99) m FROM custom_emojis WHERE user_id=?", (user_id,)).fetchone()
            code = max(100, row["m"] + 1)
            self.conn.execute("INSERT INTO custom_emojis VALUES(?,?,?)", (user_id, code, emoji_id))
            return code

    def custom_emojis(self, user_id: int) -> dict[int, str]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT code,emoji_id FROM custom_emojis WHERE user_id=?", (user_id,)).fetchall()
        return {r["code"]: r["emoji_id"] for r in rows}

    def append_design_text(self, user_id: int, snippet: str) -> str:
        with self.lock, self.conn:
            row = self.conn.execute("SELECT text FROM design_text WHERE user_id=?", (user_id,)).fetchone()
            text = ((row["text"] if row else "") + " " + snippet).strip()
            self.conn.execute(
                "INSERT INTO design_text VALUES(?,?) ON CONFLICT(user_id) DO UPDATE SET text=excluded.text",
                (user_id, text))
            return text

    # settings / stats --------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self.lock:
            row = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value))

    def paused(self) -> bool:
        return self.get_setting("paused", "0") == "1"

    def stats(self) -> dict:
        start = int(time.mktime(date.today().timetuple()))
        with self.lock:
            users = self.conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
            today = self.conn.execute(
                "SELECT COUNT(*) c FROM generations WHERE created_at>=?", (start,)).fetchone()["c"]
            total = self.conn.execute("SELECT COUNT(*) c FROM generations").fetchone()["c"]
        return {"users": users, "today": today, "total": total}

    def all_user_ids(self) -> list[int]:
        with self.lock:
            return [r["user_id"] for r in self.conn.execute("SELECT user_id FROM users").fetchall()]

    def backup(self, backup_dir: str, keep: int = 20) -> str:
        os.makedirs(backup_dir, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        dest = os.path.join(backup_dir, f"bot-{stamp}.db")
        with self.lock:
            self.conn.commit()
            shutil.copyfile(self.path, dest)
        files = sorted(f for f in os.listdir(backup_dir) if f.endswith(".db"))
        for old in files[:-keep]:
            os.remove(os.path.join(backup_dir, old))
        return dest

    # panel data ---------------------------------------------------------
    def add_point(self, user_id: int, n: int = 1) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT INTO points(user_id,points,updated_at) VALUES(?,?,?) "
                "ON CONFLICT(user_id) DO UPDATE SET points=points+excluded.points, updated_at=excluded.updated_at",
                (user_id, n, int(time.time())))

    def points_of(self, user_id: int) -> int:
        with self.lock:
            row = self.conn.execute("SELECT points FROM points WHERE user_id=?", (user_id,)).fetchone()
        return int(row["points"]) if row else 0

    def top_points(self, days: int = 0, limit: int = 10):
        sql = ("SELECT p.user_id, p.points, u.username FROM points p "
               "LEFT JOIN users u ON u.user_id=p.user_id")
        args = ()
        if days:
            sql += " WHERE p.updated_at>=?"
            args = (int(time.time()) - days * 86400,)
        sql += " ORDER BY p.points DESC LIMIT ?"
        with self.lock:
            return self.conn.execute(sql, args + (limit,)).fetchall()

    def spin_today(self, user_id: int):
        day = date.today().isoformat()
        with self.lock:
            return self.conn.execute("SELECT reward FROM spins WHERE user_id=? AND day=?",
                                     (user_id, day)).fetchone()

    def add_spin(self, user_id: int, reward: int) -> None:
        day = date.today().isoformat()
        with self.lock, self.conn:
            self.conn.execute("INSERT OR REPLACE INTO spins(user_id,day,reward,at) VALUES(?,?,?,?)",
                              (user_id, day, reward, int(time.time())))

    def ban(self, user_id: int, reason: str = "") -> None:
        with self.lock, self.conn:
            self.conn.execute("INSERT OR REPLACE INTO bans(user_id,reason,at) VALUES(?,?,?)",
                              (user_id, reason, int(time.time())))

    def unban(self, user_id: int) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM bans WHERE user_id=?", (user_id,))

    def is_banned(self, user_id: int) -> bool:
        with self.lock:
            return self.conn.execute("SELECT 1 FROM bans WHERE user_id=?", (user_id,)).fetchone() is not None

    def bans(self):
        with self.lock:
            return self.conn.execute("SELECT user_id, reason, at FROM bans ORDER BY at DESC LIMIT 20").fetchall()

    def text(self, key: str, default: str = "") -> str:
        with self.lock:
            row = self.conn.execute("SELECT value FROM texts WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_text(self, key: str, value: str) -> None:
        with self.lock, self.conn:
            self.conn.execute("INSERT OR REPLACE INTO texts(key,value) VALUES(?,?)", (key, value))

    def counts(self) -> dict:
        start = int(time.mktime(date.today().timetuple()))
        with self.lock:
            users = self.conn.execute("SELECT COUNT(*) c FROM users").fetchone()["c"]
            imgs = self.conn.execute("SELECT COUNT(*) c FROM generations WHERE kind='image'").fetchone()["c"]
            logos = self.conn.execute("SELECT COUNT(*) c FROM generations WHERE kind='logo'").fetchone()["c"]
            today = self.conn.execute("SELECT COUNT(*) c FROM generations WHERE created_at>=?", (start,)).fetchone()["c"]
            total = self.conn.execute("SELECT COUNT(*) c FROM generations").fetchone()["c"]
            banned = self.conn.execute("SELECT COUNT(*) c FROM bans").fetchone()["c"]
        return {"users": users, "images": imgs, "logos": logos, "today": today,
                "total": total, "banned": banned}

    def recent_generations(self, limit: int = 10):
        with self.lock:
            return self.conn.execute(
                "SELECT g.*, u.username FROM generations g LEFT JOIN users u ON u.user_id=g.user_id "
                "ORDER BY g.id DESC LIMIT ?", (limit,)).fetchall()

    def recent_users(self, limit: int = 10):
        with self.lock:
            return self.conn.execute(
                "SELECT user_id, username, lang, welcomed FROM users ORDER BY created_at DESC LIMIT ?",
                (limit,)).fetchall()
