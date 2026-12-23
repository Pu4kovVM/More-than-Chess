# -*- coding: utf-8 -*-
"""Ability system for More than Chess.

Data-driven ability definitions and game/turn integration.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
import random

from chess_logic import Board, Piece, WHITE, BLACK, opposite


@dataclass
class Ability:
    id: str
    name: str
    description: str
    requiredPieceType: str | None
    effectType: str
    effectParams: dict[str, Any]

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "requiredPieceType": self.requiredPieceType,
            "effectType": self.effectType,
            "effectParams": dict(self.effectParams),
        }


@dataclass
class AbilityInstance:
    ability_id: str

    def to_dict(self) -> dict:
        return {"ability_id": self.ability_id}


ABILITY_DEFINITIONS: list[dict[str, Any]] = [
    # Базовые/уже реализованные
    {"id": "accelerate_opponent_timer", "name": "Ускорь таймер оппонента x2", "description": "Таймер оппонента течёт в 2 раза быстрее во время его следующего хода.", "requiredPieceType": None, "effectType": "timer_speed_modifier", "effectParams": {"multiplier": 2.0, "turns": 1}},
    {"id": "bishop_boomerang", "name": "Ход слоном с возвратом", "description": "Слон атакует по диагонали: может съесть фигуру, но возвращается на исходную клетку.", "requiredPieceType": "B", "effectType": "bishop_boomerang_capture", "effectParams": {"return_to_source": True}},
    {"id": "skip_opponent_turn", "name": "Пропусти ход оппонента", "description": "Оппонент пропускает свой следующий ход.", "requiredPieceType": None, "effectType": "skip_turn", "effectParams": {"turns": 1}},
    {"id": "remote_capture", "name": "Съешь фигуру на расстоянии", "description": "Убери любую фигуру оппонента с доски, кроме короля и ферзя.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K", "Q"]}},
    {"id": "instant_promote_pawn", "name": "Мгновенное превращение пешки", "description": "Пешка мгновенно превращается в ферзя без достижения последней линии.", "requiredPieceType": "P", "effectType": "promote_pawn", "effectParams": {"promote_to": "Q"}},
    {"id": "freeze_piece", "name": "Заморозь фигуру", "description": "Одна фигура оппонента не может ходить 1 ход.", "requiredPieceType": None, "effectType": "freeze_piece", "effectParams": {"turns": 1}},
    {"id": "double_knight_move", "name": "Двойной ход конём", "description": "Конь делает два хода подряд в этом ходу.", "requiredPieceType": "N", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "N"}},
    {"id": "king_shield", "name": "Щит короля", "description": "Король неуязвим 1 ход (нельзя объявить шах).", "requiredPieceType": "K", "effectType": "king_shield", "effectParams": {"turns": 1}},
    {"id": "swap_positions", "name": "Обмен позиций", "description": "Поменяй местами две свои фигуры.", "requiredPieceType": None, "effectType": "swap_own_pieces", "effectParams": {"count": 2}},
    {"id": "steal_ability", "name": "Кража способности", "description": "Укради одну случайную способность оппонента.", "requiredPieceType": None, "effectType": "steal_ability", "effectParams": {"count": 1}},
    {"id": "remove_enemy_pawn", "name": "Убрать пешку", "description": "Убери одну пешку оппонента с доски.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K"], "only": ["P"]}},
    {"id": "promote_to_knight", "name": "Превращение в коня", "description": "Преврати свою пешку в коня мгновенно.", "requiredPieceType": "P", "effectType": "promote_pawn", "effectParams": {"promote_to": "N"}},
    {"id": "double_rook_move", "name": "Двойной ход ладьёй", "description": "Ладья делает два хода подряд в этом ходу.", "requiredPieceType": "R", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "R"}},
    {"id": "time_boost_self", "name": "Прибавь себе время", "description": "Добавь себе 30 секунд на таймер.", "requiredPieceType": None, "effectType": "add_time_self", "effectParams": {"seconds": 30}},

    # Вариации таймера
    {"id": "accelerate_opponent_timer_3x", "name": "Ускорь таймер оппонента x3", "description": "Таймер оппонента течёт в 3 раза быстрее во время его следующего хода.", "requiredPieceType": None, "effectType": "timer_speed_modifier", "effectParams": {"multiplier": 3.0, "turns": 1}},
    {"id": "slow_opponent_timer", "name": "Замедление таймера", "description": "Таймер оппонента течёт в 2 раза медленнее во время его следующего хода.", "requiredPieceType": None, "effectType": "timer_speed_modifier", "effectParams": {"multiplier": 0.5, "turns": 1}},
    {"id": "time_boost_10", "name": "+10 секунд", "description": "Добавь себе 10 секунд на таймер.", "requiredPieceType": None, "effectType": "add_time_self", "effectParams": {"seconds": 10}},
    {"id": "time_boost_20", "name": "+20 секунд", "description": "Добавь себе 20 секунд на таймер.", "requiredPieceType": None, "effectType": "add_time_self", "effectParams": {"seconds": 20}},
    {"id": "time_boost_45", "name": "+45 секунд", "description": "Добавь себе 45 секунд на таймер.", "requiredPieceType": None, "effectType": "add_time_self", "effectParams": {"seconds": 45}},

    # Превращения пешки
    {"id": "promote_to_rook", "name": "Превращение в ладью", "description": "Преврати свою пешку в ладью мгновенно.", "requiredPieceType": "P", "effectType": "promote_pawn", "effectParams": {"promote_to": "R"}},
    {"id": "promote_to_bishop", "name": "Превращение в слона", "description": "Преврати свою пешку в слона мгновенно.", "requiredPieceType": "P", "effectType": "promote_pawn", "effectParams": {"promote_to": "B"}},
    {"id": "promote_to_queen_fast", "name": "Ферзь из пешки", "description": "Выбери свою пешку и мгновенно преврати её в ферзя.", "requiredPieceType": "P", "effectType": "promote_pawn", "effectParams": {"promote_to": "Q"}},

    # Удаление фигур (без ферзя для дистанционного/точечного съедения)
    {"id": "remove_enemy_knight", "name": "Убрать коня", "description": "Убери одного коня оппонента с доски.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K"], "only": ["N"]}},
    {"id": "remove_enemy_bishop", "name": "Убрать слона", "description": "Убери одного слона оппонента с доски.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K"], "only": ["B"]}},
    {"id": "remove_enemy_rook", "name": "Убрать ладью", "description": "Убери одну ладью оппонента с доски.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K"], "only": ["R"]}},
    {"id": "remove_enemy_pawn_2", "name": "Снайпер по пешке", "description": "Сними с доски одну пешку оппонента (кроме короля недопустимо).", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K"], "only": ["P"]}},
    {"id": "remote_capture_minor", "name": "Точный удар", "description": "Убери лёгкую фигуру оппонента (коня или слона) на расстоянии.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K", "Q", "R", "P"], "only": ["N", "B"]}},
    {"id": "remote_capture_non_queen", "name": "Дистанционное удаление", "description": "Убери любую фигуру оппонента, кроме короля и ферзя.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K", "Q"]}},

    # Заморозка/щит/контроль
    {"id": "freeze_piece_2", "name": "Ледяная ловушка", "description": "Заморозь одну фигуру оппонента на 1 ход.", "requiredPieceType": None, "effectType": "freeze_piece", "effectParams": {"turns": 1}},
    {"id": "freeze_knight", "name": "Стоп, конь!", "description": "Заморозь фигуру оппонента на 1 ход (выбери цель на доске).", "requiredPieceType": None, "effectType": "freeze_piece", "effectParams": {"turns": 1}},
    {"id": "king_shield_2", "name": "Королевский щит", "description": "Король получает защиту на 1 ход: ему нельзя объявить шах.", "requiredPieceType": "K", "effectType": "king_shield", "effectParams": {"turns": 1}},
    {"id": "skip_opponent_turn_2", "name": "Потеря темпа", "description": "Оппонент пропускает свой следующий ход.", "requiredPieceType": None, "effectType": "skip_turn", "effectParams": {"turns": 1}},

    # Двойные ходы фигур
    {"id": "double_bishop_move", "name": "Двойной ход слоном", "description": "Слон делает два хода подряд в этом ходу.", "requiredPieceType": "B", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "B"}},
    {"id": "double_queen_move", "name": "Двойной ход ферзём", "description": "Ферзь делает два хода подряд в этом ходу.", "requiredPieceType": "Q", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "Q"}},
    {"id": "double_pawn_move", "name": "Рывок пешки", "description": "Пешка делает два хода подряд в этом ходу (по обычным правилам).", "requiredPieceType": "P", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "P"}},
    {"id": "double_king_move", "name": "Манёвр короля", "description": "Король делает два хода подряд в этом ходу (по обычным правилам).", "requiredPieceType": "K", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "K"}},
    {"id": "double_knight_move_2", "name": "Конь-спринтер", "description": "Конь делает два хода подряд в этом ходу.", "requiredPieceType": "N", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "N"}},
    {"id": "double_rook_move_2", "name": "Ладья-экспресс", "description": "Ладья делает два хода подряд в этом ходу.", "requiredPieceType": "R", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "R"}},

    # Обмен/кража
    {"id": "swap_positions_2", "name": "Рокировка души", "description": "Поменяй местами две свои фигуры на доске.", "requiredPieceType": None, "effectType": "swap_own_pieces", "effectParams": {"count": 2}},
    {"id": "swap_positions_3", "name": "Перестановка", "description": "Выбери две свои фигуры и поменяй их местами.", "requiredPieceType": None, "effectType": "swap_own_pieces", "effectParams": {"count": 2}},
    {"id": "steal_ability_2", "name": "Воришка", "description": "Укради одну случайную способность у оппонента.", "requiredPieceType": None, "effectType": "steal_ability", "effectParams": {"count": 1}},

    # Комбинированные/тематические из документа (через существующие эффекты)
    {"id": "tempo_freeze", "name": "Заморозка времени", "description": "Заморозь выбранную фигуру оппонента на 1 ход, чтобы выиграть темп.", "requiredPieceType": None, "effectType": "freeze_piece", "effectParams": {"turns": 1}},
    {"id": "remove_pawn_pressure", "name": "Сломай пешечную цепь", "description": "Убери пешку оппонента на расстоянии, чтобы ослабить его структуру.", "requiredPieceType": None, "effectType": "remove_enemy_piece", "effectParams": {"exclude": ["K"], "only": ["P"]}},
    {"id": "bishop_sniper_return", "name": "Слон-невидимка", "description": "Слон может атаковать по диагонали и вернуться на исходное поле.", "requiredPieceType": "B", "effectType": "bishop_boomerang_capture", "effectParams": {"return_to_source": True}},
    {"id": "time_pressure", "name": "Тайм-прессинг", "description": "Ускорь таймер оппонента x2 на его следующий ход.", "requiredPieceType": None, "effectType": "timer_speed_modifier", "effectParams": {"multiplier": 2.0, "turns": 1}},
    {"id": "emergency_shield", "name": "Аварийный щит", "description": "Активируй защиту короля на 1 ход.", "requiredPieceType": "K", "effectType": "king_shield", "effectParams": {"turns": 1}},
    {"id": "quick_castle_like", "name": "Перегруппировка", "description": "Поменяй местами две свои фигуры для быстрой перегруппировки.", "requiredPieceType": None, "effectType": "swap_own_pieces", "effectParams": {"count": 2}},
    {"id": "knight_dash", "name": "Коневой рывок", "description": "Сделай два хода подряд одним конём.", "requiredPieceType": "N", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "N"}},
    {"id": "rook_march", "name": "Марш ладьи", "description": "Сделай два хода подряд одной ладьёй.", "requiredPieceType": "R", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "R"}},
    {"id": "queen_burst", "name": "Рывок ферзя", "description": "Сделай два хода подряд ферзём.", "requiredPieceType": "Q", "effectType": "double_piece_move", "effectParams": {"moves": 2, "pieceType": "Q"}},
]


def build_ability_pool() -> dict[str, Ability]:
    return {d["id"]: Ability(**d) for d in ABILITY_DEFINITIONS}


ABILITY_POOL = build_ability_pool()
ABILITY_IDS = list(ABILITY_POOL.keys())


class AbilityManager:
    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.pool_ids: list[str] = ABILITY_IDS[:]
        self.rng.shuffle(self.pool_ids)

    def _draw_id(self, exclude: set[str] | None = None) -> str | None:
        exclude = exclude or set()
        for i, aid in enumerate(self.pool_ids):
            if aid not in exclude:
                return self.pool_ids.pop(i)
        refill = ABILITY_IDS[:]
        self.rng.shuffle(refill)
        self.pool_ids.extend(refill)
        for i, aid in enumerate(self.pool_ids):
            if aid not in exclude:
                return self.pool_ids.pop(i)
        return self.pool_ids.pop() if self.pool_ids else None

    def deal_hand(self, hand_size: int = 3, exclude: set[str] | None = None) -> list[AbilityInstance]:
        exclude = exclude or set()
        hand: list[AbilityInstance] = []
        for _ in range(hand_size):
            aid = self._draw_id(exclude=exclude | {x.ability_id for x in hand})
            if aid:
                hand.append(AbilityInstance(ability_id=aid))
        return hand

    def replace_in_hand(self, hand: list[AbilityInstance], used_index: int) -> AbilityInstance | None:
        if not (0 <= used_index < len(hand)):
            raise IndexError("Invalid ability index")
        exclude = {a.ability_id for i, a in enumerate(hand) if i != used_index}
        new_id = self._draw_id(exclude=exclude)
        if not new_id:
            return None
        new_inst = AbilityInstance(ability_id=new_id)
        hand[used_index] = new_inst
        return new_inst

    def reset_ability(self, hand: list[AbilityInstance], index: int) -> AbilityInstance | None:
        return self.replace_in_hand(hand, index)


@dataclass
class GameState:
    board: Board = field(default_factory=Board.initial)
    white_time_sec: float = 600.0
    black_time_sec: float = 600.0
    active_color: str = WHITE
    white_hand: list[AbilityInstance] = field(default_factory=list)
    black_hand: list[AbilityInstance] = field(default_factory=list)
    reset_used_this_turn: bool = False
    ability_used_this_turn: bool = False
    selected_square: tuple[int, int] | None = None
    pending_ability: str | None = None
    pending_ability_source: tuple[int, int] | None = None
    skip_next_turn: dict[str, bool] = field(default_factory=lambda: {WHITE: False, BLACK: False})
    timer_speed_multiplier: dict[str, float] = field(default_factory=lambda: {WHITE: 1.0, BLACK: 1.0})
    timer_speed_turns_left: dict[str, int] = field(default_factory=lambda: {WHITE: 0, BLACK: 0})
    frozen_squares: dict[str, list[dict]] = field(default_factory=lambda: {WHITE: [], BLACK: []})  # keyed by affected color
    king_shield_turns_left: dict[str, int] = field(default_factory=lambda: {WHITE: 0, BLACK: 0})
    extra_moves_left: dict[str, int] = field(default_factory=lambda: {WHITE: 0, BLACK: 0})
    double_move_piece: dict[str, dict | None] = field(default_factory=lambda: {WHITE: None, BLACK: None})
    game_over: bool = False
    winner: str | None = None
    status_message: str = "White to move."
    turn_phase: str = "abilities"  # "abilities" (Phase 1) or "move" (Phase 2)
    pending_replacements: dict[str, list[int]] = field(default_factory=lambda: {WHITE: [], BLACK: []})
    used_ability_slot: dict[str, int | None] = field(default_factory=lambda: {WHITE: None, BLACK: None})
    reset_ability_slot: dict[str, int | None] = field(default_factory=lambda: {WHITE: None, BLACK: None})

    def hand_for(self, color: str) -> list[AbilityInstance]:
        return self.white_hand if color == WHITE else self.black_hand

    def time_for(self, color: str) -> float:
        return self.white_time_sec if color == WHITE else self.black_time_sec

    def set_time_for(self, color: str, value: float) -> None:
        if color == WHITE:
            self.white_time_sec = max(0.0, value)
        else:
            self.black_time_sec = max(0.0, value)

    def to_dict(self) -> dict:
        return {
            "board": self.board.to_dict(),
            "white_time_sec": self.white_time_sec,
            "black_time_sec": self.black_time_sec,
            "active_color": self.active_color,
            "white_hand": [a.to_dict() for a in self.white_hand],
            "black_hand": [a.to_dict() for a in self.black_hand],
            "reset_used_this_turn": self.reset_used_this_turn,
            "ability_used_this_turn": self.ability_used_this_turn,
            "skip_next_turn": dict(self.skip_next_turn),
            "timer_speed_multiplier": dict(self.timer_speed_multiplier),
            "timer_speed_turns_left": dict(self.timer_speed_turns_left),
            "frozen_squares": {k: list(v) for k, v in self.frozen_squares.items()},
            "king_shield_turns_left": dict(self.king_shield_turns_left),
            "extra_moves_left": dict(self.extra_moves_left),
            "double_move_piece": {k: (dict(v) if v else None) for k, v in self.double_move_piece.items()},
            "game_over": self.game_over,
            "winner": self.winner,
            "status_message": self.status_message,
            "turn_phase": self.turn_phase,
            "selected_square": (list(self.selected_square) if self.selected_square else None),
            "pending_ability": self.pending_ability,
            "pending_ability_source": (list(self.pending_ability_source) if self.pending_ability_source else None),
            "pending_replacements": {k: list(v) for k, v in self.pending_replacements.items()},
            "used_ability_slot": dict(self.used_ability_slot),
            "reset_ability_slot": dict(self.reset_ability_slot),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "GameState":
        gs = cls(board=Board.from_dict(data["board"]))
        gs.white_time_sec = float(data.get("white_time_sec", 600.0))
        gs.black_time_sec = float(data.get("black_time_sec", 600.0))
        gs.active_color = data.get("active_color", gs.board.turn)
        gs.white_hand = [AbilityInstance(**x) for x in data.get("white_hand", [])]
        gs.black_hand = [AbilityInstance(**x) for x in data.get("black_hand", [])]
        gs.reset_used_this_turn = bool(data.get("reset_used_this_turn", False))
        gs.ability_used_this_turn = bool(data.get("ability_used_this_turn", False))
        gs.skip_next_turn = {WHITE: bool(data.get("skip_next_turn", {}).get(WHITE, False)), BLACK: bool(data.get("skip_next_turn", {}).get(BLACK, False))}
        gs.timer_speed_multiplier = {WHITE: float(data.get("timer_speed_multiplier", {}).get(WHITE, 1.0)), BLACK: float(data.get("timer_speed_multiplier", {}).get(BLACK, 1.0))}
        gs.timer_speed_turns_left = {WHITE: int(data.get("timer_speed_turns_left", {}).get(WHITE, 0)), BLACK: int(data.get("timer_speed_turns_left", {}).get(BLACK, 0))}
        gs.frozen_squares = {WHITE: list(data.get("frozen_squares", {}).get(WHITE, [])), BLACK: list(data.get("frozen_squares", {}).get(BLACK, []))}
        gs.king_shield_turns_left = {WHITE: int(data.get("king_shield_turns_left", {}).get(WHITE, 0)), BLACK: int(data.get("king_shield_turns_left", {}).get(BLACK, 0))}
        gs.extra_moves_left = {WHITE: int(data.get("extra_moves_left", {}).get(WHITE, 0)), BLACK: int(data.get("extra_moves_left", {}).get(BLACK, 0))}
        dmp = data.get("double_move_piece", {})
        gs.double_move_piece = {WHITE: dmp.get(WHITE), BLACK: dmp.get(BLACK)}
        gs.game_over = bool(data.get("game_over", False))
        gs.winner = data.get("winner")
        gs.status_message = data.get("status_message", "")
        gs.turn_phase = data.get("turn_phase", "abilities")
        ss = data.get("selected_square")
        gs.selected_square = tuple(ss) if ss else None
        gs.pending_ability = data.get("pending_ability")
        pas = data.get("pending_ability_source")
        gs.pending_ability_source = tuple(pas) if pas else None
        pr = data.get("pending_replacements", {})
        gs.pending_replacements = {WHITE: list(pr.get(WHITE, [])), BLACK: list(pr.get(BLACK, []))}
        uas = data.get("used_ability_slot", {})
        ras = data.get("reset_ability_slot", {})
        gs.used_ability_slot = {WHITE: uas.get(WHITE), BLACK: uas.get(BLACK)}
        gs.reset_ability_slot = {WHITE: ras.get(WHITE), BLACK: ras.get(BLACK)}
        return gs


class AbilityEngine:
    def __init__(self, manager: AbilityManager | None = None) -> None:
        self.manager = manager or AbilityManager()

    def start_new_game(self) -> GameState:
        state = GameState()
        state.white_hand = self.manager.deal_hand(3)
        state.black_hand = self.manager.deal_hand(3, exclude={a.ability_id for a in state.white_hand})
        state.active_color = state.board.turn
        state.turn_phase = "abilities"
        state.status_message = "Phase 1: Abilities — White may use or reset one ability, or end phase."
        return state

    def can_use_ability(self, state: GameState, color: str, hand_index: int) -> tuple[bool, str]:
        if state.game_over:
            return False, "Game is over"
        if color != state.active_color:
            return False, "Not your turn"
        if state.turn_phase != "abilities":
            return False, "Abilities can only be used in Phase 1"
        if state.ability_used_this_turn:
            return False, "Ability already used this turn"
        if state.reset_used_this_turn:
            return False, "Reset already used this turn"
        if state.pending_ability is not None:
            return False, "Finish or cancel pending ability first"
        hand = state.hand_for(color)
        if not (0 <= hand_index < len(hand)):
            return False, "Invalid ability"
        if state.used_ability_slot.get(color) == hand_index or state.reset_ability_slot.get(color) == hand_index:
            return False, "This ability was already used/reset this turn"
        ability = ABILITY_POOL.get(hand[hand_index].ability_id)
        if not ability:
            return False, "Unknown ability"
        return self._ability_available(state, color, ability)

    def _ability_available(self, state: GameState, color: str, ability: Ability) -> tuple[bool, str]:
        board = state.board
        req = ability.requiredPieceType
        if req and not any(p.kind == req and p.color == color for _, p in board.pieces(color)):
            names = {"B": "bishop", "P": "pawn", "N": "knight", "R": "rook", "Q": "queen", "K": "king"}
            return False, f"No {names.get(req, req)} available"
        et = ability.effectType
        if et == "remove_enemy_piece":
            opp = opposite(color)
            only = set(ability.effectParams.get("only", []))
            exclude = set(ability.effectParams.get("exclude", []))
            found = False
            for _, p in board.pieces(opp):
                if p.kind in exclude:
                    continue
                if only and p.kind not in only:
                    continue
                found = True
                break
            if not found:
                return False, "No valid enemy piece to target"
        if et == "swap_own_pieces":
            own = [(pos, p) for pos, p in board.pieces(color)]
            if len(own) < 2:
                return False, "Not enough own pieces to swap"
        if et == "steal_ability":
            opp = opposite(color)
            if not state.hand_for(opp):
                return False, "Opponent has no abilities to steal"
        if et == "freeze_piece":
            opp = opposite(color)
            if not any(p.kind != "K" for _, p in board.pieces(opp)):
                return False, "No enemy piece to freeze"
        return True, ""

    def begin_ability(self, state: GameState, color: str, hand_index: int) -> dict:
        ok, reason = self.can_use_ability(state, color, hand_index)
        if not ok:
            return {"ok": False, "error": reason}
        ability_id = state.hand_for(color)[hand_index].ability_id
        ability = ABILITY_POOL[ability_id]
        et = ability.effectType

        if et == "timer_speed_modifier":
            opp = opposite(color)
            mult = float(ability.effectParams.get("multiplier", 2.0))
            turns = int(ability.effectParams.get("turns", 1))
            state.timer_speed_multiplier[opp] = mult
            state.timer_speed_turns_left[opp] = max(state.timer_speed_turns_left[opp], turns)
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} sped up opponent timer x{int(mult) if mult.is_integer() else mult} for next turn. End phase or continue as allowed."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        if et == "skip_turn":
            opp = opposite(color)
            state.skip_next_turn[opp] = True
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} will skip opponent's next turn. End phase to continue."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        if et == "king_shield":
            turns = int(ability.effectParams.get("turns", 1))
            state.king_shield_turns_left[color] = max(state.king_shield_turns_left[color], turns)
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} activated king shield for 1 turn. End phase to continue."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        if et == "extra_turn":
            state.extra_moves_left[color] += int(ability.effectParams.get("turns", 1))
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} gained an extra move. End phase to continue."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        if et == "add_time_self":
            secs = float(ability.effectParams.get("seconds", 30))
            state.set_time_for(color, state.time_for(color) + secs)
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} gained {int(secs)} seconds. End phase to continue."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        if et == "steal_ability":
            opp = opposite(color)
            opp_hand = state.hand_for(opp)
            if not opp_hand:
                return {"ok": False, "error": "Opponent has no abilities to steal"}
            steal_idx = self.manager.rng.randrange(len(opp_hand))
            stolen = opp_hand.pop(steal_idx)
            hand = state.hand_for(color)
            hand[hand_index] = stolen
            replacement = self.manager._draw_id(exclude={a.ability_id for a in opp_hand} | {a.ability_id for a in hand})
            if replacement:
                opp_hand.insert(min(steal_idx, len(opp_hand)), AbilityInstance(replacement))
            state.ability_used_this_turn = True
            state.used_ability_slot[color] = hand_index
            state.pending_ability = None
            state.pending_ability_source = None
            state.status_message = f"{self._color_name(color)} stole an ability: {ABILITY_POOL[stolen.ability_id].name}. End phase to continue."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        # Targeted / multi-step abilities
        state.pending_ability = ability_id
        state.pending_ability_source = None
        prompts = {
            "bishop_boomerang_capture": "Select your bishop, then a target square to capture/visit (bishop returns).",
            "remove_enemy_piece": "Select an enemy piece to remove.",
            "promote_pawn": "Select one of your pawns to promote.",
            "freeze_piece": "Select an enemy piece to freeze for 1 turn.",
            "swap_own_pieces": "Select first own piece to swap.",
            "double_piece_move": "Select a piece to make the first of two moves.",
        }
        state.status_message = prompts.get(et, "Select target.")
        return {"ok": True, "applied": False, "pending": True, "message": state.status_message, "ability": ability.to_dict()}

    def cancel_pending_ability(self, state: GameState) -> None:
        state.pending_ability = None
        state.pending_ability_source = None
        state.status_message = f"{self._color_name(state.active_color)} to move."


    def handle_square_click_for_ability(self, state: GameState, row: int, col: int) -> dict:
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        ability_id = state.pending_ability
        if not ability_id:
            return {"ok": False, "error": "No pending ability"}
        color = state.active_color
        hand_index = next((i for i, a in enumerate(state.hand_for(color)) if a.ability_id == ability_id), None)
        if hand_index is None:
            self.cancel_pending_ability(state)
            return {"ok": False, "error": "Pending ability not found in hand"}
        ability = ABILITY_POOL[ability_id]
        et = ability.effectType

        if et == "remove_enemy_piece":
            return self._apply_remove_enemy_piece(state, color, hand_index, ability, row, col)
        if et == "promote_pawn":
            return self._apply_promote_pawn(state, color, hand_index, ability, row, col)
        if et == "bishop_boomerang_capture":
            return self._apply_bishop_boomerang(state, color, hand_index, row, col)
        if et == "freeze_piece":
            return self._apply_freeze_piece(state, color, hand_index, row, col)
        if et == "swap_own_pieces":
            return self._apply_swap_positions(state, color, hand_index, row, col)
        if et == "double_piece_move":
            return self._apply_double_piece_move(state, color, hand_index, ability, row, col)

        self.cancel_pending_ability(state)
        return {"ok": False, "error": "Unsupported pending ability"}

    def _apply_remove_enemy_piece(self, state: GameState, color: str, hand_index: int, ability: Ability, row: int, col: int) -> dict:
        board = state.board
        target = board.get(row, col)
        if target is None or target.color == color:
            return {"ok": False, "error": "Select an enemy piece"}
        exclude = set(ability.effectParams.get("exclude", []))
        only = set(ability.effectParams.get("only", []))
        if target.kind in exclude:
            if ability.id in ("remote_capture", "remote_capture_non_queen") and target.kind == "Q":
                return {"ok": False, "error": "Нельзя применить к ферзю"}
            if target.kind == "K":
                return {"ok": False, "error": "Нельзя применить к королю"}
            return {"ok": False, "error": "Cannot target this piece"}
        if only and target.kind not in only:
            return {"ok": False, "error": "Invalid target piece type"}
        board.set(row, col, None)
        self._clear_castling_if_rook(board, row, col, target)
        self._consume_ability(state, color, hand_index)
        state.status_message = f"{self._color_name(color)} removed an enemy piece."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _apply_promote_pawn(self, state: GameState, color: str, hand_index: int, ability: Ability, row: int, col: int) -> dict:
        board = state.board
        target = board.get(row, col)
        if target is None or target.color != color or target.kind != "P":
            return {"ok": False, "error": "Select one of your pawns"}
        promote_to = ability.effectParams.get("promote_to", "Q")
        board.set(row, col, Piece(color, promote_to))
        self._consume_ability(state, color, hand_index)
        state.status_message = f"{self._color_name(color)} promoted a pawn to {promote_to}."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _apply_freeze_piece(self, state: GameState, color: str, hand_index: int, row: int, col: int) -> dict:
        board = state.board
        target = board.get(row, col)
        opp = opposite(color)
        if target is None or target.color != opp:
            return {"ok": False, "error": "Select an enemy piece"}
        if target.kind == "K":
            return {"ok": False, "error": "Cannot freeze the king"}
        state.frozen_squares[opp].append({"pos": [row, col], "turns_left": 1})
        self._consume_ability(state, color, hand_index)
        state.status_message = f"{self._color_name(color)} froze an enemy piece for 1 turn."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _apply_swap_positions(self, state: GameState, color: str, hand_index: int, row: int, col: int) -> dict:
        board = state.board
        piece = board.get(row, col)
        if piece is None or piece.color != color:
            return {"ok": False, "error": "Select one of your pieces"}
        if state.pending_ability_source is None:
            state.pending_ability_source = (row, col)
            state.status_message = "Select second own piece to swap."
            return {"ok": True, "applied": False, "pending": True, "message": state.status_message}
        src = state.pending_ability_source
        if src == (row, col):
            state.pending_ability_source = None
            return {"ok": False, "error": "Select a different piece"}
        p1 = board.get(src[0], src[1])
        p2 = board.get(row, col)
        if p1 is None or p1.color != color or p2 is None or p2.color != color:
            state.pending_ability_source = None
            return {"ok": False, "error": "Both selected pieces must be yours"}
        board.set(src[0], src[1], p2)
        board.set(row, col, p1)
        self._consume_ability(state, color, hand_index)
        state.status_message = f"{self._color_name(color)} swapped two own pieces."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _apply_bishop_boomerang(self, state: GameState, color: str, hand_index: int, row: int, col: int) -> dict:
        board = state.board
        if state.pending_ability_source is None:
            piece = board.get(row, col)
            if piece is None or piece.color != color or piece.kind != "B":
                return {"ok": False, "error": "Select your bishop first"}
            state.pending_ability_source = (row, col)
            state.status_message = "Select target square for bishop boomerang."
            return {"ok": True, "applied": False, "pending": True, "message": state.status_message}

        src = state.pending_ability_source
        dst = (row, col)
        if dst == src:
            state.pending_ability_source = None
            return {"ok": False, "error": "Select a different target square"}
        piece = board.get(src[0], src[1])
        if piece is None or piece.color != color or piece.kind != "B":
            state.pending_ability_source = None
            return {"ok": False, "error": "Selected bishop is no longer available"}
        if not self._is_valid_bishop_boomerang(board, src, dst, color):
            return {"ok": False, "error": "Invalid bishop boomerang target"}

        target = board.get(dst[0], dst[1])
        if target is not None and target.color != color:
            board.set(dst[0], dst[1], None)
            self._clear_castling_if_rook(board, dst[0], dst[1], target)
        # bishop returns to source (no move)
        self._consume_ability(state, color, hand_index)
        state.status_message = f"{self._color_name(color)} used bishop boomerang."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _apply_double_piece_move(self, state: GameState, color: str, hand_index: int, ability: Ability, row: int, col: int) -> dict:
        """Starts a two-move sequence by selecting source then making a normal legal move; GUI handles via board move path."""
        # This ability is easier to model as: activate, then enforce that next two moves are by same piece type and same piece.
        # We mark mode and let GUI/engine execute moves with constraints.
        board = state.board
        piece = board.get(row, col)
        req = ability.effectParams.get("pieceType")
        if piece is None or piece.color != color or (req and piece.kind != req):
            return {"ok": False, "error": f"Select your {req or 'piece'}"}
        # select as normal source but set double-move mode
        state.pending_ability = None
        state.pending_ability_source = None
        state.selected_square = (row, col)
        state.double_move_piece[color] = {"pos": [row, col], "pieceType": req, "moves_left": int(ability.effectParams.get("moves", 2))}
        self._consume_ability(state, color, hand_index)
        state.turn_phase = "move"
        state.status_message = f"{self._color_name(color)} activated double move. Make {state.double_move_piece[color]['moves_left']} moves with that piece."
        return {"ok": True, "applied": True, "message": state.status_message, "double_move": True}

    def _is_valid_bishop_boomerang(self, board: Board, src: tuple[int, int], dst: tuple[int, int], color: str) -> bool:
        sr, sc = src
        dr, dc = dst
        if abs(dr - sr) != abs(dc - sc):
            return False
        step_r = 1 if dr > sr else -1
        step_c = 1 if dc > sc else -1
        r, c = sr + step_r, sc + step_c
        while (r, c) != (dr, dc):
            if board.get(r, c) is not None:
                return False
            r += step_r
            c += step_c
        dest_piece = board.get(dr, dc)
        if dest_piece is None:
            return True
        return dest_piece.color != color and dest_piece.kind != "K"

    def _clear_castling_if_rook(self, board: Board, row: int, col: int, target: Piece) -> None:
        if target.kind != "R":
            return
        if (row, col) == (7, 0):
            board.castling_rights["Q"] = False
        elif (row, col) == (7, 7):
            board.castling_rights["K"] = False
        elif (row, col) == (0, 0):
            board.castling_rights["q"] = False
        elif (row, col) == (0, 7):
            board.castling_rights["k"] = False

    def _consume_ability(self, state: GameState, color: str, hand_index: int) -> None:
        # Per spec: used/discarded ability is replaced only at end of turn (after Phase 2).
        state.ability_used_this_turn = True
        state.used_ability_slot[color] = hand_index
        if hand_index not in state.pending_replacements[color]:
            state.pending_replacements[color].append(hand_index)
        state.pending_ability = None
        state.pending_ability_source = None


    def reset_ability(self, state: GameState, color: str, hand_index: int) -> dict:
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        if color != state.active_color:
            return {"ok": False, "error": "Not your turn"}
        if state.turn_phase != "abilities":
            return {"ok": False, "error": "Reset is only available in Phase 1"}
        if state.reset_used_this_turn:
            return {"ok": False, "error": "Reset already used this turn"}
        if state.ability_used_this_turn:
            return {"ok": False, "error": "Ability already used this turn"}
        if state.pending_ability is not None:
            return {"ok": False, "error": "Finish or cancel pending ability first"}
        hand = state.hand_for(color)
        if not (0 <= hand_index < len(hand)):
            return {"ok": False, "error": "Invalid ability"}
        if state.used_ability_slot.get(color) == hand_index or state.reset_ability_slot.get(color) == hand_index:
            return {"ok": False, "error": "This ability was already used/reset this turn"}
        # Per spec: discard without effect now, replace at end of turn.
        state.reset_used_this_turn = True
        state.reset_ability_slot[color] = hand_index
        if hand_index not in state.pending_replacements[color]:
            state.pending_replacements[color].append(hand_index)
        state.status_message = f"{self._color_name(color)} discarded an ability (replacement at end of turn). End phase to continue."
        return {"ok": True, "message": state.status_message}

    def legal_moves_for_square(self, state: GameState, row: int, col: int) -> list:
        board = state.board
        piece = board.get(row, col)
        if piece is None or piece.color != state.active_color:
            return []
        dm = state.double_move_piece.get(state.active_color)
        if dm:
            src = tuple(dm.get("pos", []))
            if (row, col) != src:
                return []
        moves = board.legal_moves_from_square(row, col, state.active_color)
        # filter frozen source squares
        if self._is_frozen(state, state.active_color, row, col):
            return []
        # king shield: allow moves even if they leave king in check? Spec says "king invulnerable 1 turn (cannot declare check)"
        # Interpret as: own king cannot be checked; so filter out moves that capture own king? not possible. 
        # We'll also treat moves as legal even if they result in check for shielded side by bypassing check validation.
        if state.king_shield_turns_left.get(state.active_color, 0) > 0:
            # regenerate pseudo-legal moves (including ones that leave king in check)
            moves = self._pseudo_legal_moves_from(board, row, col, state.active_color)
        # But must not capture enemy king anyway (not in normal chess). Also exclude frozen target? no.
        # Also when opponent has king shield, attacking king/check is irrelevant.
        # Prevent capturing king just in case.
        moves = [m for m in moves if not (board.get(m.end[0], m.end[1]) and board.get(m.end[0], m.end[1]).kind == "K")]
        return moves

    def _pseudo_legal_moves_from(self, board: Board, row: int, col: int, color: str) -> list:
        # Use board internals carefully; copy logic from Board.legal_moves_from_square but without check filter.
        piece = board.get(row, col)
        if piece is None or piece.color != color:
            return []
        res = []
        for move in board._pseudo_moves_from(row, col):
            # skip moves that capture own piece already excluded; also ensure within bounds done
            # emulate legality except king-safety
            res.append(move)
        return res

    def _is_frozen(self, state: GameState, color: str, row: int, col: int) -> bool:
        for entry in state.frozen_squares.get(color, []):
            pos = entry.get("pos")
            if pos and tuple(pos) == (row, col) and int(entry.get("turns_left", 0)) > 0:
                return True
        return False

    def end_ability_phase(self, state: GameState) -> dict:
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        if state.turn_phase != "abilities":
            return {"ok": False, "error": "Not in ability phase"}
        if state.pending_ability:
            return {"ok": False, "error": "Finish or cancel pending ability first"}
        state.turn_phase = "move"
        state.status_message = f"Phase 2: Move — {self._color_name(state.active_color)} must move a piece."
        return {"ok": True, "message": state.status_message}

    def move_piece(self, state: GameState, start: tuple[int, int], end: tuple[int, int], promotion: str | None = "Q") -> dict:
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        if state.pending_ability:
            return {"ok": False, "error": "Finish or cancel pending ability first"}
        if state.turn_phase == "abilities" and not state.double_move_piece.get(state.active_color) and state.pending_ability is not None:
            return {"ok": False, "error": "Finish or cancel pending ability first"}
        if state.turn_phase == "abilities" and not state.double_move_piece.get(state.active_color):
            state.turn_phase = "move"
        board = state.board
        color = state.active_color
        piece = board.get(start[0], start[1])
        if piece is None or piece.color != color:
            return {"ok": False, "error": "Not your piece"}
        if self._is_frozen(state, color, start[0], start[1]):
            return {"ok": False, "error": "This piece is frozen"}

        dm = state.double_move_piece.get(color)
        if dm:
            dm_pos = tuple(dm.get("pos", []))
            if start != dm_pos:
                return {"ok": False, "error": "You must continue with the selected piece"}
            if piece.kind != dm.get("pieceType"):
                return {"ok": False, "error": "Wrong piece for double move"}

        legal = {(m.end, m.promotion) for m in self.legal_moves_for_square(state, start[0], start[1])}
        # match end ignoring promotion choice except for promotion moves
        matching = [m for m in self.legal_moves_for_square(state, start[0], start[1]) if m.end == end]
        if not matching:
            return {"ok": False, "error": "Illegal move"}

        # apply move (use board.move for normal path; but for shield we may have pseudo-legal move)
        # handle shield/pseudo case manually
        chosen = None
        if piece.kind == "P" and ((piece.color == WHITE and end[0] == 0) or (piece.color == BLACK and end[0] == 7)):
            promo = (promotion or "Q").upper()
            for m in matching:
                if m.promotion == promo:
                    chosen = m
                    break
            if chosen is None:
                chosen = matching[0]
        else:
            chosen = matching[0]

        # if move is not in strict legal moves but allowed due to shield, apply unchecked
        strict = [m for m in board.legal_moves_from_square(start[0], start[1], color) if m.end == end and m.promotion == chosen.promotion]
        if strict:
            board._apply_move_unchecked(strict[0])
            move = strict[0]
        else:
            # shield/pseudo-legal move; ensure basic validity
            board._apply_move_unchecked(chosen)
            move = chosen

        # handle double-move continuation
        if dm:
            dm["moves_left"] = int(dm.get("moves_left", 0)) - 1
            dm["pos"] = [end[0], end[1]]
            # if pawn promoted or piece disappeared somehow, stop
            moved_piece = board.get(end[0], end[1])
            if dm["moves_left"] > 0 and moved_piece and moved_piece.color == color and moved_piece.kind == dm.get("pieceType"):
                state.selected_square = (end[0], end[1])
                state.turn_phase = "move"
                state.status_message = f"{self._color_name(color)} must make {dm['moves_left']} more move(s) with the same piece."
                # keep turn same, do not finalize
                self._update_game_over(state)
                return {"ok": True, "move": move.to_uci(), "continue_turn": True}
            else:
                state.double_move_piece[color] = None

        # extra move grants another full move
        if state.extra_moves_left.get(color, 0) > 0 and not state.game_over:
            # consume one extra-move credit but only after a completed normal move; keep turn
            state.extra_moves_left[color] -= 1
            state.selected_square = None
            state.reset_used_this_turn = state.reset_used_this_turn  # unchanged
            # ability already used maybe; extra move is from ability effect, keep ability_used_this_turn as is
            # do not switch turn
            # clear per-move transient but keep turn-level flags? extra move is within same turn.
            state.status_message = f"{self._color_name(color)} has an extra move."
            self._update_game_over(state)
            return {"ok": True, "move": move.to_uci(), "continue_turn": True}

        self.finalize_turn(state)
        return {"ok": True, "move": move.to_uci(), "continue_turn": False}

    def finalize_turn(self, state: GameState) -> None:
        board = state.board
        ended_color = state.active_color

        # Replace used/reset abilities at end of turn (after Phase 2), per spec.
        self._apply_pending_replacements(state, ended_color)

        # Ended player's turn-based effects expire when their turn ends.
        if state.king_shield_turns_left.get(ended_color, 0) > 0:
            state.king_shield_turns_left[ended_color] -= 1
        if state.timer_speed_turns_left.get(ended_color, 0) > 0:
            state.timer_speed_turns_left[ended_color] -= 1
            if state.timer_speed_turns_left[ended_color] <= 0:
                state.timer_speed_multiplier[ended_color] = 1.0
        # Frozen pieces for the player who just moved are frozen for "1 turn" (their next turn).
        # Decrement at end of that player's turn so it blocks during that next turn only.
        self._decrement_frozen_for_color(state, ended_color)

        state.active_color = board.turn
        state.reset_used_this_turn = False
        state.ability_used_this_turn = False
        state.pending_ability = None
        state.pending_ability_source = None
        state.selected_square = None
        state.double_move_piece[ended_color] = None
        state.extra_moves_left[ended_color] = 0
        state.used_ability_slot[ended_color] = None
        state.reset_ability_slot[ended_color] = None
        state.turn_phase = "abilities"

        # If next player must skip their turn, bounce back.
        if state.skip_next_turn.get(state.active_color, False):
            skipped = state.active_color
            state.skip_next_turn[skipped] = False
            # consume skipped player's turn-based effects
            if state.timer_speed_turns_left.get(skipped, 0) > 0:
                state.timer_speed_turns_left[skipped] -= 1
                if state.timer_speed_turns_left[skipped] <= 0:
                    state.timer_speed_multiplier[skipped] = 1.0
            if state.king_shield_turns_left.get(skipped, 0) > 0:
                state.king_shield_turns_left[skipped] -= 1
            self._decrement_frozen_for_color(state, skipped)
            self._apply_pending_replacements(state, skipped)  # skipped turn still ends; no replacements expected but safe
            board.turn = opposite(board.turn)
            state.active_color = board.turn
            state.turn_phase = "abilities"
            state.status_message = f"{self._color_name(skipped)}'s turn was skipped. Phase 1: Abilities — {self._color_name(state.active_color)}."
        else:
            state.status_message = f"Phase 1: Abilities — {self._color_name(state.active_color)} may use/reset one ability or end phase."

        self._update_game_over(state)

    def _apply_pending_replacements(self, state: GameState, color: str) -> None:
        hand = state.hand_for(color)
        indices = sorted(set(state.pending_replacements.get(color, [])))
        for idx in indices:
            if 0 <= idx < len(hand):
                # replace this slot, avoid duplicates in hand
                exclude = {a.ability_id for i, a in enumerate(hand) if i != idx}
                new_id = self.manager._draw_id(exclude=exclude)
                if new_id:
                    hand[idx] = AbilityInstance(ability_id=new_id)
        state.pending_replacements[color] = []

    def _decrement_frozen_for_color(self, state: GameState, color: str) -> None:
        updated = []
        for entry in state.frozen_squares.get(color, []):
            left = int(entry.get("turns_left", 0)) - 1
            if left > 0:
                updated.append({"pos": entry.get("pos"), "turns_left": left})
        state.frozen_squares[color] = updated

    def _tick_frozen_for_color(self, state: GameState, color: str) -> None:
        # decrement when that color's turn is skipped/consumed
        self._decrement_frozen_for_color(state, color)

    def tick(self, state: GameState, seconds: float) -> None:
        if state.game_over:
            return
        if seconds <= 0:
            return
        color = state.active_color
        mult = state.timer_speed_multiplier.get(color, 1.0) if state.timer_speed_turns_left.get(color, 0) > 0 else 1.0
        state.set_time_for(color, state.time_for(color) - seconds * mult)
        self._update_game_over(state)

    def force_skip_turn(self, state: GameState, reason: str = "manual") -> dict:
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        ended_color = state.active_color
        # clear transient/turn-local action state
        state.pending_ability = None
        state.pending_ability_source = None
        state.selected_square = None
        state.double_move_piece[ended_color] = None
        state.extra_moves_left[ended_color] = 0
        # also clear any stale double-move state for safety
        for c in (WHITE, BLACK):
            if c != ended_color and state.double_move_piece.get(c):
                state.double_move_piece[c] = None
        # Emergency skip should always pass turn even if no move was made.
        if state.board.turn == ended_color:
            state.board.turn = opposite(ended_color)
            if ended_color == BLACK:
                state.board.fullmove_number += 1
        self.finalize_turn(state)
        state.status_message = f"Forced skip: {self._color_name(ended_color)}'s turn was reset. Phase 1: Abilities - {self._color_name(state.active_color)}."
        print(f"FORCED TURN SKIP by player {ended_color} at turn {state.board.fullmove_number} ({reason})")
        return {"ok": True, "message": state.status_message}

    def _update_game_over(self, state: GameState) -> None:
        board = state.board
        # king shield: if side to move is shielded, don't declare checkmate/stalemate as loss? but still can be stalemate.
        # We'll only block checkmate detection by treating in_check as false via shield in status; but board.is_checkmate uses board.in_check.
        # For minimal invasiveness, handle shield here.
        shielded = state.king_shield_turns_left.get(board.turn, 0) > 0
        result = board.game_result()
        if result == "white_wins" and not (shielded and board.turn == BLACK):
            state.game_over = True
            state.winner = WHITE
            state.status_message = "Checkmate. White wins."
        elif result == "black_wins" and not (shielded and board.turn == WHITE):
            state.game_over = True
            state.winner = BLACK
            state.status_message = "Checkmate. Black wins."
        elif result == "stalemate":
            # stalemate still a draw; shield doesn't force it
            state.game_over = True
            state.winner = None
            state.status_message = "Stalemate. Draw."
        else:
            if state.white_time_sec <= 0:
                state.game_over = True
                state.winner = BLACK
                state.status_message = "Time out. Black wins."
            elif state.black_time_sec <= 0:
                state.game_over = True
                state.winner = WHITE
                state.status_message = "Time out. White wins."

    @staticmethod
    def _color_name(color: str) -> str:
        return "White" if color == WHITE else "Black"
