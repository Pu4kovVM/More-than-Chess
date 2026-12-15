"""More than Chess - core application server.

Implements the main game logic and HTTP API for the More than Chess project:
- User registration/login (token sessions)
- User search
- Abilities catalog (data-driven, 50 abilities)
- Matchmaking queue
- Match lifecycle and game engine (2-phase turn, abilities, chess moves)
- Match history and basic stats

Runs as a stdlib-only HTTP server (compatible with existing Docker/CI setup).
"""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
import hashlib
import json
import random
import secrets
import threading
import time
import uuid


# -----------------------------
# Constants / configuration
# -----------------------------

HOST = "0.0.0.0"
PORT = 80
RECONNECT_LIMIT_SEC = 3 * 60
INITIAL_ABILITIES_PER_PLAYER = 3
MAX_ABILITIES_IN_HAND = 5

PIECE_WHITE = {
    "K": "K", "Q": "Q", "R": "R", "B": "B", "N": "N", "P": "P",
}
PIECE_BLACK = {
    "k": "k", "q": "q", "r": "r", "b": "b", "n": "n", "p": "p",
}


def now() -> float:
    return time.time()


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(8)
    digest = hashlib.sha256((salt + ":" + password).encode("utf-8")).hexdigest()
    return f"{salt}${digest}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
    except ValueError:
        return False
    return hash_password(password, salt) == stored


# -----------------------------
# Domain models
# -----------------------------


@dataclass
class User:
    id: str
    login: str
    password_hash: str
    role: str = "player"  # player | moderator
    banned: bool = False
    rating: int = 1000
    wins: int = 0
    losses: int = 0
    created_at: float = field(default_factory=now)

    def public(self) -> dict:
        return {
            "id": self.id,
            "login": self.login,
            "role": self.role,
            "banned": self.banned,
            "rating": self.rating,
            "wins": self.wins,
            "losses": self.losses,
        }


@dataclass
class Session:
    token: str
    user_id: str
    created_at: float = field(default_factory=now)


@dataclass
class AbilityDefinition:
    id: str
    name: str
    description: str
    effect_type: str
    params: dict = field(default_factory=dict)
    requires_piece: str | None = None  # e.g. "N"/"n" kind: 'knight','bishop',...
    cooldown_turns: int = 0

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AbilityInstance:
    instance_id: str
    definition_id: str
    state: str = "in_hand"  # in_hand | used | discarded
    acquired_turn: int = 0

    def to_dict(self) -> dict:
        return {
            "instance_id": self.instance_id,
            "definition_id": self.definition_id,
            "state": self.state,
            "acquired_turn": self.acquired_turn,
        }


@dataclass
class PlayerState:
    user_id: str
    color: str  # white | black
    abilities: list[AbilityInstance] = field(default_factory=list)
    used_this_turn: bool = False
    discarded_this_turn: bool = False
    pending_time_modifier_for_opponent: float = 1.0
    next_turn_time_modifier: float = 1.0
    disconnected_at: float | None = None
    last_seen: float = field(default_factory=now)

    def hand(self) -> list[dict]:
        return [a.to_dict() for a in self.abilities if a.state == "in_hand"]

    def public(self, reveal_hand: bool) -> dict:
        data = {
            "user_id": self.user_id,
            "color": self.color,
            "used_this_turn": self.used_this_turn,
            "discarded_this_turn": self.discarded_this_turn,
            "next_turn_time_modifier": self.next_turn_time_modifier,
            "disconnected": self.disconnected_at is not None,
        }
        if reveal_hand:
            data["hand"] = self.hand()
        else:
            data["hand_count"] = len(self.hand())
        return data


@dataclass
class Match:
    id: str
    white_user_id: str
    black_user_id: str
    board: list[list[str]]
    turn: str = "white"  # white | black
    phase: str = "ability"  # ability | move | finished
    status: str = "active"  # active | finished
    winner_user_id: str | None = None
    finish_reason: str | None = None
    move_number: int = 1
    created_at: float = field(default_factory=now)
    updated_at: float = field(default_factory=now)
    white_time_sec: float = 300.0
    black_time_sec: float = 300.0
    last_tick: float = field(default_factory=now)
    players: dict[str, PlayerState] = field(default_factory=dict)  # keyed by user_id
    history: list[dict] = field(default_factory=list)
    available_ability_ids: list[str] = field(default_factory=list)

    def to_dict(self, for_user_id: str | None = None) -> dict:
        self.tick()
        players = {}
        for uid, p in self.players.items():
            reveal = (for_user_id == uid)
            players[uid] = p.public(reveal_hand=reveal)
        return {
            "id": self.id,
            "white_user_id": self.white_user_id,
            "black_user_id": self.black_user_id,
            "board": self.board,
            "turn": self.turn,
            "phase": self.phase,
            "status": self.status,
            "winner_user_id": self.winner_user_id,
            "finish_reason": self.finish_reason,
            "move_number": self.move_number,
            "white_time_sec": round(self.white_time_sec, 2),
            "black_time_sec": round(self.black_time_sec, 2),
            "players": players,
            "history_tail": self.history[-10:],
        }

    def player(self, user_id: str) -> PlayerState:
        return self.players[user_id]

    def current_player(self) -> PlayerState:
        uid = self.white_user_id if self.turn == "white" else self.black_user_id
        return self.players[uid]

    def opponent_player(self) -> PlayerState:
        uid = self.black_user_id if self.turn == "white" else self.white_user_id
        return self.players[uid]

    def tick(self) -> None:
        if self.status != "active":
            return
        ts = now()
        elapsed = max(0.0, ts - self.last_tick)
        if elapsed <= 0:
            return
        current = self.current_player()
        modifier = current.next_turn_time_modifier if self.phase in ("ability", "move") else 1.0
        # timer runs during active phases; modifier applies to current player's clock consumption
        burn = elapsed * max(0.1, modifier)
        if self.turn == "white":
            self.white_time_sec = max(0.0, self.white_time_sec - burn)
            if self.white_time_sec == 0:
                self.finish(self.black_user_id, "timeout")
        else:
            self.black_time_sec = max(0.0, self.black_time_sec - burn)
            if self.black_time_sec == 0:
                self.finish(self.white_user_id, "timeout")
        self.last_tick = ts

    def finish(self, winner_user_id: str | None, reason: str) -> None:
        if self.status == "finished":
            return
        self.status = "finished"
        self.phase = "finished"
        self.winner_user_id = winner_user_id
        self.finish_reason = reason
        self.updated_at = now()
        self.history.append({"type": "finish", "winner_user_id": winner_user_id, "reason": reason, "ts": now()})

# -----------------------------
# Chess engine (minimal but legal-enough for MVP)
# -----------------------------


def initial_board() -> list[list[str]]:
    return [
        list("rnbqkbnr"),
        list("pppppppp"),
        list("........"),
        list("........"),
        list("........"),
        list("........"),
        list("PPPPPPPP"),
        list("RNBQKBNR"),
    ]


def in_bounds(r: int, c: int) -> bool:
    return 0 <= r < 8 and 0 <= c < 8


def is_white(piece: str) -> bool:
    return piece.isupper()


def is_black(piece: str) -> bool:
    return piece.islower()


def owner(piece: str) -> str | None:
    if piece == ".":
        return None
    return "white" if piece.isupper() else "black"


def coord_to_rc(coord: str) -> tuple[int, int]:
    if len(coord) != 2:
        raise ValueError("bad coord")
    file = coord[0].lower()
    rank = coord[1]
    if file < "a" or file > "h" or rank < "1" or rank > "8":
        raise ValueError("bad coord")
    c = ord(file) - ord("a")
    r = 8 - int(rank)
    return r, c


def rc_to_coord(r: int, c: int) -> str:
    return chr(ord("a") + c) + str(8 - r)


def clone_board(board: list[list[str]]) -> list[list[str]]:
    return [row[:] for row in board]


def find_king(board: list[list[str]], color: str) -> tuple[int, int] | None:
    target = "K" if color == "white" else "k"
    for r in range(8):
        for c in range(8):
            if board[r][c] == target:
                return r, c
    return None


def path_clear(board: list[list[str]], r1: int, c1: int, r2: int, c2: int) -> bool:
    dr = (r2 - r1)
    dc = (c2 - c1)
    step_r = (dr > 0) - (dr < 0)
    step_c = (dc > 0) - (dc < 0)
    r, c = r1 + step_r, c1 + step_c
    while (r, c) != (r2, c2):
        if board[r][c] != ".":
            return False
        r += step_r
        c += step_c
    return True


def pseudo_moves_for_piece(board: list[list[str]], r: int, c: int) -> list[tuple[int, int]]:
    piece = board[r][c]
    if piece == ".":
        return []
    color = owner(piece)
    moves: list[tuple[int, int]] = []
    enemy = "black" if color == "white" else "white"
    lower = piece.lower()

    def add(rr: int, cc: int) -> None:
        if not in_bounds(rr, cc):
            return
        occ = board[rr][cc]
        if occ == "." or owner(occ) == enemy:
            moves.append((rr, cc))

    if lower == "p":
        direction = -1 if color == "white" else 1
        start_row = 6 if color == "white" else 1
        fr = r + direction
        if in_bounds(fr, c) and board[fr][c] == ".":
            moves.append((fr, c))
            fr2 = r + 2 * direction
            if r == start_row and board[fr2][c] == ".":
                moves.append((fr2, c))
        for dc in (-1, 1):
            rr, cc = r + direction, c + dc
            if in_bounds(rr, cc) and owner(board[rr][cc]) == enemy:
                moves.append((rr, cc))
        return moves

    if lower == "n":
        for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]:
            add(r + dr, c + dc)
        return moves

    if lower in ("b", "r", "q"):
        dirs = []
        if lower in ("b", "q"):
            dirs += [(-1, -1), (-1, 1), (1, -1), (1, 1)]
        if lower in ("r", "q"):
            dirs += [(-1, 0), (1, 0), (0, -1), (0, 1)]
        for dr, dc in dirs:
            rr, cc = r + dr, c + dc
            while in_bounds(rr, cc):
                occ = board[rr][cc]
                if occ == ".":
                    moves.append((rr, cc))
                else:
                    if owner(occ) == enemy:
                        moves.append((rr, cc))
                    break
                rr += dr
                cc += dc
        return moves

    if lower == "k":
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                add(r + dr, c + dc)
        return moves

    return moves


def is_square_attacked(board: list[list[str]], r: int, c: int, by_color: str) -> bool:
    # pawns
    pawn_dir = -1 if by_color == "white" else 1
    # squares from which a pawn of by_color would attack (r,c)
    for dc in (-1, 1):
        rr, cc = r - pawn_dir, c - dc
        if in_bounds(rr, cc):
            p = board[rr][cc]
            if p != "." and owner(p) == by_color and p.lower() == "p":
                return True
    # knights
    for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]:
        rr, cc = r + dr, c + dc
        if in_bounds(rr, cc):
            p = board[rr][cc]
            if p != "." and owner(p) == by_color and p.lower() == "n":
                return True
    # sliding
    for dr, dc in [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]:
        rr, cc = r + dr, c + dc
        while in_bounds(rr, cc):
            p = board[rr][cc]
            if p != ".":
                if owner(p) == by_color:
                    is_diag = dr != 0 and dc != 0
                    is_straight = dr == 0 or dc == 0
                    if p.lower() == "q":
                        return True
                    if p.lower() == "b" and is_diag:
                        return True
                    if p.lower() == "r" and is_straight:
                        return True
                    if p.lower() == "k" and max(abs(rr - r), abs(cc - c)) == 1:
                        return True
                break
            rr += dr
            cc += dc
    return False


def in_check(board: list[list[str]], color: str) -> bool:
    king = find_king(board, color)
    if not king:
        return False
    by = "black" if color == "white" else "white"
    return is_square_attacked(board, king[0], king[1], by)


def legal_moves(board: list[list[str]], color: str) -> list[dict]:
    res = []
    for r in range(8):
        for c in range(8):
            p = board[r][c]
            if p == "." or owner(p) != color:
                continue
            for rr, cc in pseudo_moves_for_piece(board, r, c):
                b2 = clone_board(board)
                b2[rr][cc] = b2[r][c]
                b2[r][c] = "."
                # auto-promote pawn to queen for MVP simplicity
                if b2[rr][cc] == "P" and rr == 0:
                    b2[rr][cc] = "Q"
                if b2[rr][cc] == "p" and rr == 7:
                    b2[rr][cc] = "q"
                if not in_check(b2, color):
                    res.append({"from": rc_to_coord(r, c), "to": rc_to_coord(rr, cc)})
    return res


def apply_move(board: list[list[str]], color: str, from_sq: str, to_sq: str) -> dict:
    r1, c1 = coord_to_rc(from_sq)
    r2, c2 = coord_to_rc(to_sq)
    piece = board[r1][c1]
    if piece == ".":
        raise ValueError("empty source")
    if owner(piece) != color:
        raise ValueError("not your piece")
    legal = {(m["from"], m["to"]) for m in legal_moves(board, color)}
    if (from_sq, to_sq) not in legal:
        raise ValueError("illegal move")
    captured = board[r2][c2]
    board[r2][c2] = piece
    board[r1][c1] = "."
    promo = None
    if board[r2][c2] == "P" and r2 == 0:
        board[r2][c2] = "Q"
        promo = "Q"
    if board[r2][c2] == "p" and r2 == 7:
        board[r2][c2] = "q"
        promo = "q"
    return {"from": from_sq, "to": to_sq, "piece": piece, "captured": captured, "promotion": promo}

# -----------------------------
# Ability catalog (data-driven)
# Source: docs/sposobnosti (1).md
# -----------------------------


def build_ability_catalog() -> dict[str, AbilityDefinition]:
    defs = [
        AbilityDefinition(
            id='ab_01',
            name='Катана самурая',
            description='Описание: слон атакует поле/фигуру и возвращается на исходное положение.',
            effect_type='board_attack_return',
            params={'piece': 'bishop', 'return_to_origin': True},
            requires_piece='bishop',
        ),
        AbilityDefinition(
            id='ab_02',
            name='Длинный прыжок',
            description='Описание: конь прыгает на одну клетку дальше.',
            effect_type='knight_extended_jump',
            params={'extra_range': 1},
            requires_piece='knight',
        ),
        AbilityDefinition(
            id='ab_03',
            name='Столкновение неизбежно',
            description='Описание: при направленном соприкосновении с фигурой толкает её до следующей по направлению движения (либо же до края доски), если это возможно (если за соприкасаемой фигурой есть хотя бы 1 свободное поле).',
            effect_type='push_collision',
            params={'push': 'forward_or_edge'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_04',
            name='Запрещённая магия',
            description='Описание: союзные король и ферзь меняются местами.',
            effect_type='reveal_enemy_ability',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_05',
            name='Тайный наследник',
            description='Описание: союзный король пропадает с доски, а вместо него выбирается одна пешка, которая становится королём.',
            effect_type='self_destruct_piece',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_06',
            name='Власть короля',
            description='Описание: король не убивает вражескую рядом стоящую фигуру, а превращает её в союзную.',
            effect_type='stealth_piece',
            params={'duration': 'until_next_opponent_turn'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_07',
            name='Заряженный взрыв',
            description='Описание: после хода ладья уничтожает все фигуры, стоящие рядом с ней по вертикали и горизонтали (по диагонали - нет). Сама ладья также погибает.',
            effect_type='timer_freeze',
            params={'seconds': 180, 'self_only': True},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_08',
            name='Башенный союз',
            description='Описание: две ладьи соединяются в одну (получившаяся фигура занимает одну клетку, но атакует сразу 3 (по горизонтали или вертикали). Приоритетная атака - по центру движения.',
            effect_type='random_ability_exchange',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_09',
            name='Атлет',
            description='Описание: в свой первый ход пешка может сделать ход на 3 клетки вперёд, а не в первый ход - на 2.',
            effect_type='time_modifier',
            params={'multiplier': 2.0, 'target': 'opponent_next_turn'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_10',
            name='А часики тикают!',
            description='Описание: в следующий ход противника его время будет уходить в 2 раза быстрее; сделайте ход',
            effect_type='extra_move',
            params={'count': 1},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_11',
            name='Крепкая дружба',
            description='Описание: если рядом по горизонтали с союзной пешкой стоит хотя бы ещё одна (могут две), то эти пешки делают совместный ход вперёд (копируя ход пешки, к которой применена способность, если это возможно).',
            effect_type='force_jump_capture',
            params={'requires_knight_capture': True},
            requires_piece='knight',
        ),
        AbilityDefinition(
            id='ab_12',
            name='Последний игрок на поле',
            description='Описание: если у вас осталась всего одна пешка (и нет других фигур), то она ходится на 2 клетки вперёд.',
            effect_type='all_pieces_move_as_pawns',
            params={'duration': 'own_next_turn'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_13',
            name='Инь и янь',
            description='если у вас не осталось ни одной фигуры (кроме короля), поменяйтесь положениями королей с противником (если это возможно).',
            effect_type='friendly_fire',
            params={'allow_capture_own': True, 'duration': 'current_turn'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_14',
            name='Самосуд',
            description='съешьте одну из своих фигур другой фигурой',
            effect_type='cancel_ability',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_15',
            name='Карантинная зона',
            description='если вражеские фигуры находятся рядом с королём, то они отбрасываются на одну клетку от короля.',
            effect_type='promote_pawn_to_knight',
            params={'from': 'pawn', 'to': 'knight', 'requires_piece': 'pawn'},
            requires_piece='pawn',
        ),
        AbilityDefinition(
            id='ab_16',
            name='Стратегическое отступление',
            description='пешка делает 1 ход назад',
            effect_type='opp_time_delta',
            params={'seconds': 60, 'target': 'opponent'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_17',
            name='Смена позиции',
            description='пешка делает ход вбок на 1 клетку',
            effect_type='opp_time_delta',
            params={'seconds': -60, 'target': 'opponent'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_18',
            name='Некуда спешить',
            description='пропустите свой ход',
            effect_type='sacrifice_king_extra_move',
            params={'requires_piece': 'king', 'cost': 'king', 'extra_moves': 1},
            requires_piece='king',
        ),
        AbilityDefinition(
            id='ab_19',
            name='Непримиримый боец',
            description='пешка может съесть фигуру, стоящую перед ней',
            effect_type='dice_chance',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_20',
            name='Контракт',
            description='вы можете сделать ход вражеской пешкой',
            effect_type='extra_move',
            params={'count': 1, 'condition': 'piece_capture_only'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_21',
            name='Ну как? Удобно?',
            description='переворачивает доску на 180 градусов (действует 6 ходов (3 хода противника и 3 союзных); сделайте ход',
            effect_type='timer_freeze',
            params={'seconds': 180, 'self_only': True},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_22',
            name='Прыжок короля',
            description='король способен сделать ход на 1 клетку больше обычного',
            effect_type='extra_move',
            params={'count': 1, 'constraint': 'one_square_any_piece'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_23',
            name='Твоя стихия',
            description='заменяет эту способность на ту, которую использовал противник в последний раз (если возможно)',
            effect_type='shared_vision',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_24',
            name='Ещё раз!',
            description='заменяет эту способность на ту, которую вы использовали до этого в последний раз (если возможно)',
            effect_type='shared_vision',
            params={'mode': 'opponent_sees_only_you'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_25',
            name='Смена ориентации',
            description='слон может сделать ход на 1 клетку по горизонтали или вертикали (но не диагонали)',
            effect_type='extra_move',
            params={'count': 1, 'allowed_pieces': ['bishop', 'knight']},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_26',
            name='4 ноги подвели',
            description='конь может сделать ход на 1 клетку в любую сторону по горизонтали или вертикали.',
            effect_type='extra_move',
            params={'count': 1, 'constraint': 'one_square', 'allowed_pieces': ['bishop', 'knight']},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_27',
            name='Это шашки?',
            description='пешка делает диагональный ход вперёд на одну клетку',
            effect_type='force_opponent_piece_move',
            params={'piece': 'bishop', 'max_distance': 1},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_28',
            name='Не позволю!',
            description='сбросьте одну способность соперника и сделайте ход',
            effect_type='prevent_new_abilities',
            params={'target': 'opponent_until_move'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_29',
            name='Жертва во благо',
            description='выберите 3 союзные пешки, которые будут превращены в коня или слона (на выбор); конь/слон займёт стартовую позицию (если это возможно)',
            effect_type='russian_roulette',
            params={'bullets': 3, 'cells': 6},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_30',
            name='Плохой рандом',
            description='сбросьте все свои способности и сделайте ход',
            effect_type='cancel_ability',
            params={'target': 'opponent_last_or_active'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_31',
            name='Дай-ка я!',
            description='используйте случайную способность соперника (нельзя отменить выбор)',
            effect_type='use_two_abilities',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_32',
            name='Мобилизация',
            description='выберите стартовое поле пешки, на которой появится новая пешка',
            effect_type='veto_ability',
            params={},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_33',
            name='Невидимая угроза',
            description='вы и ваш соперник больше не можете видеть способности друг друга действует 6 ходов (3 хода противника и 3 союзных); сделайте ход',
            effect_type='block_ability_use',
            params={'plies': 6},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_34',
            name='Извините, я пройду?',
            description='конь перепрыгивает одну фигуру (по горизонтали, вертикали или диагонали вне зависимости от её цвета)',
            effect_type='move_random_piece',
            params={'target': 'opponent_random_piece', 'distance': 1},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_35',
            name='Изгнание',
            description='уберите с поля одну союзную пешку',
            effect_type='convert_random_piece',
            params={'to': 'pawn'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_36',
            name='Дай подумать!',
            description='время вашего хода убывает вдвойне медленнее; сделайте ход',
            effect_type='grant_ability_to_opponent',
            params={'count': 1, 'constraint': 'must_use_next_turn'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_37',
            name='Отмена',
            description='отматывает позицию на 2 хода назад (до своего предыдущего хода)',
            effect_type='revert_last_moves',
            params={'plies': 2},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_38',
            name='Не в мою смену!',
            description='оттолкните пешку противника на 3 клетки назад (если возможно) (если нет, то на 2, если и на 2 нет, то на 1. В противном случае способность не применится).',
            effect_type='revert_last_moves',
            params={'plies': 3, 'self_only': True},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_39',
            name='Гордое одиночество',
            description='принесите в жертву ферзя; на стартовых позициях пешек появятся новые (и заменят всё, что стоит на стартовых позициях)',
            effect_type='paranoia',
            params={'hide_enemy_abilities_from_opponent': True},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_40',
            name='У нас замена',
            description='выберите союзного коня/слона, который будет преобразован в слона/коня (конь в слона, либо же слон - в коня)',
            effect_type='oligarch',
            params={'exchange': 'knight_to_bishop_or_bishop_to_knight'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_41',
            name='Страх в его глазах',
            description='если союзная и вражеская пешки соприкасаются, отстраните вражескую пешку на 2 клетки назад',
            effect_type='double_piece_next_turn',
            params={'target': 'opponent_piece'},
            requires_piece=None,
        ),
        AbilityDefinition(
            id='ab_42',
            name='Недостающая сила',
            description='позволяет ферзю сделать ход конём',
            effect_type='extra_move',
            params={'count': 1, 'constraint': 'knight_move'},
            requires_piece=None,
        ),
    ]
    return {d.id: d for d in defs}


ABILITY_CATALOG = build_ability_catalog()


def piece_name_to_symbols(piece_name: str | None) -> set[str]:
    if not piece_name:
        return set()
    mapping = {
        "king": {"K", "k"},
        "queen": {"Q", "q"},
        "rook": {"R", "r"},
        "bishop": {"B", "b"},
        "knight": {"N", "n"},
        "pawn": {"P", "p"},
    }
    return mapping.get(piece_name.lower(), set())


def player_has_piece(board: list[list[str]], color: str, piece_name: str | None) -> bool:
    symbols = piece_name_to_symbols(piece_name)
    if not symbols:
        return True
    for row in board:
        for p in row:
            if p in symbols and owner(p) == color:
                return True
    return False

class AbilityEngine:
    """Applies data-driven ability effects to a match/player state."""

    def can_use(self, match: Match, player: PlayerState, ability_def: AbilityDefinition) -> tuple[bool, str | None]:
        if not player_has_piece(match.board, player.color, ability_def.requires_piece):
            return False, f"Требуется наличие фигуры: {ability_def.requires_piece}"
        return True, None

    def apply(self, match: Match, player: PlayerState, opponent: PlayerState, ability_def: AbilityDefinition) -> dict:
        et = ability_def.effect_type
        p = ability_def.params
        result = {"effect_type": et, "applied": True, "details": {}}
        if et == "time_modifier":
            mult = float(p.get("multiplier", 1.0))
            # applies to opponent's next turn (per spec: modifier for opponent next turn)
            opponent.next_turn_time_modifier = mult
            result["details"] = {"opponent_next_turn_time_modifier": mult}
        elif et == "self_next_modifier":
            mult = float(p.get("multiplier", 1.0))
            player.next_turn_time_modifier = mult
            result["details"] = {"self_next_turn_time_modifier": mult}
        elif et == "self_time_delta":
            sec = float(p.get("seconds", 0))
            if player.color == "white":
                match.white_time_sec = max(0.0, match.white_time_sec + sec)
            else:
                match.black_time_sec = max(0.0, match.black_time_sec + sec)
            result["details"] = {"self_time_delta_sec": sec}
        elif et == "opp_time_delta":
            sec = float(p.get("seconds", 0))
            if opponent.color == "white":
                match.white_time_sec = max(0.0, match.white_time_sec + sec)
            else:
                match.black_time_sec = max(0.0, match.black_time_sec + sec)
            result["details"] = {"opponent_time_delta_sec": sec}
        elif et == "self_time_delta_if_piece":
            sec = float(p.get("seconds", 0))
            req = p.get("piece")
            if not player_has_piece(match.board, player.color, req):
                return {"effect_type": et, "applied": False, "reason": f"Требуется фигура: {req}"}
            if player.color == "white":
                match.white_time_sec = max(0.0, match.white_time_sec + sec)
            else:
                match.black_time_sec = max(0.0, match.black_time_sec + sec)
            result["details"] = {"self_time_delta_sec": sec, "required_piece": req}
        elif et == "clear_opp_modifier":
            opponent.next_turn_time_modifier = 1.0
            result["details"] = {"opponent_next_turn_time_modifier": 1.0}
        elif et in ("extra_move", "undo_opponent_last_move", "prevent_checkmate_once",
                    "board_attack_return", "knight_extended_jump", "push_collision",
                    "reveal_enemy_ability", "self_destruct_piece", "stealth_piece",
                    "random_ability_exchange", "force_jump_capture", "all_pieces_move_as_pawns",
                    "friendly_fire", "cancel_ability", "promote_pawn_to_knight",
                    "sacrifice_king_extra_move", "dice_chance", "shared_vision",
                    "force_opponent_piece_move", "prevent_new_abilities", "russian_roulette",
                    "use_two_abilities", "veto_ability", "block_ability_use",
                    "move_random_piece", "convert_random_piece", "grant_ability_to_opponent",
                    "revert_last_moves", "paranoia", "oligarch", "double_piece_next_turn",
                    "swap_random_ability", "free_discard", "global_turn_shift",
                    "self_time_delta_conditional", "convert_piece", "tag"):
            # Supported as server-tracked markers/events for client rule engine.
            result["details"] = {"marker": et, "params": p}
        else:
            # Unknown/future effects are recorded as narrative markers (non-breaking).
            result["details"] = {"marker": et, "params": p, "note": "recorded"}
        return result

# -----------------------------
# In-memory application state
# -----------------------------


class AppState:
    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.users: dict[str, User] = {}
        self.users_by_login: dict[str, str] = {}
        self.sessions: dict[str, Session] = {}
        self.matches: dict[str, Match] = {}
        self.matchmaking_queue: list[str] = []  # user_ids
        self.user_active_match: dict[str, str] = {}
        self.ability_engine = AbilityEngine()
        self._seed_demo_users()

    def _seed_demo_users(self) -> None:
        # demo accounts for local testing (safe defaults)
        self.create_user("admin", "admin123", role="moderator")
        self.create_user("alice", "alice123")
        self.create_user("bob", "bob123")

    # ---- users / auth ----
    def create_user(self, login: str, password: str, role: str = "player") -> User:
        login_norm = login.strip()
        if len(login_norm) < 3:
            raise ValueError("login too short")
        if len(password) < 4:
            raise ValueError("password too short")
        key = login_norm.lower()
        if key in self.users_by_login:
            raise ValueError("login already exists")
        user = User(id=new_id("usr"), login=login_norm, password_hash=hash_password(password), role=role)
        self.users[user.id] = user
        self.users_by_login[key] = user.id
        return user

    def authenticate(self, login: str, password: str) -> Session:
        key = login.strip().lower()
        uid = self.users_by_login.get(key)
        if not uid:
            raise ValueError("invalid credentials")
        user = self.users[uid]
        if user.banned:
            raise ValueError("user is banned")
        if not verify_password(password, user.password_hash):
            raise ValueError("invalid credentials")
        session = Session(token=secrets.token_urlsafe(24), user_id=user.id)
        self.sessions[session.token] = session
        return session

    def get_user_by_token(self, token: str | None) -> User | None:
        if not token:
            return None
        sess = self.sessions.get(token)
        if not sess:
            return None
        return self.users.get(sess.user_id)

    def require_user(self, token: str | None) -> User:
        user = self.get_user_by_token(token)
        if not user:
            raise PermissionError("unauthorized")
        if user.banned:
            raise PermissionError("banned")
        return user

    # ---- search / profile ----
    def search_users(self, q: str) -> list[dict]:
        qn = (q or "").strip().lower()
        res = []
        for u in self.users.values():
            if u.banned:
                continue
            if not qn or qn in u.login.lower():
                res.append(u.public())
        res.sort(key=lambda x: x["login"].lower())
        return res[:50]

    # ---- matchmaking / matches ----
    def join_queue(self, user_id: str) -> dict:
        if user_id in self.matchmaking_queue:
            return {"queued": True, "position": self.matchmaking_queue.index(user_id) + 1}
        active = self.user_active_match.get(user_id)
        if active and active in self.matches and self.matches[active].status == "active":
            return {"queued": False, "active_match_id": active}
        self.matchmaking_queue.append(user_id)
        result = {"queued": True, "position": len(self.matchmaking_queue)}
        if len(self.matchmaking_queue) >= 2:
            u1 = self.matchmaking_queue.pop(0)
            u2 = self.matchmaking_queue.pop(0)
            if u1 == u2:
                self.matchmaking_queue.insert(0, u1)
                return result
            match = self._create_match(u1, u2)
            result["matched"] = True
            result["match_id"] = match.id
        return result

    def leave_queue(self, user_id: str) -> None:
        self.matchmaking_queue = [u for u in self.matchmaking_queue if u != user_id]

    def _draw_ability(self, match: Match) -> AbilityInstance | None:
        if not match.available_ability_ids:
            match.available_ability_ids = list(ABILITY_CATALOG.keys())
            random.shuffle(match.available_ability_ids)
        if not match.available_ability_ids:
            return None
        def_id = match.available_ability_ids.pop()
        return AbilityInstance(instance_id=new_id("abi"), definition_id=def_id, acquired_turn=match.move_number)

    def _create_match(self, white_user_id: str, black_user_id: str) -> Match:
        match = Match(
            id=new_id("m"),
            white_user_id=white_user_id,
            black_user_id=black_user_id,
            board=initial_board(),
            available_ability_ids=list(ABILITY_CATALOG.keys()),
        )
        random.shuffle(match.available_ability_ids)
        match.players[white_user_id] = PlayerState(user_id=white_user_id, color="white")
        match.players[black_user_id] = PlayerState(user_id=black_user_id, color="black")
        for uid in (white_user_id, black_user_id):
            ps = match.players[uid]
            for _ in range(INITIAL_ABILITIES_PER_PLAYER):
                inst = self._draw_ability(match)
                if inst:
                    ps.abilities.append(inst)
            self.user_active_match[uid] = match.id
        match.history.append({"type": "match_started", "white": white_user_id, "black": black_user_id, "ts": now()})
        self.matches[match.id] = match
        return match

    def get_match(self, match_id: str) -> Match:
        m = self.matches.get(match_id)
        if not m:
            raise KeyError("match not found")
        # reconnect timeout check
        self._check_reconnect_timeouts(m)
        m.tick()
        return m

    def _check_reconnect_timeouts(self, match: Match) -> None:
        if match.status != "active":
            return
        ts = now()
        for uid, ps in match.players.items():
            if ps.disconnected_at and (ts - ps.disconnected_at) > RECONNECT_LIMIT_SEC:
                # opponent wins by technical loss
                opp = match.black_user_id if uid == match.white_user_id else match.white_user_id
                match.finish(opp, "disconnect_timeout")
                self._settle_rating(match)

    def _settle_rating(self, match: Match) -> None:
        # simple +10/-10 rating settlement once
        if not match.winner_user_id:
            return
        # mark settled via history marker
        if any(h.get("type") == "rating_settled" for h in match.history):
            return
        loser = match.black_user_id if match.winner_user_id == match.white_user_id else match.white_user_id
        w = self.users.get(match.winner_user_id)
        l = self.users.get(loser)
        if w:
            w.wins += 1
            w.rating += 10
        if l:
            l.losses += 1
            l.rating = max(0, l.rating - 10)
        match.history.append({"type": "rating_settled", "winner": match.winner_user_id, "loser": loser, "ts": now()})
        for uid in (match.white_user_id, match.black_user_id):
            if self.user_active_match.get(uid) == match.id and match.status == "finished":
                # keep active pointer for history; client may clear
                pass

    # ---- game actions ----
    def _ensure_turn(self, match: Match, user_id: str) -> PlayerState:
        if match.status != "active":
            raise ValueError("match is finished")
        if user_id not in match.players:
            raise PermissionError("not a match participant")
        cur = match.current_player()
        if cur.user_id != user_id:
            raise ValueError("not your turn")
        return match.players[user_id]

    def use_ability(self, match_id: str, user_id: str, instance_id: str) -> dict:
        match = self.get_match(match_id)
        player = self._ensure_turn(match, user_id)
        if match.phase != "ability":
            raise ValueError("ability phase is over")
        if player.used_this_turn:
            raise ValueError("ability already used this turn")
        inst = next((a for a in player.abilities if a.instance_id == instance_id and a.state == "in_hand"), None)
        if not inst:
            raise ValueError("ability not found in hand")
        adef = ABILITY_CATALOG.get(inst.definition_id)
        if not adef:
            raise ValueError("ability definition not found")
        ok, reason = self.ability_engine.can_use(match, player, adef)
        if not ok:
            raise ValueError(reason or "ability cannot be used")
        opponent = match.opponent_player()
        effect = self.ability_engine.apply(match, player, opponent, adef)
        if not effect.get("applied", False):
            raise ValueError(effect.get("reason", "ability not applied"))
        inst.state = "used"
        player.used_this_turn = True
        match.history.append({
            "type": "ability_used", "by": user_id, "ability_id": adef.id,
            "ability_name": adef.name, "effect": effect, "move_number": match.move_number, "ts": now()
        })
        match.updated_at = now()
        return {"ok": True, "effect": effect, "match": match.to_dict(for_user_id=user_id)}

    def discard_ability(self, match_id: str, user_id: str, instance_id: str) -> dict:
        match = self.get_match(match_id)
        player = self._ensure_turn(match, user_id)
        if match.phase != "ability":
            raise ValueError("ability phase is over")
        if player.discarded_this_turn:
            raise ValueError("already discarded this turn")
        inst = next((a for a in player.abilities if a.instance_id == instance_id and a.state == "in_hand"), None)
        if not inst:
            raise ValueError("ability not found in hand")
        inst.state = "discarded"
        player.discarded_this_turn = True
        match.history.append({"type": "ability_discarded", "by": user_id, "ability_id": inst.definition_id, "move_number": match.move_number, "ts": now()})
        match.updated_at = now()
        return {"ok": True, "match": match.to_dict(for_user_id=user_id)}

    def end_ability_phase(self, match_id: str, user_id: str) -> dict:
        match = self.get_match(match_id)
        self._ensure_turn(match, user_id)
        if match.phase != "ability":
            raise ValueError("not in ability phase")
        match.phase = "move"
        match.updated_at = now()
        return {"ok": True, "match": match.to_dict(for_user_id=user_id)}

    def make_move(self, match_id: str, user_id: str, from_sq: str, to_sq: str) -> dict:
        match = self.get_match(match_id)
        player = self._ensure_turn(match, user_id)
        if match.phase == "ability":
            # allow skipping directly to move by making a move; phase auto-advances
            match.phase = "move"
        if match.phase != "move":
            raise ValueError("not in move phase")
        move = apply_move(match.board, player.color, from_sq.lower(), to_sq.lower())
        match.history.append({"type": "move", "by": user_id, "move": move, "move_number": match.move_number, "ts": now()})
        # check win by king capture (rare in legal chess) or no-king
        wk = find_king(match.board, "white")
        bk = find_king(match.board, "black")
        if not wk:
            match.finish(match.black_user_id, "king_captured")
        elif not bk:
            match.finish(match.white_user_id, "king_captured")
        else:
            # end turn: award new ability if hand not full and pool changed by use/discard
            self._end_turn(match, player)
        match.updated_at = now()
        if match.status == "finished":
            self._settle_rating(match)
        return {"ok": True, "move": move, "match": match.to_dict(for_user_id=user_id)}

    def _end_turn(self, match: Match, player: PlayerState) -> None:
        # grant one random ability at end of turn if player has room (per spec: new ability at end of turn)
        hand_count = len([a for a in player.abilities if a.state == "in_hand"])
        if hand_count < MAX_ABILITIES_IN_HAND:
            inst = self._draw_ability(match)
            if inst:
                player.abilities.append(inst)
                match.history.append({"type": "ability_granted", "to": player.user_id, "ability_id": inst.definition_id, "ts": now()})
        # reset per-turn flags
        player.used_this_turn = False
        player.discarded_this_turn = False
        # consume this turn's modifier (it applied during this turn's ticking)
        player.next_turn_time_modifier = 1.0
        # switch turn
        match.turn = "black" if match.turn == "white" else "white"
        match.phase = "ability"
        match.move_number += 1
        match.last_tick = now()
        # prepare next player's modifier (already set by opponent's ability if any)
        nxt = match.current_player()
        # keep nxt.next_turn_time_modifier as-is (may be x2 etc.)
        # Also checkmate/stalemate detection for next player
        next_color = nxt.color
        legal = legal_moves(match.board, next_color)
        if not legal:
            if in_check(match.board, next_color):
                winner = match.white_user_id if next_color == "black" else match.black_user_id
                match.finish(winner, "checkmate")
            else:
                # stalemate: draw -> no winner
                match.finish(None, "stalemate")

    def resign(self, match_id: str, user_id: str) -> dict:
        match = self.get_match(match_id)
        if user_id not in match.players:
            raise PermissionError("not a match participant")
        if match.status != "active":
            return {"ok": True, "match": match.to_dict(for_user_id=user_id)}
        winner = match.black_user_id if user_id == match.white_user_id else match.white_user_id
        match.finish(winner, "resign")
        self._settle_rating(match)
        match.updated_at = now()
        return {"ok": True, "match": match.to_dict(for_user_id=user_id)}

    def mark_presence(self, match_id: str, user_id: str, connected: bool) -> dict:
        match = self.get_match(match_id)
        if user_id not in match.players:
            raise PermissionError("not a match participant")
        ps = match.players[user_id]
        ps.last_seen = now()
        if connected:
            ps.disconnected_at = None
        else:
            if ps.disconnected_at is None:
                ps.disconnected_at = now()
        match.updated_at = now()
        return {"ok": True, "match": match.to_dict(for_user_id=user_id)}

    def legal_moves_for_match(self, match_id: str, user_id: str) -> dict:
        match = self.get_match(match_id)
        if user_id not in match.players:
            raise PermissionError("not a match participant")
        color = match.players[user_id].color
        moves = legal_moves(match.board, color)
        return {"color": color, "moves": moves, "turn": match.turn, "phase": match.phase}


STATE = AppState()

# -----------------------------
# HTTP API
# -----------------------------


def json_response(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def text_response(handler: BaseHTTPRequestHandler, status: int, text: str) -> None:
    body = text.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/plain; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def read_json_body(handler: BaseHTTPRequestHandler) -> dict:
    length = int(handler.headers.get("Content-Length", "0") or "0")
    if length <= 0:
        return {}
    raw = handler.rfile.read(length)
    if not raw:
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except Exception:
        raise ValueError("invalid json")


def get_bearer(handler: BaseHTTPRequestHandler) -> str | None:
    auth = handler.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    return None


class SimpleHandler(BaseHTTPRequestHandler):
    """HTTP handler exposing health, info and game API endpoints."""

    server_version = "MoreThanChess/0.2"

    def log_message(self, format: str, *args) -> None:  # noqa: A003
        # keep concise logging; avoid default stderr noise format
        print(f"{self.address_string()} - {format % args}", flush=True)

    def _route(self) -> tuple[str, str, dict]:
        parsed = urlparse(self.path)
        qs = {k: v[0] if len(v) == 1 else v for k, v in parse_qs(parsed.query).items()}
        return self.command, parsed.path, qs

    def _send_error_json(self, status: int, message: str) -> None:
        json_response(self, status, {"ok": False, "error": message})

    def _auth_user_optional(self):
        return STATE.get_user_by_token(get_bearer(self))

    def _auth_user_required(self):
        return STATE.require_user(get_bearer(self))

    def do_GET(self):  # noqa: N802
        start = time.perf_counter()
        _, path, qs = self._route()
        status = 200
        try:
            with STATE.lock:
                status = self._handle_get(path, qs)
        except PermissionError as e:
            status = 401
            self._send_error_json(status, str(e))
        except KeyError as e:
            status = 404
            self._send_error_json(status, str(e))
        except ValueError as e:
            status = 400
            self._send_error_json(status, str(e))
        except Exception as e:
            status = 500
            self._send_error_json(status, f"internal error: {e}")
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            print(f"{self.command} {path} -> {status} ({duration_ms:.2f}ms)", flush=True)

    def do_POST(self):  # noqa: N802
        start = time.perf_counter()
        _, path, _qs = self._route()
        status = 200
        try:
            body = read_json_body(self)
            with STATE.lock:
                status = self._handle_post(path, body)
        except PermissionError as e:
            status = 401
            self._send_error_json(status, str(e))
        except KeyError as e:
            status = 404
            self._send_error_json(status, str(e))
        except ValueError as e:
            status = 400
            self._send_error_json(status, str(e))
        except Exception as e:
            status = 500
            self._send_error_json(status, f"internal error: {e}")
        finally:
            duration_ms = (time.perf_counter() - start) * 1000
            print(f"{self.command} {path} -> {status} ({duration_ms:.2f}ms)", flush=True)

    # ---- GET routes ----
    def _handle_get(self, path: str, qs: dict) -> int:
        if path == "/health":
            text_response(self, 200, "More than Chess is healthy and running!")
            return 200
        if path == "/":
            text_response(self, 200, "Welcome to More than Chess!")
            return 200
        if path == "/api/info":
            json_response(self, 200, {
                "ok": True,
                "name": "More than Chess",
                "version": "0.2",
                "features": [
                    "auth", "user-search", "abilities-catalog", "matchmaking",
                    "match-engine", "ability-use", "reconnect", "history", "stats"
                ],
            })
            return 200
        if path == "/api/abilities":
            items = [a.to_dict() for a in ABILITY_CATALOG.values()]
            json_response(self, 200, {"ok": True, "count": len(items), "items": items})
            return 200
        if path == "/api/users/search":
            self._auth_user_required()
            q = str(qs.get("q", ""))
            json_response(self, 200, {"ok": True, "items": STATE.search_users(q)})
            return 200
        if path == "/api/me":
            user = self._auth_user_required()
            active_match_id = STATE.user_active_match.get(user.id)
            json_response(self, 200, {"ok": True, "user": user.public(), "active_match_id": active_match_id})
            return 200
        if path == "/api/stats":
            user = self._auth_user_required()
            json_response(self, 200, {"ok": True, "stats": {
                "user_id": user.id, "login": user.login, "wins": user.wins, "losses": user.losses, "rating": user.rating
            }})
            return 200
        if path == "/api/matches/history":
            user = self._auth_user_required()
            items = []
            for m in STATE.matches.values():
                if user.id in (m.white_user_id, m.black_user_id):
                    m.tick()
                    items.append({
                        "id": m.id,
                        "status": m.status,
                        "winner_user_id": m.winner_user_id,
                        "finish_reason": m.finish_reason,
                        "created_at": m.created_at,
                        "updated_at": m.updated_at,
                        "white_user_id": m.white_user_id,
                        "black_user_id": m.black_user_id,
                    })
            items.sort(key=lambda x: x["created_at"], reverse=True)
            json_response(self, 200, {"ok": True, "items": items[:100]})
            return 200

        # /api/matches/{id}
        parts = [p for p in path.split("/") if p]
        if len(parts) == 3 and parts[0] == "api" and parts[1] == "matches":
            user = self._auth_user_required()
            match = STATE.get_match(parts[2])
            if user.id not in (match.white_user_id, match.black_user_id) and user.role != "moderator":
                raise PermissionError("forbidden")
            json_response(self, 200, {"ok": True, "match": match.to_dict(for_user_id=user.id)})
            return 200
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "matches" and parts[3] == "legal-moves":
            user = self._auth_user_required()
            data = STATE.legal_moves_for_match(parts[2], user.id)
            json_response(self, 200, {"ok": True, **data})
            return 200

        self._send_error_json(404, "not found")
        return 404

    # ---- POST routes ----
    def _handle_post(self, path: str, body: dict) -> int:
        if path == "/api/auth/register":
            login = str(body.get("login", "")).strip()
            password = str(body.get("password", ""))
            user = STATE.create_user(login, password)
            session = STATE.authenticate(login, password)
            json_response(self, 201, {"ok": True, "token": session.token, "user": user.public()})
            return 201
        if path == "/api/auth/login":
            login = str(body.get("login", "")).strip()
            password = str(body.get("password", ""))
            session = STATE.authenticate(login, password)
            user = STATE.users[session.user_id]
            json_response(self, 200, {"ok": True, "token": session.token, "user": user.public()})
            return 200

        # authenticated routes
        if path == "/api/matchmaking/join":
            user = self._auth_user_required()
            res = STATE.join_queue(user.id)
            json_response(self, 200, {"ok": True, **res})
            return 200
        if path == "/api/matchmaking/leave":
            user = self._auth_user_required()
            STATE.leave_queue(user.id)
            json_response(self, 200, {"ok": True, "queued": False})
            return 200

        parts = [p for p in path.split("/") if p]
        # /api/matches/{id}/...
        if len(parts) >= 3 and parts[0] == "api" and parts[1] == "matches":
            match_id = parts[2]
            user = self._auth_user_required()
            action = parts[3] if len(parts) > 3 else ""
            if action == "move":
                res = STATE.make_move(match_id, user.id, str(body.get("from", "")), str(body.get("to", "")))
                json_response(self, 200, res)
                return 200
            if action == "ability":
                # /api/matches/{id}/ability/use or /discard
                sub = parts[4] if len(parts) > 4 else ""
                instance_id = str(body.get("instance_id", ""))
                if sub == "use":
                    res = STATE.use_ability(match_id, user.id, instance_id)
                    json_response(self, 200, res)
                    return 200
                if sub == "discard":
                    res = STATE.discard_ability(match_id, user.id, instance_id)
                    json_response(self, 200, res)
                    return 200
                self._send_error_json(404, "unknown ability action")
                return 404
            if action == "end-ability-phase":
                res = STATE.end_ability_phase(match_id, user.id)
                json_response(self, 200, res)
                return 200
            if action == "resign":
                res = STATE.resign(match_id, user.id)
                json_response(self, 200, res)
                return 200
            if action == "presence":
                connected = bool(body.get("connected", True))
                res = STATE.mark_presence(match_id, user.id, connected)
                json_response(self, 200, res)
                return 200

        # admin/moderator minimal action
        if path == "/api/admin/ban":
            user = self._auth_user_required()
            if user.role != "moderator":
                raise PermissionError("moderator role required")
            login = str(body.get("login", "")).strip().lower()
            target_id = STATE.users_by_login.get(login)
            if not target_id:
                raise KeyError("user not found")
            STATE.users[target_id].banned = True
            json_response(self, 200, {"ok": True, "banned": login})
            return 200

        self._send_error_json(404, "not found")
        return 404

# -----------------------------
# Server entrypoint
# -----------------------------


def run_server(host: str = HOST, port: int = PORT) -> None:
    server = ThreadingHTTPServer((host, port), SimpleHandler)
    print(f"Starting More than Chess server on {host}:{port}...", flush=True)
    print("Endpoints: GET /health / /api/info /api/abilities /api/me /api/matches/{id}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    run_server()
