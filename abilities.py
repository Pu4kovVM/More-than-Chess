"""Ability system for More than Chess.

Implements a small pool of abilities as specified in docs/requirements.md.
Each ability is applied as part of a player's turn.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
import random

from chess_logic import Board, Piece, WHITE, BLACK, opposite


@dataclass
class Ability:
    id: str
    name: str
    description: str

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description}


@dataclass
class AbilityInstance:
    ability_id: str

    def to_dict(self) -> dict:
        return {"ability_id": self.ability_id}


def build_ability_pool() -> dict[str, Ability]:
    abilities = [
        Ability(
            id="double_opponent_time",
            name="Удвойте время оппонента",
            description="Удваивает оставшееся время оппонента.",
        ),
        Ability(
            id="bishop_boomerang",
            name="Ход слоном с возвратом",
            description="Слон ходит и возвращается на исходную клетку (можно взять фигуру на пути).",
        ),
        Ability(
            id="skip_opponent_turn",
            name="Пропустить ход оппонента",
            description="Оппонент пропускает свой следующий ход.",
        ),
        Ability(
            id="remote_capture",
            name="Съесть фигуру на расстоянии",
            description="Убирает любую фигуру соперника (кроме короля).",
        ),
        Ability(
            id="instant_promote_pawn",
            name="Превратить пешку в ферзя мгновенно",
            description="Превращает выбранную свою пешку в ферзя.",
        ),
    ]
    return {a.id: a for a in abilities}


ABILITY_POOL = build_ability_pool()
ABILITY_IDS = list(ABILITY_POOL.keys())


class AbilityManager:
    def __init__(self, rng: random.Random | None = None) -> None:
        self.rng = rng or random.Random()
        self.pool_ids: list[str] = ABILITY_IDS[:]
        self.rng.shuffle(self.pool_ids)

    def _draw_id(self, exclude: set[str] | None = None) -> str | None:
        exclude = exclude or set()
        # Prefer ids not currently in hands
        for i, aid in enumerate(self.pool_ids):
            if aid not in exclude:
                return self.pool_ids.pop(i)
        # If exhausted/only duplicates, reshuffle full pool and draw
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
        """Reset (reroll) one ability in hand. Caller enforces once-per-turn limit."""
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
    game_over: bool = False
    winner: str | None = None
    status_message: str = "White to move."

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
            "game_over": self.game_over,
            "winner": self.winner,
            "status_message": self.status_message,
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
        gs.skip_next_turn = {WHITE: bool(data.get("skip_next_turn", {}).get(WHITE, False)),
                             BLACK: bool(data.get("skip_next_turn", {}).get(BLACK, False))}
        gs.game_over = bool(data.get("game_over", False))
        gs.winner = data.get("winner")
        gs.status_message = data.get("status_message", "")
        return gs


class AbilityEngine:
    def __init__(self, manager: AbilityManager | None = None) -> None:
        self.manager = manager or AbilityManager()

    def start_new_game(self) -> GameState:
        state = GameState()
        # Ensure hands don't overlap excessively by drawing sequentially from same manager
        state.white_hand = self.manager.deal_hand(3)
        state.black_hand = self.manager.deal_hand(3, exclude={a.ability_id for a in state.white_hand})
        state.active_color = state.board.turn
        state.status_message = "White to move."
        return state

    def can_use_ability(self, state: GameState, color: str, hand_index: int) -> tuple[bool, str]:
        if state.game_over:
            return False, "Game is over"
        if color != state.active_color:
            return False, "Not your turn"
        if state.ability_used_this_turn:
            return False, "Ability already used this turn"
        hand = state.hand_for(color)
        if not (0 <= hand_index < len(hand)):
            return False, "Invalid ability"
        ability = ABILITY_POOL.get(hand[hand_index].ability_id)
        if not ability:
            return False, "Unknown ability"
        ok, reason = self._ability_available(state, color, ability.id)
        return (ok, reason)

    def _ability_available(self, state: GameState, color: str, ability_id: str) -> tuple[bool, str]:
        board = state.board
        if ability_id == "bishop_boomerang":
            # Needs a bishop that has at least one legal capture move? Or any move that captures.
            # Simpler: require bishop exists; actual use will validate target.
            if not any(p.kind == "B" and p.color == color for _, p in board.pieces(color)):
                return False, "No bishop available"
            return True, ""
        if ability_id == "remote_capture":
            opp = opposite(color)
            if not any(p.kind != "K" and p.color == opp for _, p in board.pieces(opp)):
                return False, "No enemy piece to capture"
            return True, ""
        if ability_id == "instant_promote_pawn":
            if not any(p.kind == "P" and p.color == color for _, p in board.pieces(color)):
                return False, "No pawn to promote"
            return True, ""
        # double_opponent_time and skip_opponent_turn always available
        return True, ""

    def begin_ability(self, state: GameState, color: str, hand_index: int) -> dict:
        """Start ability use. Some abilities apply immediately; others enter pending-target mode."""
        ok, reason = self.can_use_ability(state, color, hand_index)
        if not ok:
            return {"ok": False, "error": reason}
        ability_id = state.hand_for(color)[hand_index].ability_id
        ability = ABILITY_POOL[ability_id]

        # Immediate abilities
        if ability_id == "double_opponent_time":
            opp = opposite(color)
            state.set_time_for(opp, state.time_for(opp) * 2)
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} doubled opponent time."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        if ability_id == "skip_opponent_turn":
            opp = opposite(color)
            state.skip_next_turn[opp] = True
            self._consume_ability(state, color, hand_index)
            state.status_message = f"{self._color_name(color)} will skip opponent's next turn."
            return {"ok": True, "applied": True, "message": state.status_message, "ability": ability.to_dict()}

        # Targeted abilities
        state.pending_ability = ability_id
        state.pending_ability_source = None
        prompts = {
            "bishop_boomerang": "Select your bishop, then a target square to capture/visit (bishop returns).",
            "remote_capture": "Select an enemy piece to remove (not king).",
            "instant_promote_pawn": "Select one of your pawns to promote to a queen.",
        }
        state.status_message = prompts.get(ability_id, "Select target.")
        return {"ok": True, "applied": False, "pending": True, "message": state.status_message, "ability": ability.to_dict()}

    def cancel_pending_ability(self, state: GameState) -> None:
        state.pending_ability = None
        state.pending_ability_source = None
        state.status_message = f"{self._color_name(state.active_color)} to move."

    def handle_square_click_for_ability(self, state: GameState, row: int, col: int) -> dict:
        """Handle board clicks while an ability is pending. Returns result dict."""
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        ability_id = state.pending_ability
        if not ability_id:
            return {"ok": False, "error": "No pending ability"}
        color = state.active_color
        hand_index = next((i for i, a in enumerate(state.hand_for(color)) if a.ability_id == ability_id), None)
        if hand_index is None:
            # Should not happen; clear pending.
            self.cancel_pending_ability(state)
            return {"ok": False, "error": "Pending ability not found in hand"}

        if ability_id == "remote_capture":
            return self._apply_remote_capture(state, color, hand_index, row, col)
        if ability_id == "instant_promote_pawn":
            return self._apply_instant_promote(state, color, hand_index, row, col)
        if ability_id == "bishop_boomerang":
            return self._apply_bishop_boomerang(state, color, hand_index, row, col)

        self.cancel_pending_ability(state)
        return {"ok": False, "error": "Unsupported pending ability"}

    def _apply_remote_capture(self, state: GameState, color: str, hand_index: int, row: int, col: int) -> dict:
        board = state.board
        target = board.get(row, col)
        if target is None:
            return {"ok": False, "error": "Select an enemy piece"}
        if target.color == color:
            return {"ok": False, "error": "Select an enemy piece"}
        if target.kind == "K":
            return {"ok": False, "error": "Cannot remove the king"}
        board.set(row, col, None)
        # Removing a rook can affect castling rights
        if target.kind == "R":
            if (row, col) == (7, 0):
                board.castling_rights["Q"] = False
            elif (row, col) == (7, 7):
                board.castling_rights["K"] = False
            elif (row, col) == (0, 0):
                board.castling_rights["q"] = False
            elif (row, col) == (0, 7):
                board.castling_rights["k"] = False
        self._consume_ability(state, color, hand_index)
        state.pending_ability = None
        state.status_message = f"{self._color_name(color)} removed an enemy piece."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _apply_instant_promote(self, state: GameState, color: str, hand_index: int, row: int, col: int) -> dict:
        board = state.board
        target = board.get(row, col)
        if target is None or target.color != color or target.kind != "P":
            return {"ok": False, "error": "Select one of your pawns"}
        board.set(row, col, Piece(color, "Q"))
        self._consume_ability(state, color, hand_index)
        state.pending_ability = None
        state.status_message = f"{self._color_name(color)} promoted a pawn to queen."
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

        # Capture target if any, but return bishop to source
        target = board.get(dst[0], dst[1])
        if target is not None and target.color != color:
            board.set(dst[0], dst[1], None)
            # adjust castling rights if rook captured
            if target.kind == "R":
                if dst == (7, 0):
                    board.castling_rights["Q"] = False
                elif dst == (7, 7):
                    board.castling_rights["K"] = False
                elif dst == (0, 0):
                    board.castling_rights["q"] = False
                elif dst == (0, 7):
                    board.castling_rights["k"] = False
        # bishop stays at src (boomerang) - no move applied
        self._consume_ability(state, color, hand_index)
        state.pending_ability = None
        state.pending_ability_source = None
        state.status_message = f"{self._color_name(color)} used bishop boomerang."
        return {"ok": True, "applied": True, "message": state.status_message}

    def _is_valid_bishop_boomerang(self, board: Board, src: tuple[int, int], dst: tuple[int, int], color: str) -> bool:
        sr, sc = src
        dr, dc = dst
        if abs(dr - sr) != abs(dc - sc):
            return False
        step_r = 1 if dr > sr else -1
        step_c = 1 if dc > sc else -1
        r, c = sr + step_r, sc + step_c
        # path must be clear up to destination square (destination may contain enemy)
        while (r, c) != (dr, dc):
            if board.get(r, c) is not None:
                return False
            r += step_r
            c += step_c
        dest_piece = board.get(dr, dc)
        if dest_piece is None:
            # Allow "attack/visit" empty square? The text says attack and return; allowing empty is harmless.
            # But to keep it meaningful and simple, allow any reachable diagonal square (including empty).
            return True
        return dest_piece.color != color and dest_piece.kind != "K"

    def _consume_ability(self, state: GameState, color: str, hand_index: int) -> None:
        hand = state.hand_for(color)
        self.manager.replace_in_hand(hand, hand_index)
        state.ability_used_this_turn = True
        state.pending_ability = None
        state.pending_ability_source = None

    def reset_ability(self, state: GameState, color: str, hand_index: int) -> dict:
        if state.game_over:
            return {"ok": False, "error": "Game is over"}
        if color != state.active_color:
            return {"ok": False, "error": "Not your turn"}
        if state.reset_used_this_turn:
            return {"ok": False, "error": "Reset already used this turn"}
        if state.pending_ability is not None:
            return {"ok": False, "error": "Finish or cancel pending ability first"}
        hand = state.hand_for(color)
        if not (0 <= hand_index < len(hand)):
            return {"ok": False, "error": "Invalid ability"}
        self.manager.reset_ability(hand, hand_index)
        state.reset_used_this_turn = True
        state.status_message = f"{self._color_name(color)} rerolled an ability."
        return {"ok": True, "message": state.status_message}

    def finalize_turn(self, state: GameState) -> None:
        """Switch turn after a normal move, handling skip-turn effect."""
        board = state.board
        state.active_color = board.turn
        state.reset_used_this_turn = False
        state.ability_used_this_turn = False
        state.pending_ability = None
        state.pending_ability_source = None
        state.selected_square = None

        # If next player must skip their turn, bounce back.
        if state.skip_next_turn.get(state.active_color, False):
            state.skip_next_turn[state.active_color] = False
            # Switch board turn back without making a move by toggling turn.
            board.turn = opposite(board.turn)
            state.active_color = board.turn
            state.status_message = f"{self._color_name(opposite(state.active_color))}'s turn was skipped. {self._color_name(state.active_color)} to move."
        else:
            state.status_message = board.status_text()

        self._update_game_over(state)

    def _update_game_over(self, state: GameState) -> None:
        board = state.board
        result = board.game_result()
        if result == "white_wins":
            state.game_over = True
            state.winner = WHITE
            state.status_message = "Checkmate. White wins."
        elif result == "black_wins":
            state.game_over = True
            state.winner = BLACK
            state.status_message = "Checkmate. Black wins."
        elif result == "stalemate":
            state.game_over = True
            state.winner = None
            state.status_message = "Stalemate. Draw."
        else:
            # Also handle timeout externally
            if state.white_time_sec <= 0:
                state.game_over = True
                state.winner = BLACK
                state.status_message = "Time out. Black wins."
            elif state.black_time_sec <= 0:
                state.game_over = True
                state.winner = WHITE
                state.status_message = "Time out. White wins."

    def tick(self, state: GameState, seconds: float) -> None:
        if state.game_over:
            return
        if seconds <= 0:
            return
        color = state.active_color
        state.set_time_for(color, state.time_for(color) - seconds)
        self._update_game_over(state)

    @staticmethod
    def _color_name(color: str) -> str:
        return "White" if color == WHITE else "Black"
