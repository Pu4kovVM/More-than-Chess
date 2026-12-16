# -*- coding: utf-8 -*-
"""Chess rules and board logic for More than Chess.

Board coordinates use (row, col) with row 0 at the top (black back rank, rank 8)
and row 7 at the bottom (white back rank, rank 1). Columns 0..7 map to files a..h.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

WHITE = "white"
BLACK = "black"

FILES = "abcdefgh"
RANKS = "87654321"

UNICODE_PIECES = {
    (WHITE, "K"): "♔",
    (WHITE, "Q"): "♕",
    (WHITE, "R"): "♖",
    (WHITE, "B"): "♗",
    (WHITE, "N"): "♘",
    (WHITE, "P"): "♙",
    (BLACK, "K"): "♚",
    (BLACK, "Q"): "♛",
    (BLACK, "R"): "♜",
    (BLACK, "B"): "♝",
    (BLACK, "N"): "♞",
    (BLACK, "P"): "♟",
}

PIECE_VALUES = {"K": 0, "Q": 9, "R": 5, "B": 3, "N": 3, "P": 1}


def opposite(color: str) -> str:
    if color not in (WHITE, BLACK):
        raise ValueError(f"Invalid color: {color}")
    return BLACK if color == WHITE else WHITE


def in_bounds(row: int, col: int) -> bool:
    return 0 <= row < 8 and 0 <= col < 8


def sq_to_alg(row: int, col: int) -> str:
    return f"{FILES[col]}{8 - row}"


def alg_to_sq(square: str) -> tuple[int, int]:
    if len(square) != 2 or square[0] not in FILES or square[1] not in "12345678":
        raise ValueError(f"Invalid square: {square}")
    col = FILES.index(square[0])
    row = 8 - int(square[1])
    return row, col


@dataclass(frozen=True)
class Piece:
    color: str
    kind: str  # K,Q,R,B,N,P

    def __post_init__(self) -> None:
        if self.color not in (WHITE, BLACK):
            raise ValueError(f"Invalid piece color: {self.color}")
        if self.kind not in PIECE_VALUES:
            raise ValueError(f"Invalid piece kind: {self.kind}")

    @property
    def symbol(self) -> str:
        return UNICODE_PIECES[(self.color, self.kind)]

    @property
    def name(self) -> str:
        names = {"K": "king", "Q": "queen", "R": "rook", "B": "bishop", "N": "knight", "P": "pawn"}
        return names[self.kind]


@dataclass(frozen=True)
class Move:
    start: tuple[int, int]
    end: tuple[int, int]
    promotion: str | None = None
    is_castling: bool = False
    is_en_passant: bool = False
    captured: Piece | None = None
    captured_square: tuple[int, int] | None = None

    def to_uci(self) -> str:
        s = sq_to_alg(*self.start) + sq_to_alg(*self.end)
        if self.promotion:
            s += self.promotion.lower()
        return s


class Match:
    """Compatibility wrapper exposing force_skip_turn for the engine-driven game state."""

    def __init__(self, state, engine):
        self.state = state
        self.engine = engine

    @property
    def current_turn(self) -> str:
        return self.state.active_color

    @current_turn.setter
    def current_turn(self, value: str) -> None:
        self.state.active_color = value
        self.state.board.turn = value

    def force_skip_turn(self, reason: str = "manual"):
        return self.engine.force_skip_turn(self.state, reason=reason)


class Board:
    def __init__(self) -> None:
        self.grid: list[list[Piece | None]] = [[None for _ in range(8)] for _ in range(8)]
        self.turn: str = WHITE
        self.castling_rights: dict[str, bool] = {
            "K": True,  # white king side
            "Q": True,  # white queen side
            "k": True,  # black king side
            "q": True,  # black queen side
        }
        self.en_passant: tuple[int, int] | None = None
        self.halfmove_clock: int = 0
        self.fullmove_number: int = 1
        self._history: list[dict] = []

    @classmethod
    def initial(cls) -> "Board":
        board = cls()
        board.setup_initial()
        return board

    def setup_initial(self) -> None:
        self.grid = [[None for _ in range(8)] for _ in range(8)]
        placement = [
            (BLACK, 0, ["R", "N", "B", "Q", "K", "B", "N", "R"]),
            (BLACK, 1, ["P"] * 8),
            (WHITE, 6, ["P"] * 8),
            (WHITE, 7, ["R", "N", "B", "Q", "K", "B", "N", "R"]),
        ]
        for color, row, kinds in placement:
            for col, kind in enumerate(kinds):
                self.grid[row][col] = Piece(color, kind)
        self.turn = WHITE
        self.castling_rights = {"K": True, "Q": True, "k": True, "q": True}
        self.en_passant = None
        self.halfmove_clock = 0
        self.fullmove_number = 1
        self._history = []

    def copy(self) -> "Board":
        b = Board()
        b.grid = [row[:] for row in self.grid]
        b.turn = self.turn
        b.castling_rights = dict(self.castling_rights)
        b.en_passant = self.en_passant
        b.halfmove_clock = self.halfmove_clock
        b.fullmove_number = self.fullmove_number
        b._history = [dict(h) for h in self._history]
        return b

    def get(self, row: int, col: int) -> Piece | None:
        if not in_bounds(row, col):
            raise ValueError(f"Out of bounds: {(row, col)}")
        return self.grid[row][col]

    def set(self, row: int, col: int, piece: Piece | None) -> None:
        if not in_bounds(row, col):
            raise ValueError(f"Out of bounds: {(row, col)}")
        self.grid[row][col] = piece

    def find_king(self, color: str) -> tuple[int, int] | None:
        for r in range(8):
            for c in range(8):
                p = self.grid[r][c]
                if p and p.color == color and p.kind == "K":
                    return (r, c)
        return None

    def pieces(self, color: str | None = None) -> Iterable[tuple[tuple[int, int], Piece]]:
        for r in range(8):
            for c in range(8):
                p = self.grid[r][c]
                if p and (color is None or p.color == color):
                    yield (r, c), p

    def is_square_attacked(self, row: int, col: int, by_color: str) -> bool:
        # Pawns
        pawn_dir = -1 if by_color == WHITE else 1  # direction pawns move forward
        # A pawn of by_color attacks (row,col) from row - pawn_dir? Wait:
        # White pawns move up (row decreases), so white pawn on (row+1, col±1) attacks (row,col)
        # That means source = row - pawn_dir? pawn_dir for white is -1, so row - (-1)=row+1. Yes.
        for dc in (-1, 1):
            sr, sc = row - pawn_dir, col - dc
            if in_bounds(sr, sc):
                p = self.grid[sr][sc]
                if p and p.color == by_color and p.kind == "P":
                    return True

        # Knights
        for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]:
            rr, cc = row + dr, col + dc
            if in_bounds(rr, cc):
                p = self.grid[rr][cc]
                if p and p.color == by_color and p.kind == "N":
                    return True

        # Kings (adjacent)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                rr, cc = row + dr, col + dc
                if in_bounds(rr, cc):
                    p = self.grid[rr][cc]
                    if p and p.color == by_color and p.kind == "K":
                        return True

        # Sliding pieces (bishops/rooks/queens)
        directions = [
            (-1, 0, "RQ"),
            (1, 0, "RQ"),
            (0, -1, "RQ"),
            (0, 1, "RQ"),
            (-1, -1, "BQ"),
            (-1, 1, "BQ"),
            (1, -1, "BQ"),
            (1, 1, "BQ"),
        ]
        for dr, dc, kinds in directions:
            rr, cc = row + dr, col + dc
            while in_bounds(rr, cc):
                p = self.grid[rr][cc]
                if p:
                    if p.color == by_color and p.kind in kinds:
                        return True
                    break
                rr += dr
                cc += dc

        return False

    def in_check(self, color: str) -> bool:
        king_pos = self.find_king(color)
        if king_pos is None:
            # No king means "in check" in a practical sense; shouldn't happen in normal play.
            return False
        return self.is_square_attacked(king_pos[0], king_pos[1], opposite(color))

    def _pseudo_moves_from(self, row: int, col: int) -> list[Move]:
        piece = self.grid[row][col]
        if piece is None:
            return []
        if piece.kind == "P":
            return self._pawn_moves(row, col, piece)
        if piece.kind == "N":
            return self._knight_moves(row, col, piece)
        if piece.kind in ("B", "R", "Q"):
            return self._sliding_moves(row, col, piece)
        if piece.kind == "K":
            return self._king_moves(row, col, piece)
        return []

    def _pawn_moves(self, row: int, col: int, piece: Piece) -> list[Move]:
        moves: list[Move] = []
        direction = -1 if piece.color == WHITE else 1
        start_row = 6 if piece.color == WHITE else 1
        promotion_row = 0 if piece.color == WHITE else 7

        # Forward one
        r1 = row + direction
        if in_bounds(r1, col) and self.grid[r1][col] is None:
            moves.extend(self._pawn_advance_moves((row, col), (r1, col), promotion_row))
            # Forward two
            r2 = row + 2 * direction
            if row == start_row and in_bounds(r2, col) and self.grid[r2][col] is None:
                moves.append(Move((row, col), (r2, col)))

        # Captures
        for dc in (-1, 1):
            rr, cc = row + direction, col + dc
            if not in_bounds(rr, cc):
                continue
            target = self.grid[rr][cc]
            if target and target.color != piece.color:
                for m in self._pawn_advance_moves((row, col), (rr, cc), promotion_row):
                    moves.append(Move(m.start, m.end, m.promotion, captured=target, captured_square=(rr, cc)))

        # En passant
        if self.en_passant is not None:
            ep_r, ep_c = self.en_passant
            if ep_r == row + direction and abs(ep_c - col) == 1:
                # The captured pawn is behind the en-passant square
                cap_r = row
                cap_c = ep_c
                captured = self.grid[cap_r][cap_c]
                if captured and captured.color != piece.color and captured.kind == "P":
                    moves.append(Move((row, col), (ep_r, ep_c), is_en_passant=True, captured=captured, captured_square=(cap_r, cap_c)))

        return moves

    def _pawn_advance_moves(self, start: tuple[int, int], end: tuple[int, int], promotion_row: int) -> list[Move]:
        if end[0] == promotion_row:
            return [Move(start, end, promotion=p) for p in ("Q", "R", "B", "N")]
        return [Move(start, end)]

    def _knight_moves(self, row: int, col: int, piece: Piece) -> list[Move]:
        moves: list[Move] = []
        for dr, dc in [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]:
            rr, cc = row + dr, col + dc
            if not in_bounds(rr, cc):
                continue
            target = self.grid[rr][cc]
            if target is None or target.color != piece.color:
                moves.append(Move((row, col), (rr, cc), captured=target, captured_square=(rr, cc) if target else None))
        return moves

    def _sliding_moves(self, row: int, col: int, piece: Piece) -> list[Move]:
        moves: list[Move] = []
        dirs: list[tuple[int, int]] = []
        if piece.kind in ("B", "Q"):
            dirs.extend([(-1, -1), (-1, 1), (1, -1), (1, 1)])
        if piece.kind in ("R", "Q"):
            dirs.extend([(-1, 0), (1, 0), (0, -1), (0, 1)])
        for dr, dc in dirs:
            rr, cc = row + dr, col + dc
            while in_bounds(rr, cc):
                target = self.grid[rr][cc]
                if target is None:
                    moves.append(Move((row, col), (rr, cc)))
                else:
                    if target.color != piece.color:
                        moves.append(Move((row, col), (rr, cc), captured=target, captured_square=(rr, cc)))
                    break
                rr += dr
                cc += dc
        return moves

    def _king_moves(self, row: int, col: int, piece: Piece) -> list[Move]:
        moves: list[Move] = []
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                rr, cc = row + dr, col + dc
                if not in_bounds(rr, cc):
                    continue
                target = self.grid[rr][cc]
                if target is None or target.color != piece.color:
                    moves.append(Move((row, col), (rr, cc), captured=target, captured_square=(rr, cc) if target else None))

        # Castling
        moves.extend(self._castling_moves(row, col, piece))
        return moves

    def _castling_moves(self, row: int, col: int, piece: Piece) -> list[Move]:
        if piece.kind != "K":
            return []
        if self.in_check(piece.color):
            return []
        moves: list[Move] = []
        home_row = 7 if piece.color == WHITE else 0
        if (row, col) != (home_row, 4):
            return []

        enemy = opposite(piece.color)
        if piece.color == WHITE:
            king_side_right = self.castling_rights.get("K", False)
            queen_side_right = self.castling_rights.get("Q", False)
        else:
            king_side_right = self.castling_rights.get("k", False)
            queen_side_right = self.castling_rights.get("q", False)

        # King side: e1-g1 (4->6), rook h1 (7->5)
        if king_side_right:
            rook = self.grid[home_row][7]
            if rook and rook.color == piece.color and rook.kind == "R":
                if self.grid[home_row][5] is None and self.grid[home_row][6] is None:
                    if not self.is_square_attacked(home_row, 5, enemy) and not self.is_square_attacked(home_row, 6, enemy):
                        moves.append(Move((row, col), (home_row, 6), is_castling=True))
        # Queen side: e1-c1 (4->2), rook a1 (0->3)
        if queen_side_right:
            rook = self.grid[home_row][0]
            if rook and rook.color == piece.color and rook.kind == "R":
                if self.grid[home_row][1] is None and self.grid[home_row][2] is None and self.grid[home_row][3] is None:
                    if not self.is_square_attacked(home_row, 3, enemy) and not self.is_square_attacked(home_row, 2, enemy):
                        moves.append(Move((row, col), (home_row, 2), is_castling=True))
        return moves

    def legal_moves(self, color: str | None = None) -> list[Move]:
        color = color or self.turn
        legal: list[Move] = []
        for (r, c), piece in self.pieces(color):
            for move in self._pseudo_moves_from(r, c):
                if self._is_legal_move(move, color):
                    legal.append(move)
        return legal

    def legal_moves_from(self, row: int, col: int) -> list[Move]:
        piece = self.grid[row][col]
        if piece is None or piece.color != self.turn:
            # Still allow querying by piece color if caller wants; but default to turn.
            # If piece exists but not current turn, return empty for UI safety.
            return [] if piece is None else [m for m in self.legal_moves(piece.color) if m.start == (row, col)]
        return [m for m in self.legal_moves(piece.color) if m.start == (row, col)]

    def legal_moves_from_square(self, row: int, col: int, color: str | None = None) -> list[Move]:
        color = color or self.turn
        piece = self.grid[row][col]
        if piece is None or piece.color != color:
            return []
        result = []
        for move in self._pseudo_moves_from(row, col):
            if self._is_legal_move(move, color):
                result.append(move)
        return result

    def _is_legal_move(self, move: Move, color: str) -> bool:
        b2 = self.copy()
        b2._apply_move_unchecked(move)
        return not b2.in_check(color)

    def _apply_move_unchecked(self, move: Move) -> None:
        piece = self.grid[move.start[0]][move.start[1]]
        if piece is None:
            raise ValueError("No piece at move start")
        start_r, start_c = move.start
        end_r, end_c = move.end
        target = self.grid[end_r][end_c]

        # Update halfmove clock
        if piece.kind == "P" or target is not None or move.is_en_passant:
            self.halfmove_clock = 0
        else:
            self.halfmove_clock += 1

        # Update castling rights when king/rook moves or rook captured
        self._update_castling_rights_on_move(start_r, start_c, end_r, end_c, piece, target)

        # Clear en passant by default; set if double pawn push
        old_ep = self.en_passant
        self.en_passant = None

        # Move piece
        self.grid[start_r][start_c] = None

        # Handle en passant capture
        if move.is_en_passant:
            cap_r, cap_c = move.captured_square if move.captured_square else (start_r, end_c)
            self.grid[cap_r][cap_c] = None

        # Place moving piece (with promotion if any)
        placed = piece
        if move.promotion:
            placed = Piece(piece.color, move.promotion)
        elif piece.kind == "P" and ((piece.color == WHITE and end_r == 0) or (piece.color == BLACK and end_r == 7)):
            # Auto-promote to queen if not specified
            placed = Piece(piece.color, "Q")
        self.grid[end_r][end_c] = placed

        # Handle castling rook move
        if move.is_castling:
            if end_c == 6:  # king side
                rook = self.grid[end_r][7]
                self.grid[end_r][7] = None
                self.grid[end_r][5] = rook
            elif end_c == 2:  # queen side
                rook = self.grid[end_r][0]
                self.grid[end_r][0] = None
                self.grid[end_r][3] = rook

        # Set en passant square on double pawn push
        if piece.kind == "P" and abs(end_r - start_r) == 2:
            self.en_passant = ((start_r + end_r) // 2, start_c)

        # Turn / move number
        if piece.color == BLACK:
            self.fullmove_number += 1
        self.turn = opposite(piece.color)

        self._history.append({
            "move": move,
            "piece": piece,
            "captured": move.captured if move.captured is not None else target,
            "captured_square": move.captured_square,
            "castling_rights": None,  # not needed since we copy for legality; kept simple
            "en_passant_before": old_ep,
            "halfmove_clock_before": None,
        })

    def _update_castling_rights_on_move(
        self, start_r: int, start_c: int, end_r: int, end_c: int, piece: Piece, target: Piece | None
    ) -> None:
        # Moving king removes both rights
        if piece.kind == "K":
            if piece.color == WHITE:
                self.castling_rights["K"] = False
                self.castling_rights["Q"] = False
            else:
                self.castling_rights["k"] = False
                self.castling_rights["q"] = False

        # Moving rook removes that side's right
        if piece.kind == "R":
            if (start_r, start_c) == (7, 0):
                self.castling_rights["Q"] = False
            elif (start_r, start_c) == (7, 7):
                self.castling_rights["K"] = False
            elif (start_r, start_c) == (0, 0):
                self.castling_rights["q"] = False
            elif (start_r, start_c) == (0, 7):
                self.castling_rights["k"] = False

        # Capturing a rook on its home square removes that right
        if target and target.kind == "R":
            if (end_r, end_c) == (7, 0):
                self.castling_rights["Q"] = False
            elif (end_r, end_c) == (7, 7):
                self.castling_rights["K"] = False
            elif (end_r, end_c) == (0, 0):
                self.castling_rights["q"] = False
            elif (end_r, end_c) == (0, 7):
                self.castling_rights["k"] = False

    def move(self, start: tuple[int, int] | str, end: tuple[int, int] | str, promotion: str | None = None) -> Move:
        start_sq = alg_to_sq(start) if isinstance(start, str) else start
        end_sq = alg_to_sq(end) if isinstance(end, str) else end
        if not in_bounds(*start_sq) or not in_bounds(*end_sq):
            raise ValueError("Move out of bounds")

        piece = self.grid[start_sq[0]][start_sq[1]]
        if piece is None:
            raise ValueError("No piece at source square")
        if piece.color != self.turn:
            raise ValueError("Not this piece's turn")

        candidates = [m for m in self.legal_moves_from_square(start_sq[0], start_sq[1], piece.color) if m.end == end_sq]
        if not candidates:
            raise ValueError("Illegal move")

        chosen: Move | None = None
        if piece.kind == "P" and ((piece.color == WHITE and end_sq[0] == 0) or (piece.color == BLACK and end_sq[0] == 7)):
            # Promotion required
            promo = (promotion or "Q").upper()
            if promo not in ("Q", "R", "B", "N"):
                raise ValueError("Invalid promotion piece")
            for m in candidates:
                if m.promotion == promo:
                    chosen = m
                    break
            if chosen is None:
                raise ValueError("Invalid promotion move")
        else:
            # Non-promotion; prefer exact non-promotion match
            for m in candidates:
                if m.promotion is None:
                    chosen = m
                    break
            if chosen is None:
                chosen = candidates[0]

        # Rebuild chosen with captured info is already in move; apply
        self._apply_move_unchecked(chosen)
        return chosen

    def is_checkmate(self, color: str | None = None) -> bool:
        color = color or self.turn
        return self.in_check(color) and len(self.legal_moves(color)) == 0

    def is_stalemate(self, color: str | None = None) -> bool:
        color = color or self.turn
        return (not self.in_check(color)) and len(self.legal_moves(color)) == 0

    def is_game_over(self) -> bool:
        return self.is_checkmate(self.turn) or self.is_stalemate(self.turn)

    def game_result(self) -> str:
        """Return 'white_wins', 'black_wins', 'stalemate', or 'ongoing'."""
        if self.is_checkmate(self.turn):
            return "white_wins" if self.turn == BLACK else "black_wins"
        if self.is_stalemate(self.turn):
            return "stalemate"
        return "ongoing"

    def status_text(self) -> str:
        if self.is_checkmate(self.turn):
            winner = "White" if self.turn == BLACK else "Black"
            return f"Checkmate. {winner} wins."
        if self.is_stalemate(self.turn):
            return "Stalemate. Draw."
        if self.in_check(self.turn):
            side = "White" if self.turn == WHITE else "Black"
            return f"{side} is in check."
        side = "White" if self.turn == WHITE else "Black"
        return f"{side} to move."

    def to_unicode_board(self) -> list[list[str]]:
        rows: list[list[str]] = []
        for r in range(8):
            row: list[str] = []
            for c in range(8):
                p = self.grid[r][c]
                row.append(p.symbol if p else ".")
            rows.append(row)
        return rows

    def to_ascii(self) -> str:
        lines = []
        for r in range(8):
            parts = [str(8 - r)]
            for c in range(8):
                p = self.grid[r][c]
                parts.append(p.symbol if p else ".")
            lines.append(" ".join(parts))
        lines.append("  a b c d e f g h")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        board_rows = []
        for r in range(8):
            row = []
            for c in range(8):
                p = self.grid[r][c]
                row.append({"color": p.color, "kind": p.kind} if p else None)
            board_rows.append(row)
        return {
            "board": board_rows,
            "turn": self.turn,
            "castling_rights": dict(self.castling_rights),
            "en_passant": list(self.en_passant) if self.en_passant else None,
            "halfmove_clock": self.halfmove_clock,
            "fullmove_number": self.fullmove_number,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Board":
        b = cls()
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        for r, row in enumerate(data["board"]):
            for c, cell in enumerate(row):
                if cell:
                    b.grid[r][c] = Piece(cell["color"], cell["kind"])
        b.turn = data.get("turn", WHITE)
        rights = data.get("castling_rights", {})
        b.castling_rights = {"K": bool(rights.get("K")), "Q": bool(rights.get("Q")), "k": bool(rights.get("k")), "q": bool(rights.get("q"))}
        ep = data.get("en_passant")
        b.en_passant = tuple(ep) if ep else None
        b.halfmove_clock = int(data.get("halfmove_clock", 0))
        b.fullmove_number = int(data.get("fullmove_number", 1))
        b._history = []
        return b
