# -*- coding: utf-8 -*-
"""Application services for More than Chess (Python MVP)."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Optional

from domain import UserProfile, MatchRecord, QueueEntry
from repositories import UserRepository, MatchRepository, MatchmakingQueueRepository


class UserService:
    def __init__(self, repo: Optional[UserRepository] = None):
        self.repo = repo or UserRepository()

    def get_profile(self, login: str) -> Optional[UserProfile]:
        return self.repo.get(login)

    def ensure_profile(self, login: str) -> UserProfile:
        return self.repo.ensure(login)

    def update_profile(self, login: str, **fields: Any) -> Optional[UserProfile]:
        profile = self.repo.get(login)
        if profile is None:
            profile = UserProfile(login=login, display_name=login)
        for key, value in fields.items():
            if hasattr(profile, key):
                setattr(profile, key, value)
        return self.repo.upsert(profile)

    def search(self, query: str, limit: int = 20) -> List[UserProfile]:
        return self.repo.search(query, limit=limit)

    def ban(self, login: str, banned: bool = True) -> bool:
        return self.repo.set_banned(login, banned)

    def record_result(self, login: str, result: str) -> Optional[UserProfile]:
        return self.repo.record_result(login, result)

    def leaderboard(self, limit: int = 10) -> List[UserProfile]:
        return self.repo.leaderboard(limit=limit)


class MatchService:
    def __init__(self, repo: Optional[MatchRepository] = None, user_service: Optional[UserService] = None):
        self.repo = repo or MatchRepository()
        self.user_service = user_service or UserService()

    def finish_match(self, match: MatchRecord, result: str) -> MatchRecord:
        match.result = result
        import datetime as _dt
        match.ended_at = _dt.datetime.now(_dt.timezone.utc).isoformat()
        saved = self.repo.save(match)
        # update stats
        if result == "1-0":
            self.user_service.record_result(match.white_login, "win")
            self.user_service.record_result(match.black_login, "loss")
        elif result == "0-1":
            self.user_service.record_result(match.white_login, "loss")
            self.user_service.record_result(match.black_login, "win")
        elif result == "1/2-1/2":
            self.user_service.record_result(match.white_login, "draw")
            self.user_service.record_result(match.black_login, "draw")
        return saved

    def history(self, login: str, limit: int = 20) -> List[MatchRecord]:
        return self.repo.history_for(login, limit=limit)

    def get(self, match_id: int) -> Optional[MatchRecord]:
        return self.repo.get(match_id)


class MatchmakingService:
    def __init__(self, queue_repo: Optional[MatchmakingQueueRepository] = None, user_service: Optional[UserService] = None):
        self.queue_repo = queue_repo or MatchmakingQueueRepository()
        self.user_service = user_service or UserService()
        self._lock = threading.Lock()

    def join(self, login: str) -> QueueEntry:
        profile = self.user_service.ensure_profile(login)
        entry = QueueEntry(login=login, rating=profile.rating)
        self.queue_repo.join(entry)
        return entry

    def leave(self, login: str) -> bool:
        return self.queue_repo.leave(login)

    def status(self, login: str) -> Dict[str, Any]:
        entries = self.queue_repo.list_all()
        for e in entries:
            if e.login == login:
                return {"queued": True, "position": [x.login for x in entries].index(login) + 1, "size": len(entries)}
        return {"queued": False, "size": len(entries)}

    def try_match(self) -> Optional[tuple[QueueEntry, QueueEntry]]:
        with self._lock:
            entries = self.queue_repo.list_all()
            if len(entries) < 2:
                return None
            # simple: pair first two by closest rating
            best_pair = None
            best_diff = None
            for i in range(len(entries)):
                for j in range(i + 1, len(entries)):
                    diff = abs(entries[i].rating - entries[j].rating)
                    if best_diff is None or diff < best_diff:
                        best_diff = diff
                        best_pair = (entries[i], entries[j])
            if best_pair is None:
                return None
            a, b = best_pair
            self.queue_repo.leave(a.login)
            self.queue_repo.leave(b.login)
            return a, b


class TimerManager:
    def __init__(self):
        self._timers: Dict[str, threading.Timer] = {}
        self._lock = threading.Lock()

    def start(self, key: str, seconds: float, callback: Callable[[], None]) -> None:
        self.cancel(key)
        timer = threading.Timer(seconds, callback)
        timer.daemon = True
        with self._lock:
            self._timers[key] = timer
        timer.start()

    def cancel(self, key: str) -> bool:
        with self._lock:
            timer = self._timers.pop(key, None)
        if timer is not None:
            timer.cancel()
            return True
        return False

    def cancel_all(self) -> None:
        with self._lock:
            keys = list(self._timers.keys())
        for key in keys:
            self.cancel(key)
