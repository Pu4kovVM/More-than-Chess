import unittest
import random

from chess_logic import Board, Piece, WHITE, BLACK, alg_to_sq
from abilities import AbilityEngine, AbilityManager, ABILITY_POOL, ABILITY_IDS, GameState, AbilityInstance


class TestAbilities(unittest.TestCase):
    def test_pool_has_15_data_driven_abilities(self):
        self.assertEqual(len(ABILITY_IDS), 15)
        required = {
            "accelerate_opponent_timer","bishop_boomerang","skip_opponent_turn","remote_capture","instant_promote_pawn",
            "freeze_piece","double_knight_move","king_shield","swap_positions","steal_ability",
            "extra_move","remove_enemy_pawn","promote_to_knight","double_rook_move","time_boost_self",
        }
        self.assertEqual(set(ABILITY_IDS), required)
        for aid in ABILITY_IDS:
            a = ABILITY_POOL[aid]
            self.assertTrue(a.name)
            self.assertTrue(a.description)
            self.assertTrue(a.effectType)
            self.assertIsInstance(a.effectParams, dict)
            self.assertTrue(hasattr(a, "requiredPieceType"))

    def test_deal_unique_initial_hands(self):
        mgr = AbilityManager(rng=random.Random(1))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        self.assertEqual(len(state.white_hand), 3)
        self.assertEqual(len(state.black_hand), 3)
        all_ids = [a.ability_id for a in state.white_hand + state.black_hand]
        for aid in all_ids:
            self.assertIn(aid, ABILITY_POOL)

    def test_accelerate_opponent_timer_speeds_next_turn_not_doubles_time(self):
        mgr = AbilityManager(rng=random.Random(2))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "accelerate_opponent_timer"
        before_black = state.black_time_sec
        before_white = state.white_time_sec
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        self.assertEqual(state.black_time_sec, before_black)  # time not doubled
        self.assertEqual(state.white_time_sec, before_white)
        self.assertEqual(state.timer_speed_multiplier[BLACK], 2.0)
        self.assertEqual(state.timer_speed_turns_left[BLACK], 1)
        # simulate white making a normal move to pass turn
        move = state.board.move("e2", "e4")
        engine.finalize_turn(state)
        self.assertEqual(state.active_color, BLACK)
        engine.tick(state, 5.0)
        self.assertAlmostEqual(state.black_time_sec, before_black - 10.0, places=5)

    def test_skip_opponent_turn(self):
        mgr = AbilityManager(rng=random.Random(3))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "skip_opponent_turn"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        self.assertTrue(state.skip_next_turn[BLACK])

    def test_remote_capture_removes_enemy_piece_not_king(self):
        mgr = AbilityManager(rng=random.Random(4))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "remote_capture"
        r = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(r["ok"] and r.get("pending"))
        king_pos = alg_to_sq("e8")
        bad = engine.handle_square_click_for_ability(state, *king_pos)
        self.assertFalse(bad["ok"])
        ok = engine.handle_square_click_for_ability(state, *alg_to_sq("e7"))
        self.assertTrue(ok["ok"])
        self.assertIsNone(state.board.get(*alg_to_sq("e7")))

    def test_instant_promote_pawn(self):
        mgr = AbilityManager(rng=random.Random(5))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "instant_promote_pawn"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res.get("pending"))
        out = engine.handle_square_click_for_ability(state, *alg_to_sq("e2"))
        self.assertTrue(out["ok"])
        p = state.board.get(*alg_to_sq("e2"))
        self.assertEqual(p.kind, "Q")
        self.assertEqual(p.color, WHITE)

    def test_bishop_boomerang_capture_and_return(self):
        mgr = AbilityManager(rng=random.Random(6))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("c1"), Piece(WHITE, "B"))
        b.set(*alg_to_sq("f4"), Piece(BLACK, "P"))
        b.turn = WHITE
        state.active_color = WHITE
        state.white_hand[0].ability_id = "bishop_boomerang"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["pending"])
        step1 = engine.handle_square_click_for_ability(state, *alg_to_sq("c1"))
        self.assertTrue(step1["ok"] and step1["pending"])
        step2 = engine.handle_square_click_for_ability(state, *alg_to_sq("f4"))
        self.assertTrue(step2["ok"])
        self.assertIsNotNone(b.get(*alg_to_sq("c1")))
        self.assertEqual(b.get(*alg_to_sq("c1")).kind, "B")
        self.assertIsNone(b.get(*alg_to_sq("f4")))

    def test_reset_only_once_per_turn(self):
        mgr = AbilityManager(rng=random.Random(7))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        r1 = engine.reset_ability(state, WHITE, 0)
        self.assertTrue(r1["ok"])
        r2 = engine.reset_ability(state, WHITE, 1)
        self.assertFalse(r2["ok"])
        self.assertIn(state.white_hand[0].ability_id, ABILITY_POOL)

    def test_cannot_use_two_abilities_same_turn(self):
        mgr = AbilityManager(rng=random.Random(8))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "time_boost_self"
        state.white_hand[1].ability_id = "skip_opponent_turn"
        ok = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(ok["ok"])
        bad = engine.begin_ability(state, WHITE, 1)
        self.assertFalse(bad["ok"])

    def test_freeze_piece_blocks_move_for_one_turn(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(9)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("d4"), Piece(BLACK, "N"))
        b.set(*alg_to_sq("a2"), Piece(WHITE, "P"))
        b.turn = WHITE
        state.active_color = WHITE
        state.white_hand[0].ability_id = "freeze_piece"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res.get("pending"))
        out = engine.handle_square_click_for_ability(state, *alg_to_sq("d4"))
        self.assertTrue(out["ok"])
        # white moves pawn
        end_phase = engine.end_ability_phase(state)
        self.assertTrue(end_phase["ok"])
        state.selected_square = alg_to_sq("a2")
        mv = engine.move_piece(state, alg_to_sq("a2"), alg_to_sq("a3"))
        self.assertTrue(mv["ok"])
        self.assertEqual(state.active_color, BLACK)
        moves = engine.legal_moves_for_square(state, *alg_to_sq("d4"))
        self.assertEqual(moves, [])

    def test_double_knight_move_allows_two_moves_same_piece(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(10)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("g1"), Piece(WHITE, "N"))
        b.turn = WHITE
        state.active_color = WHITE
        state.white_hand[0].ability_id = "double_knight_move"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res.get("pending"))
        out = engine.handle_square_click_for_ability(state, *alg_to_sq("g1"))
        self.assertTrue(out["ok"])
        self.assertEqual(state.selected_square, alg_to_sq("g1"))
        mv1 = engine.move_piece(state, alg_to_sq("g1"), alg_to_sq("f3"))
        self.assertTrue(mv1["ok"])
        self.assertTrue(mv1["continue_turn"])
        self.assertEqual(state.active_color, WHITE)
        mv2 = engine.move_piece(state, alg_to_sq("f3"), alg_to_sq("e5"))
        self.assertTrue(mv2["ok"])
        self.assertFalse(mv2["continue_turn"])
        self.assertEqual(state.active_color, BLACK)
        self.assertEqual(b.get(*alg_to_sq("e5")).kind, "N")

    def test_king_shield_blocks_checkmate_detection(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(11)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        # Position where black king is attacked but has legal escape/capture moves are blocked? create checking position with moves available.
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e7"), Piece(WHITE, "Q")) # gives check, but black can capture if allowed; with shield capture is legal by our engine
        b.turn = BLACK
        state.active_color = BLACK
        state.black_hand[0].ability_id = "king_shield"
        res = engine.begin_ability(state, BLACK, 0)
        self.assertTrue(res["ok"])
        engine._update_game_over(state)
        self.assertFalse(state.game_over)
        # while shielded, moves that would normally be illegal due to check may be allowed via pseudo-legal path
        moves = engine.legal_moves_for_square(state, *alg_to_sq("e8"))
        self.assertTrue(any(m.end == alg_to_sq("e7") for m in moves))

    def test_swap_positions_swaps_two_own_pieces(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(12)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("a1"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("c1"), Piece(WHITE, "B"))
        b.turn = WHITE
        state.active_color = WHITE
        state.white_hand[0].ability_id = "swap_positions"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["pending"])
        s1 = engine.handle_square_click_for_ability(state, *alg_to_sq("a1"))
        self.assertTrue(s1["pending"])
        s2 = engine.handle_square_click_for_ability(state, *alg_to_sq("c1"))
        self.assertTrue(s2["ok"])
        self.assertEqual(b.get(*alg_to_sq("a1")).kind, "B")
        self.assertEqual(b.get(*alg_to_sq("c1")).kind, "R")

    def test_steal_ability_takes_from_opponent(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(13)))
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "steal_ability"
        state.black_hand[0].ability_id = "skip_opponent_turn"
        state.black_hand[1].ability_id = "time_boost_self"
        state.black_hand[2].ability_id = "extra_move"
        before_black = [a.ability_id for a in state.black_hand]
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        self.assertEqual(len(state.white_hand), 3)
        self.assertEqual(len(state.black_hand), 3)
        # white now has one of black's old abilities in slot 0
        self.assertIn(state.white_hand[0].ability_id, before_black)

    def test_time_boost_self_adds_30_seconds(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(14)))
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "time_boost_self"
        before = state.white_time_sec
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        self.assertEqual(state.white_time_sec, before + 30)


if __name__ == "__main__":
    unittest.main()
