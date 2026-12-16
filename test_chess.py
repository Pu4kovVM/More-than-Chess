# -*- coding: utf-8 -*-
import json
import os
import tempfile
import unittest

from chess_logic import Board, Piece, WHITE, BLACK, alg_to_sq, sq_to_alg, Match
from abilities import AbilityEngine, AbilityManager, GameState


class TestChessLogic(unittest.TestCase):
    def test_initial_setup(self):
        b = Board.initial()
        self.assertEqual(b.turn, WHITE)
        self.assertIsNotNone(b.get(7, 4))
        self.assertEqual(b.get(7, 4).kind, "K")
        self.assertEqual(b.get(7, 4).color, WHITE)
        self.assertEqual(b.get(0, 4).kind, "K")
        self.assertEqual(b.get(0, 4).color, BLACK)
        self.assertEqual(b.get(6, 0).kind, "P")
        self.assertEqual(b.get(1, 7).kind, "P")

    def test_pawn_moves_initial(self):
        b = Board.initial()
        moves = b.legal_moves_from_square(*alg_to_sq("e2"))
        targets = sorted(sq_to_alg(*m.end) for m in moves)
        self.assertEqual(targets, ["e3", "e4"])

    def test_knight_moves_initial(self):
        b = Board.initial()
        moves = b.legal_moves_from_square(*alg_to_sq("g1"))
        targets = sorted(sq_to_alg(*m.end) for m in moves)
        self.assertEqual(targets, ["f3", "h3"])

    def test_illegal_move_rejected(self):
        b = Board.initial()
        with self.assertRaises(ValueError):
            b.move("e2", "e5")

    def test_turn_alternation(self):
        b = Board.initial()
        b.move("e2", "e4")
        self.assertEqual(b.turn, BLACK)
        b.move("e7", "e5")
        self.assertEqual(b.turn, WHITE)

    def test_capture(self):
        b = Board.initial()
        b.move("e2", "e4")
        b.move("d7", "d5")
        move = b.move("e4", "d5")
        self.assertIsNotNone(move.captured)
        self.assertEqual(move.captured.kind, "P")
        self.assertEqual(b.get(*alg_to_sq("d5")).color, WHITE)

    def test_check_detection(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("e7"), Piece(BLACK, "R"))
        b.turn = WHITE
        b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
        self.assertTrue(b.in_check(WHITE))
        self.assertFalse(b.in_check(BLACK))

    def test_cannot_move_into_check(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("a2"), Piece(BLACK, "R"))
        b.turn = WHITE
        b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
        # King cannot move to d1/d2/e2/f2/f1? a2 rook attacks rank 2 and a-file partially
        # a2 attacks a1,a3-a8 and b2-h2
        moves = b.legal_moves_from_square(*alg_to_sq("e1"))
        targets = {sq_to_alg(*m.end) for m in moves}
        self.assertNotIn("e2", targets)
        self.assertNotIn("d2", targets)
        self.assertNotIn("f2", targets)
        self.assertIn("d1", targets)
        self.assertIn("f1", targets)

    def test_checkmate_fools_mate(self):
        b = Board.initial()
        b.move("f2", "f3")
        b.move("e7", "e5")
        b.move("g2", "g4")
        b.move("d8", "h4")
        self.assertTrue(b.is_checkmate(WHITE))
        self.assertEqual(b.game_result(), "black_wins")

    def test_stalemate(self):
        # Classic stalemate position: black king in corner, white queen blocks
        b = Board()
        b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("c7"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("b6"), Piece(WHITE, "Q"))
        b.turn = BLACK
        b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
        self.assertFalse(b.in_check(BLACK))
        self.assertEqual(len(b.legal_moves(BLACK)), 0)
        self.assertTrue(b.is_stalemate(BLACK))
        self.assertEqual(b.game_result(), "stalemate")

    def test_castling_kingside(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("h1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": True, "Q": False, "k": False, "q": False}
        moves = b.legal_moves_from_square(*alg_to_sq("e1"))
        targets = {sq_to_alg(*m.end) for m in moves}
        self.assertIn("g1", targets)
        b.move("e1", "g1")
        self.assertEqual(b.get(*alg_to_sq("g1")).kind, "K")
        self.assertEqual(b.get(*alg_to_sq("f1")).kind, "R")
        self.assertIsNone(b.get(*alg_to_sq("h1")))

    def test_castling_blocked_by_check(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("h1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "R"))  # attacks e-file
        b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": True, "Q": False, "k": False, "q": False}
        moves = b.legal_moves_from_square(*alg_to_sq("e1"))
        targets = {sq_to_alg(*m.end) for m in moves}
        self.assertNotIn("g1", targets)

    def test_en_passant(self):
        b = Board.initial()
        b.move("e2", "e4")
        b.move("a7", "a6")
        b.move("e4", "e5")
        b.move("d7", "d5")  # double push, enables en passant
        moves = b.legal_moves_from_square(*alg_to_sq("e5"))
        targets = {sq_to_alg(*m.end) for m in moves}
        self.assertIn("d6", targets)
        b.move("e5", "d6")
        self.assertIsNone(b.get(*alg_to_sq("d5")))  # captured pawn removed
        self.assertEqual(b.get(*alg_to_sq("d6")).kind, "P")
        self.assertEqual(b.get(*alg_to_sq("d6")).color, WHITE)

    def test_promotion(self):
        b = Board()
        b.set(*alg_to_sq("e7"), Piece(WHITE, "P"))
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
        b.move("e7", "e8", promotion="Q")
        self.assertEqual(b.get(*alg_to_sq("e8")).kind, "Q")
        self.assertEqual(b.get(*alg_to_sq("e8")).color, WHITE)

    def test_serialization_roundtrip(self):
        b = Board.initial()
        b.move("e2", "e4")
        b.move("c7", "c5")
        data = b.to_dict()
        b2 = Board.from_dict(data)
        self.assertEqual(b2.turn, b.turn)
        self.assertEqual(b2.to_ascii(), b.to_ascii())
        self.assertEqual(b2.castling_rights, b.castling_rights)

    def test_full_game_state_serialization_roundtrip(self):
        engine = AbilityEngine(AbilityManager())
        state = engine.start_new_game()
        # mutate state to cover more fields than initial position
        state.white_time_sec = 123.5
        state.black_time_sec = 456.0
        state.turn_phase = "move"
        state.reset_used_this_turn = False
        state.ability_used_this_turn = True
        state.pending_replacements[WHITE] = [0]
        state.used_ability_slot[WHITE] = 0
        state.skip_next_turn[BLACK] = True
        state.timer_speed_multiplier[BLACK] = 2.0
        state.timer_speed_turns_left[BLACK] = 1
        state.frozen_squares[BLACK] = [{"pos": [1, 4], "turns_left": 1}]
        state.king_shield_turns_left[WHITE] = 1
        state.extra_moves_left[WHITE] = 0
        state.double_move_piece[WHITE] = {"pos": [6, 4], "pieceType": "P", "moves_left": 1}
        state.status_message = "Test status"
        state.board.move("e2", "e4")
        state.active_color = state.board.turn

        data = state.to_dict()
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "save.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
        restored = GameState.from_dict(loaded)

        self.assertEqual(restored.to_dict(), data)
        self.assertEqual(restored.board.to_ascii(), state.board.to_ascii())
        self.assertEqual(restored.active_color, state.active_color)
        self.assertEqual(restored.turn_phase, state.turn_phase)
        self.assertEqual([a.ability_id for a in restored.white_hand], [a.ability_id for a in state.white_hand])
        self.assertEqual([a.ability_id for a in restored.black_hand], [a.ability_id for a in state.black_hand])
        self.assertEqual(restored.white_time_sec, state.white_time_sec)
        self.assertEqual(restored.black_time_sec, state.black_time_sec)
        self.assertEqual(restored.skip_next_turn, state.skip_next_turn)
        self.assertEqual(restored.timer_speed_multiplier, state.timer_speed_multiplier)
        self.assertEqual(restored.timer_speed_turns_left, state.timer_speed_turns_left)
        self.assertEqual(restored.frozen_squares, state.frozen_squares)
        self.assertEqual(restored.king_shield_turns_left, state.king_shield_turns_left)
        self.assertEqual(restored.double_move_piece, state.double_move_piece)
        self.assertEqual(restored.pending_replacements, state.pending_replacements)
        self.assertEqual(restored.used_ability_slot, state.used_ability_slot)

    def test_castling_queenside(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("a1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": False, "Q": True, "k": False, "q": False}
        moves = b.legal_moves_from_square(*alg_to_sq("e1"))
        self.assertIn("c1", {sq_to_alg(*m.end) for m in moves})
        b.move("e1", "c1")
        self.assertEqual(b.get(*alg_to_sq("c1")).kind, "K")
        self.assertEqual(b.get(*alg_to_sq("d1")).kind, "R")
        self.assertIsNone(b.get(*alg_to_sq("a1")))

    def test_castling_not_allowed_if_king_moved(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("h1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": True, "Q": False, "k": False, "q": False}
        b.move("e1", "f1")
        b.move("e8", "d8")
        b.move("f1", "e1")
        b.move("d8", "e8")
        # rights cleared by king move
        targets = {sq_to_alg(*m.end) for m in b.legal_moves_from_square(*alg_to_sq("e1"))}
        self.assertNotIn("g1", targets)

    def test_castling_not_allowed_if_rook_moved(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("h1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": True, "Q": False, "k": False, "q": False}
        b.move("h1", "h2")
        b.move("e8", "d8")
        b.move("h2", "h1")
        b.move("d8", "e8")
        targets = {sq_to_alg(*m.end) for m in b.legal_moves_from_square(*alg_to_sq("e1"))}
        self.assertNotIn("g1", targets)

    def test_castling_not_allowed_through_check(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("h1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("f8"), Piece(BLACK, "R"))  # attacks f1 square
        b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": True, "Q": False, "k": False, "q": False}
        targets = {sq_to_alg(*m.end) for m in b.legal_moves_from_square(*alg_to_sq("e1"))}
        self.assertNotIn("g1", targets)

    def test_castling_not_allowed_when_squares_occupied(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("h1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("g1"), Piece(WHITE, "N"))  # blocks
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": True, "Q": False, "k": False, "q": False}
        targets = {sq_to_alg(*m.end) for m in b.legal_moves_from_square(*alg_to_sq("e1"))}
        self.assertNotIn("g1", targets)

    def test_en_passant_only_next_move(self):
        b = Board.initial()
        b.move("e2", "e4")
        b.move("a7", "a6")
        b.move("e4", "e5")
        b.move("d7", "d5")  # enables en passant
        # white makes another move instead
        b.move("a2", "a3")
        b.move("a6", "a5")
        moves = b.legal_moves_from_square(*alg_to_sq("e5"))
        targets = {sq_to_alg(*m.end) for m in moves}
        self.assertNotIn("d6", targets)

    def test_en_passant_capture_removes_pawn_and_places_attacker(self):
        b = Board.initial()
        b.move("e2", "e4")
        b.move("h7", "h6")
        b.move("e4", "e5")
        b.move("d7", "d5")
        b.move("e5", "d6")
        self.assertIsNone(b.get(*alg_to_sq("d5")))
        self.assertEqual(b.get(*alg_to_sq("d6")).color, WHITE)
        self.assertEqual(b.get(*alg_to_sq("d6")).kind, "P")

    def test_promotion_choices(self):
        for promo in ("Q", "R", "B", "N"):
            b = Board()
            b.set(*alg_to_sq("e7"), Piece(WHITE, "P"))
            b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
            b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
            b.turn = WHITE
            b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
            b.move("e7", "e8", promotion=promo)
            self.assertEqual(b.get(*alg_to_sq("e8")).kind, promo)
            self.assertEqual(b.get(*alg_to_sq("e8")).color, WHITE)

    def test_move_leaving_king_in_check_rejected(self):
        b = Board()
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e2"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "R"))
        b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
        b.turn = WHITE
        b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
        # moving rook away exposes king on e-file
        with self.assertRaises(ValueError):
            b.move("e2", "a2")

    def test_checkmate_game_result(self):
        b = Board.initial()
        b.move("f2", "f3")
        b.move("e7", "e5")
        b.move("g2", "g4")
        b.move("d8", "h4")
        self.assertTrue(b.is_checkmate(WHITE))
        self.assertEqual(b.game_result(), "black_wins")
        self.assertIn("Checkmate", b.status_text())

    def test_stalemate_game_result_draw(self):
        b = Board()
        b.set(*alg_to_sq("a8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("c7"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("b6"), Piece(WHITE, "Q"))
        b.turn = BLACK
        b.castling_rights = {"K": False, "Q": False, "k": False, "q": False}
        self.assertTrue(b.is_stalemate(BLACK))
        self.assertEqual(b.game_result(), "stalemate")
        self.assertIn("Stalemate", b.status_text())

    def test_serialization_restore_after_crash_like_flow(self):
        b = Board.initial()
        b.move("e2", "e4")
        b.move("e7", "e5")
        b.move("g1", "f3")
        snapshot = b.to_dict()
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "crash_save.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(snapshot, f, ensure_ascii=False)
            # mutate in-memory state as if game continued then crashed
            b.move("b8", "c6")
            b.move("f1", "c4")
            self.assertNotEqual(b.to_ascii(), Board.from_dict(snapshot).to_ascii())
            with open(path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
        restored = Board.from_dict(loaded)
        self.assertEqual(restored.to_dict(), snapshot)
        self.assertEqual(restored.to_ascii(), Board.from_dict(snapshot).to_ascii())
        # after e2e4 (white), e7e5 (black), g1f3 (white) it's black's turn
        self.assertEqual(restored.turn, BLACK)
        restored.move("b8", "c6")
        self.assertEqual(restored.get(*alg_to_sq("c6")).kind, "N")


if __name__ == "__main__":
    unittest.main()


if __name__ == "__main__":
    unittest.main()
