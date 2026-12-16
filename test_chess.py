import unittest

from chess_logic import Board, Piece, WHITE, BLACK, alg_to_sq, sq_to_alg, Match
from abilities import AbilityEngine, AbilityManager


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


if __name__ == "__main__":
    unittest.main()


    def test_force_skip_turn_via_match_wrapper(self):
        engine = AbilityEngine(AbilityManager())
        state = engine.start_new_game()
        match = Match(state, engine)
        state.active_color = WHITE
        state.turn_phase = "abilities"
        state.white_hand[0].ability_id = "double_knight_move"
        engine.begin_ability(state, WHITE, 0)
        engine.handle_square_click_for_ability(state, *alg_to_sq("g1"))
        mv1 = engine.move_piece(state, alg_to_sq("g1"), alg_to_sq("f3"))
        self.assertTrue(mv1["continue_turn"])

        res = match.force_skip_turn("test")
        self.assertTrue(res["ok"])
        self.assertEqual(match.current_turn, BLACK)
        self.assertEqual(state.turn_phase, "abilities")
        self.assertIsNone(state.double_move_piece[WHITE])
        self.assertEqual(state.extra_moves_left[WHITE], 0)

    def test_state_contains_both_player_hands_for_opponent_panel(self):
        engine = AbilityEngine(AbilityManager())
        state = engine.start_new_game()
        self.assertEqual(len(state.white_hand), 3)
        self.assertEqual(len(state.black_hand), 3)
        # opponent hand is the other side's current 3 abilities (not history)
        self.assertEqual(len(state.hand_for(BLACK)), 3)
        self.assertEqual(len(state.hand_for(WHITE)), 3)
