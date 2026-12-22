# -*- coding: utf-8 -*-
"""SQLite repositories for More than Chess domain data."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from domain import UserProfile, MatchRecord, QueueEntry


def get_chess_db_path() -> str:
    for key in ("CHESS_DB_PATH", "GAME_DB_PATH", "MATCH_DB_PATH"):
        v = os.environ.get(key)
        if v:
            return v
    return "data/chess.db"


def _ensure_parent(path: str) -> None:
    d = os.path.dirname(os.path.abspath(path))
    if d and not os.path.exists(d):
        os.makedirs(d, exist_ok=True)


def init_chess_db(db_path: Optional[str] = None) -> str:
    path = db_path or get_chess_db_path()
    _ensure_parent(path)
    conn = sqlite3.connect(path, timeout=30)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS user_profiles (
                login TEXT PRIMARY KEY,
                display_name TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                rating INTEGER NOT NULL DEFAULT 1200,
                wins INTEGER NOT NULL DEFAULT 0,
                losses INTEGER NOT NULL DEFAULT 0,
                draws INTEGER NOT NULL DEFAULT 0,
                banned INTEGER NOT NULL DEFAULT 0,
                role TEXT NOT NULL DEFAULT 'user',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS matches (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                white_login TEXT NOT NULL,
                black_login TEXT NOT NULL,
                result TEXT NOT NULL DEFAULT '*',
                moves INTEGER NOT NULL DEFAULT 0,
                duration_sec INTEGER NOT NULL DEFAULT 0,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                state_json TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS matchmaking_queue (
                login TEXT PRIMARY KEY,
                rating INTEGER NOT NULL DEFAULT 1200,
                joined_at TEXT NOT NULL
            );
            """
        )
        conn.commit()
    finally:
        conn.close()
    return path


def _connect(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or get_chess_db_path()
    init_chess_db(path)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    return conn


class UserRepository:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or get_chess_db_path()
        init_chess_db(self.db_path)

    def get(self, login: str) -> Optional[UserProfile]:
        conn = _connect(self.db_path)
        try:
            row = conn.execute("SELECT * FROM user_profiles WHERE login = ?", (login,)).fetchone()
            if row is None:
                return None
            return UserProfile(
                login=row["login"],
                display_name=row["display_name"],
                bio=row["bio"],
                rating=row["rating"],
                wins=row["wins"],
                losses=row["losses"],
                draws=row["draws"],
                banned=bool(row["banned"]),
                role=row["role"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
            )
        finally:
            conn.close()

    def upsert(self, profile: UserProfile) -> UserProfile:
        profile.updated_at = datetime.now(timezone.utc).isoformat()
        conn = _connect(self.db_path)
        try:
            conn.execute(
                """
                INSERT INTO user_profiles (login, display_name, bio, rating, wins, losses, draws, banned, role, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(login) DO UPDATE SET
                    display_name=excluded.display_name,
                    bio=excluded.bio,
                    rating=excluded.rating,
                    wins=excluded.wins,
                    losses=excluded.losses,
                    draws=excluded.draws,
                    banned=excluded.banned,
                    role=excluded.role,
                    updated_at=excluded.updated_at
                """,
                (
                    profile.login,
                    profile.display_name,
                    profile.bio,
                    profile.rating,
                    profile.wins,
                    profile.losses,
                    profile.draws,
                    1 if profile.banned else 0,
                    profile.role,
                    profile.created_at,
                    profile.updated_at,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return profile

    def ensure(self, login: str) -> UserProfile:
        existing = self.get(login)
        if existing is not None:
            return existing
        profile = UserProfile(login=login, display_name=login)
        return self.upsert(profile)

    def search(self, query: str, limit: int = 20) -> List[UserProfile]:
        conn = _connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM user_profiles WHERE login LIKE ? OR display_name LIKE ? ORDER BY rating DESC LIMIT ?",
                (f"%{query}%", f"%{query}%", limit),
            ).fetchall()
            return [
                UserProfile(
                    login=r["login"],
                    display_name=r["display_name"],
                    bio=r["bio"],
                    rating=r["rating"],
                    wins=r["wins"],
                    losses=r["losses"],
                    draws=r["draws"],
                    banned=bool(r["banned"]),
                    role=r["role"],
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]
        finally:
            conn.close()

    def set_banned(self, login: str, banned: bool) -> bool:
        profile = self.get(login)
        if profile is None:
            return False
        profile.banned = banned
        self.upsert(profile)
        return True

    def record_result(self, login: str, result: str) -> Optional[UserProfile]:
        profile = self.get(login)
        if profile is None:
            return None
        if result == "win":
            profile.wins += 1
            profile.rating += 15
        elif result == "loss":
            profile.losses += 1
            profile.rating = max(100, profile.rating - 15)
        elif result == "draw":
            profile.draws += 1
        self.upsert(profile)
        return profile

    def leaderboard(self, limit: int = 10) -> List[UserProfile]:
        conn = _connect(self.db_path)
        try:
            rows = conn.execute(
                "SELECT * FROM user_profiles ORDER BY rating DESC, wins DESC LIMIT ?", (limit,)
            ).fetchall()
            return [
                UserProfile(
                    login=r["login"],
                    display_name=r["display_name"],
                    bio=r["bio"],
                    rating=r["rating"],
                    wins=r["wins"],
                    losses=r["losses"],
                    draws=r["draws"],
                    banned=bool(r["banned"]),
                    role=r["role"],
                    created_at=r["created_at"],
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]
        finally:
            conn.close()


class MatchRepository:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or get_chess_db_path()
        init_chess_db(self.db_path)

    def save(self, match: MatchRecord) -> MatchRecord:
        conn = _connect(self.db_path)
        try:
            cur = conn.execute(
                """
                INSERT INTO matches (white_login, black_login, result, moves, duration_sec, started_at, ended_at, state_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    match.white_login,
                    match.black_login,
                    match.result,
                    match.moves,
                    match.duration_sec,
                    match.started_at,
                    match.ended_at,
                    match.state_json,
                ),
            )
            conn.commit()
            match.id = int(cur.lastrowid)
        finally:
            conn.close()
        return match

    def history_for(self, login: str, limit: int = 20) -> List[MatchRecord]:
        conn = _connect(self.db_path)
        try:
            rows = conn.execute(
                """
                SELECT * FROM matches
                WHERE white_login = ? OR black_login = ?
                ORDER BY id DESC LIMIT ?
                """,
                (login, login, limit),
            ).fetchall()
            return [
                MatchRecord(
                    id=r["id"],
                    white_login=r["white_login"],
                    black_login=r["black_login"],
                    result=r["result"],
                    moves=r["moves"],
                    duration_sec=r["duration_sec"],
                    started_at=r["started_at"],
                    ended_at=r["ended_at"],
                    state_json=r["state_json"],
                )
                for r in rows
            ]
        finally:
            conn.close()

    def get(self, match_id: int) -> Optional[MatchRecord]:
        conn = _connect(self.db_path)
        try:
            r = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
            if r is None:
                return None
            return MatchRecord(
                id=r["id"],
                white_login=r["white_login"],
                black_login=r["black_login"],
                result=r["result"],
                moves=r["moves"],
                duration_sec=r["duration_sec"],
                started_at=r["started_at"],
                ended_at=r["ended_at"],
                state_json=r["state_json"],
            )
        finally:
            conn.close()


class MatchmakingQueueRepository:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or get_chess_db_path()
        init_chess_db(self.db_path)

    def join(self, entry: QueueEntry) -> None:
        conn = _connect(self.db_path)
        try:
            conn.execute(
                "INSERT OR REPLACE INTO matchmaking_queue (login, rating, joined_at) VALUES (?, ?, ?)",
                (entry.login, entry.rating, entry.joined_at),
            )
            conn.commit()
        finally:
            conn.close()

    def leave(self, login: str) -> bool:
        conn = _connect(self.db_path)
        try:
            cur = conn.execute("DELETE FROM matchmaking_queue WHERE login = ?", (login,))
            conn.commit()
            return cur.rowcount > 0
        finally:
            conn.close()

    def list_all(self) -> List[QueueEntry]:
        conn = _connect(self.db_path)
        try:
            rows = conn.execute("SELECT * FROM matchmaking_queue ORDER BY joined_at").fetchall()
            return [QueueEntry(login=r["login"], rating=r["rating"], joined_at=r["joined_at"]) for r in rows]
        finally:
            conn.close()

    def clear(self) -> None:
        conn = _connect(self.db_path)
        try:
            conn.execute("DELETE FROM matchmaking_queue")
            conn.commit()
        finally:
            conn.close()
