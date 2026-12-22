# -*- coding: utf-8 -*-
"""Domain entities for More than Chess (Python MVP)."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Dict, Optional


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class UserProfile:
    login: str
    display_name: str = ""
    bio: str = ""
    rating: int = 1200
    wins: int = 0
    losses: int = 0
    draws: int = 0
    banned: bool = False
    role: str = "user"  # user | moderator | admin
    created_at: str = field(default_factory=_now)
    updated_at: str = field(default_factory=_now)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class MatchRecord:
    id: Optional[int] = None
    white_login: str = ""
    black_login: str = ""
    result: str = "*"  # "1-0", "0-1", "1/2-1/2", "*"
    moves: int = 0
    duration_sec: int = 0
    started_at: str = field(default_factory=_now)
    ended_at: Optional[str] = None
    state_json: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class QueueEntry:
    login: str
    rating: int = 1200
    joined_at: str = field(default_factory=_now)


@dataclass
class AbilityConfig:
    ability_id: str
    name: str
    effect_type: str
    config: Dict[str, Any] = field(default_factory=dict)
