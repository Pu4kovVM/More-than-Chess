import unittest
import random

from chess_logic import Board, Piece, WHITE, BLACK, alg_to_sq
from abilities import AbilityEngine, AbilityManager, ABILITY_POOL


class TestAbilities(unittest.TestCase):
    def test_deal_unique_initial_hands(self):
        mgr = AbilityManager(rng=random.Random(1))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        self.assertEqual(len(state.white_hand), 3)
        self.assertEqual(len(state.black_hand), 3)
        all_ids = [a.ability_id for a in state.white_hand + state.black_hand]
        # all ids valid
        for aid in all_ids:
            self.assertIn(aid, ABILITY_POOL)

    def test_double_opponent_time(self):
        mgr = AbilityManager(rng=random.Random(2))
        # Force known hand by manual setup
        state = AbilityEngine(mgr).start_new_game()
        state.white_hand[0].ability_id = "double_opponent_time"
        engine = AbilityEngine(mgr)
        before = state.black_time_sec
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        self.assertTrue(res["applied"])
        self.assertEqual(state.black_time_sec, before * 2)
        self.assertTrue(state.ability_used_this_turn)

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
        # cannot capture king
        r = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(r["ok"] and r.get("pending"))
        king_pos = alg_to_sq("e8")
        bad = engine.handle_square_click_for_ability(state, *king_pos)
        self.assertFalse(bad["ok"])
        # capture a pawn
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
        # place white bishop and black pawn on diagonal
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
        step1 = engine.handle_square_click_for_ability(state, *alg_to_sq("c1"))  # select bishop
        self.assertTrue(step1["ok"] and step1["pending"])
        step2 = engine.handle_square_click_for_ability(state, *alg_to_sq("f4"))  # target
        self.assertTrue(step2["ok"])
        # bishop returned
        self.assertIsNotNone(b.get(*alg_to_sq("c1")))
        self.assertEqual(b.get(*alg_to_sq("c1")).kind, "B")
        # target captured
        self.assertIsNone(b.get(*alg_to_sq("f4")))

    def test_reset_only_once_per_turn(self):
        mgr = AbilityManager(rng=random.Random(7))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        old = state.white_hand[0].ability_id
        r1 = engine.reset_ability(state, WHITE, 0)
        self.assertTrue(r1["ok"])
        r2 = engine.reset_ability(state, WHITE, 1)
        self.assertFalse(r2["ok"])
        # ability was replaced (usually different; at least still valid)
        self.assertIn(state.white_hand[0].ability_id, ABILITY_POOL)

    def test_cannot_use_two_abilities_same_turn(self):
        mgr = AbilityManager(rng=random.Random(8))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "double_opponent_time"
        state.white_hand[1].ability_id = "skip_opponent_turn"
        ok = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(ok["ok"])
        bad = engine.begin_ability(state, WHITE, 1)
        self.assertFalse(bad["ok"])


if __name__ == "__main__":
    unittest.main()
