# -*- coding: utf-8 -*-
"""Data-driven ability service (Python MVP)."""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List

from abilities import ABILITY_DEFINITIONS, ABILITY_POOL, Ability


class AbilityService:
    def __init__(self, config_path: str | None = None):
        self.config_path = config_path
        self.definitions = list(ABILITY_DEFINITIONS)

    def list_definitions(self) -> List[dict]:
        return list(self.definitions)

    def get(self, ability_id: str) -> Ability | None:
        return ABILITY_POOL.get(ability_id)

    def export_json(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.definitions, f, ensure_ascii=False, indent=2)

    def load_json(self, path: str) -> List[dict]:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            self.definitions = data
        return self.definitions

    def validate(self, config: Dict[str, Any]) -> bool:
        return isinstance(config, dict) and "id" in config and "name" in config
