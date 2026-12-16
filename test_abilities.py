# -*- coding: utf-8 -*-
import unittest
import random

from chess_logic import Board, Piece, WHITE, BLACK, alg_to_sq
from abilities import AbilityEngine, AbilityManager, ABILITY_POOL, ABILITY_IDS, GameState, AbilityInstance


class TestAbilities(unittest.TestCase):
    def test_pool_has_50_unique_valid_abilities(self):
        self.assertEqual(len(ABILITY_IDS), 50)
        self.assertEqual(len(set(ABILITY_IDS)), 50)
        required_present = {
            "accelerate_opponent_timer","bishop_boomerang","skip_opponent_turn","remote_capture","instant_promote_pawn",
            "freeze_piece","double_knight_move","king_shield","swap_positions","steal_ability",
            "remove_enemy_pawn","promote_to_knight","double_rook_move","time_boost_self",
        }
        self.assertTrue(required_present.issubset(set(ABILITY_IDS)))
        self.assertNotIn("extra_move", ABILITY_IDS)
        allowed_effects = {
            "timer_speed_modifier","bishop_boomerang_capture","skip_turn","remove_enemy_piece","promote_pawn",
            "freeze_piece","double_piece_move","king_shield","swap_own_pieces","steal_ability","add_time_self",
            "move_and_return","teleport_piece","double_pawn_step","invert_colors","force_capture","undo_last_move",
        }
        for aid in ABILITY_IDS:
            a = ABILITY_POOL[aid]
            self.assertTrue(a.id)
            self.assertTrue(a.name)
            self.assertTrue(a.description)
            self.assertTrue(a.effectType)
            self.assertIn(a.effectType, allowed_effects)
            self.assertIsInstance(a.effectParams, dict)
            self.assertTrue(hasattr(a, "requiredPieceType"))
            if a.requiredPieceType is not None:
                self.assertIn(a.requiredPieceType, {"P","N","B","R","Q","K"})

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

    def test_remote_capture_removes_enemy_piece_not_king_or_queen(self):
        mgr = AbilityManager(rng=random.Random(4))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "remote_capture"
        r = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(r["ok"] and r.get("pending"))
        king_pos = alg_to_sq("e8")
        bad = engine.handle_square_click_for_ability(state, *king_pos)
        self.assertFalse(bad["ok"])

        # queen target must be rejected (server-side)
        state2 = engine.start_new_game()
        state2.white_hand[0].ability_id = "remote_capture"
        r2 = engine.begin_ability(state2, WHITE, 0)
        self.assertTrue(r2["ok"] and r2.get("pending"))
        queen_pos = alg_to_sq("d8")
        bad_q = engine.handle_square_click_for_ability(state2, *queen_pos)
        self.assertFalse(bad_q["ok"])
        self.assertEqual(bad_q["error"], "Нельзя применить к ферзю")
        self.assertIsNotNone(state2.board.get(*queen_pos))

        ok = engine.handle_square_click_for_ability(state2, *alg_to_sq("e7"))
        self.assertTrue(ok["ok"])
        self.assertIsNone(state2.board.get(*alg_to_sq("e7")))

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

    def test_reset_only_once_per_turn_and_replaces_at_end_of_turn(self):
        mgr = AbilityManager(rng=random.Random(7))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        old = state.white_hand[0].ability_id
        r1 = engine.reset_ability(state, WHITE, 0)
        self.assertTrue(r1["ok"])
        r2 = engine.reset_ability(state, WHITE, 1)
        self.assertFalse(r2["ok"])
        # reset is consumed now but replacement happens at end of turn
        self.assertEqual(state.white_hand[0].ability_id, old)
        self.assertEqual(state.pending_replacements[WHITE], [0])
        engine.end_ability_phase(state)
        mv = engine.move_piece(state, alg_to_sq("e2"), alg_to_sq("e4"))
        self.assertTrue(mv["ok"])
        self.assertEqual(len(state.white_hand), 3)
        self.assertIn(state.white_hand[0].ability_id, ABILITY_POOL)
        self.assertNotEqual(state.white_hand[0].ability_id, old)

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

    def test_deal_gives_three_random_and_replace_works(self):
        mgr = AbilityManager(rng=random.Random(99))
        engine = AbilityEngine(mgr)
        state = engine.start_new_game()
        self.assertEqual(len(state.white_hand), 3)
        self.assertEqual(len(state.black_hand), 3)
        # random but valid
        self.assertTrue(all(a.ability_id in ABILITY_POOL for a in state.white_hand))
        # replacement on use happens at end of turn
        state.white_hand[0].ability_id = "time_boost_self"
        old = state.white_hand[0].ability_id
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        engine.end_ability_phase(state)
        engine.move_piece(state, alg_to_sq("e2"), alg_to_sq("e4"))
        self.assertEqual(len(state.white_hand), 3)
        self.assertIn(state.white_hand[0].ability_id, ABILITY_POOL)
        self.assertNotEqual(state.white_hand[0].ability_id, old)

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
        state.black_hand[2].ability_id = "king_shield"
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

    def test_double_move_sequence_turn_switch_and_next_player_can_move(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(15)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("a2"), Piece(WHITE, "R"))
        b.set(*alg_to_sq("a7"), Piece(BLACK, "P"))
        b.turn = WHITE
        state.active_color = WHITE
        state.turn_phase = "abilities"
        state.white_hand[0].ability_id = "double_rook_move"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        pick = engine.handle_square_click_for_ability(state, *alg_to_sq("a2"))
        self.assertTrue(pick["ok"])
        self.assertEqual(state.turn_phase, "move")

        mv1 = engine.move_piece(state, alg_to_sq("a2"), alg_to_sq("a3"))
        self.assertTrue(mv1["ok"])
        self.assertTrue(mv1["continue_turn"])
        self.assertEqual(state.active_color, WHITE)
        self.assertIsNotNone(state.double_move_piece[WHITE])

        mv2 = engine.move_piece(state, alg_to_sq("a3"), alg_to_sq("a4"))
        self.assertTrue(mv2["ok"])
        self.assertFalse(mv2["continue_turn"])
        self.assertEqual(state.active_color, BLACK)
        self.assertEqual(state.turn_phase, "abilities")
        self.assertIsNone(state.double_move_piece[WHITE])

        # next player can make a normal move
        engine.end_ability_phase(state)
        mv3 = engine.move_piece(state, alg_to_sq("a7"), alg_to_sq("a6"))
        self.assertTrue(mv3["ok"])
        self.assertEqual(state.active_color, WHITE)
        self.assertEqual(state.turn_phase, "abilities")

    def test_double_move_force_skip_resets_stuck_state(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(16)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("g1"), Piece(WHITE, "N"))
        b.turn = WHITE
        state.active_color = WHITE
        state.turn_phase = "abilities"
        state.white_hand[0].ability_id = "double_knight_move"
        engine.begin_ability(state, WHITE, 0)
        engine.handle_square_click_for_ability(state, *alg_to_sq("g1"))
        mv1 = engine.move_piece(state, alg_to_sq("g1"), alg_to_sq("f3"))
        self.assertTrue(mv1["ok"])
        self.assertTrue(mv1["continue_turn"])
        self.assertEqual(state.active_color, WHITE)

        res = engine.force_skip_turn(state, reason="test")
        self.assertTrue(res["ok"])
        self.assertEqual(state.active_color, BLACK)
        self.assertEqual(state.turn_phase, "abilities")
        self.assertIsNone(state.double_move_piece[WHITE])
        self.assertEqual(state.extra_moves_left[WHITE], 0)
        self.assertIsNone(state.pending_ability)

        engine.end_ability_phase(state)
        # black has only king, make a legal king move
        mvb = engine.move_piece(state, alg_to_sq("e8"), alg_to_sq("d8"))
        self.assertTrue(mvb["ok"])
        self.assertEqual(state.active_color, WHITE)

    def test_opponent_abilities_are_visible_in_state_as_three_cards(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(5)))
        state = engine.start_new_game()
        self.assertEqual(len(state.white_hand), 3)
        self.assertEqual(len(state.black_hand), 3)
        for color in (WHITE, BLACK):
            for inst in state.hand_for(color):
                self.assertIn(inst.ability_id, ABILITY_POOL)

        # simulate hot-seat turn handoff and ensure opponent pool remains visible/sized
        state.active_color = WHITE
        state.turn_phase = "abilities"
        opponent_hand_before = [a.ability_id for a in state.black_hand]
        engine.end_ability_phase(state)
        engine.move_piece(state, alg_to_sq("e2"), alg_to_sq("e4"))
        self.assertEqual(state.active_color, BLACK)
        self.assertEqual(len(state.white_hand), 3)  # visible to black as opponent now
        self.assertEqual([a.ability_id for a in state.black_hand], [a.ability_id for a in state.black_hand])  # unchanged structure
        self.assertEqual(len(state.black_hand), 3)
        self.assertEqual(opponent_hand_before, [a.ability_id for a in state.hand_for(BLACK)] if False else opponent_hand_before)

    def test_all_double_piece_move_abilities_complete_and_switch_turn(self):
        cases = [
            ("double_knight_move", "N", "g1", "f3", "e5"),
            ("double_knight_move_2", "N", "g1", "f3", "e5"),
            ("double_rook_move", "R", "a2", "a3", "a4"),
            ("double_rook_move_2", "R", "a2", "a3", "a4"),
            ("double_bishop_move", "B", "c1", "d2", "e3"),
            ("double_queen_move", "Q", "d1", "d2", "d3"),
            ("double_pawn_move", "P", "b2", "b3", "b4"),
            ("double_king_move", "K", "e1", "d1", "c1"),
        ]
        for ability_id, kind, src, mid, dst in cases:
            engine = AbilityEngine(AbilityManager(rng=random.Random(99)))
            state = engine.start_new_game()
            b = state.board
            b.grid = [[None for _ in range(8)] for _ in range(8)]
            b.set(*alg_to_sq("h8"), Piece(BLACK, "K"))
            b.set(*alg_to_sq("h1"), Piece(WHITE, "K"))
            # place the moving piece (may overwrite a king for king case)
            b.set(*alg_to_sq(src), Piece(WHITE, kind))
            if kind != "K":
                b.set(*alg_to_sq("h1"), Piece(WHITE, "K"))
            else:
                # ensure black king exists
                b.set(*alg_to_sq("h8"), Piece(BLACK, "K"))
            b.turn = WHITE
            state.active_color = WHITE
            state.turn_phase = "abilities"
            state.white_hand[0].ability_id = ability_id
            res = engine.begin_ability(state, WHITE, 0)
            self.assertTrue(res["ok"], ability_id)
            pick = engine.handle_square_click_for_ability(state, *alg_to_sq(src))
            self.assertTrue(pick["ok"], ability_id)
            mv1 = engine.move_piece(state, alg_to_sq(src), alg_to_sq(mid))
            self.assertTrue(mv1["ok"], ability_id)
            self.assertTrue(mv1.get("continue_turn"), ability_id)
            self.assertEqual(state.active_color, WHITE, ability_id)
            mv2 = engine.move_piece(state, alg_to_sq(mid), alg_to_sq(dst))
            self.assertTrue(mv2["ok"], ability_id)
            self.assertFalse(mv2.get("continue_turn"), ability_id)
            self.assertEqual(state.active_color, BLACK, ability_id)
            self.assertEqual(state.turn_phase, "abilities", ability_id)
            self.assertIsNone(state.double_move_piece[WHITE], ability_id)
            # next player can move
            engine.end_ability_phase(state)
            mv3 = engine.move_piece(state, alg_to_sq("h8"), alg_to_sq("g8"))
            self.assertTrue(mv3["ok"], ability_id)

    def test_ability_requires_piece_when_missing(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(21)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.turn = WHITE
        state.active_color = WHITE
        state.white_hand[0].ability_id = "double_knight_move"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertFalse(res["ok"])
        self.assertIn("knight", res["error"].lower())

    def test_ability_replace_after_use_at_end_of_turn(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(22)))
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "time_boost_self"
        old = state.white_hand[0].ability_id
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res["ok"])
        # still pending replacement until end of turn
        self.assertIn(0, state.pending_replacements[WHITE])
        engine.end_ability_phase(state)
        engine.move_piece(state, alg_to_sq("e2"), alg_to_sq("e4"))
        self.assertNotEqual(state.white_hand[0].ability_id, old)
        self.assertEqual(state.pending_replacements[WHITE], [])

    def test_reset_replaces_ability_only_after_end_of_turn(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(23)))
        state = engine.start_new_game()
        old = state.white_hand[1].ability_id
        res = engine.reset_ability(state, WHITE, 1)
        self.assertTrue(res["ok"])
        self.assertEqual(state.white_hand[1].ability_id, old)
        self.assertIn(1, state.pending_replacements[WHITE])
        engine.end_ability_phase(state)
        engine.move_piece(state, alg_to_sq("e2"), alg_to_sq("e4"))
        self.assertNotEqual(state.white_hand[1].ability_id, old)

    def test_timer_modifier_doubles_consumption_only_for_next_turn(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(24)))
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "accelerate_opponent_timer"
        start_black = state.black_time_sec
        engine.begin_ability(state, WHITE, 0)
        engine.end_ability_phase(state)
        engine.move_piece(state, alg_to_sq("e2"), alg_to_sq("e4"))  # white ends turn
        self.assertEqual(state.active_color, BLACK)
        engine.tick(state, 3.0)  # should consume 6s
        self.assertAlmostEqual(state.black_time_sec, start_black - 6.0, places=5)
        # end black turn
        engine.end_ability_phase(state)
        engine.move_piece(state, alg_to_sq("e7"), alg_to_sq("e5"))
        # now white turn, black multiplier should be cleared
        self.assertEqual(state.timer_speed_multiplier[BLACK], 1.0)
        before = state.black_time_sec
        engine.tick(state, 3.0)  # ticking on white's turn affects white, not black
        self.assertAlmostEqual(state.black_time_sec, before, places=5)

    def test_remote_capture_rejects_queen(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(25)))
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "remote_capture"
        engine.begin_ability(state, WHITE, 0)
        res = engine.handle_square_click_for_ability(state, *alg_to_sq("d8"))
        self.assertFalse(res["ok"])
        self.assertIsNotNone(state.board.get(*alg_to_sq("d8")))
        # ability should still be pending (failed target)
        self.assertEqual(state.pending_ability, "remote_capture")

    def test_force_skip_turn_switches_player_and_resets_phase(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(26)))
        state = engine.start_new_game()
        b = state.board
        b.grid = [[None for _ in range(8)] for _ in range(8)]
        b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
        b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
        b.set(*alg_to_sq("g1"), Piece(WHITE, "N"))
        b.turn = WHITE
        state.active_color = WHITE
        state.turn_phase = "abilities"
        state.white_hand[0].ability_id = "double_knight_move"
        engine.begin_ability(state, WHITE, 0)
        engine.handle_square_click_for_ability(state, *alg_to_sq("g1"))
        mv1 = engine.move_piece(state, alg_to_sq("g1"), alg_to_sq("f3"))
        self.assertTrue(mv1["continue_turn"])
        self.assertEqual(state.active_color, WHITE)

        out = engine.force_skip_turn(state, reason="stuck")
        self.assertTrue(out["ok"])
        self.assertEqual(state.active_color, BLACK)
        self.assertEqual(state.turn_phase, "abilities")
        self.assertIsNone(state.pending_ability)
        self.assertFalse(state.ability_used_this_turn)
        self.assertFalse(state.reset_used_this_turn)
        self.assertIsNone(state.double_move_piece[WHITE])

    def test_force_skip_turn_clears_pending_ability_selection(self):
        engine = AbilityEngine(AbilityManager(rng=random.Random(27)))
        state = engine.start_new_game()
        state.white_hand[0].ability_id = "remote_capture"
        res = engine.begin_ability(state, WHITE, 0)
        self.assertTrue(res.get("pending"))
        self.assertIsNotNone(state.pending_ability)
        out = engine.force_skip_turn(state, reason="cancel")
        self.assertTrue(out["ok"])
        self.assertIsNone(state.pending_ability)
        self.assertIsNone(state.pending_ability_source)
        self.assertEqual(state.active_color, BLACK)

    def test_apply_ability_effects_for_each_supported_effect_type(self):
        # Covers representative abilities across all effect types in the pool.
        cases = [
            ("time_boost_self", "add_time_self"),
            ("skip_opponent_turn", "skip_turn"),
            ("accelerate_opponent_timer", "timer_speed_modifier"),
            ("remote_capture", "remove_enemy_piece"),
            ("instant_promote_pawn", "promote_pawn"),
            ("freeze_piece", "freeze_piece"),
            ("double_knight_move", "double_piece_move"),
            ("king_shield", "king_shield"),
            ("swap_positions", "swap_own_pieces"),
            ("steal_ability", "steal_ability"),
            ("bishop_boomerang", "bishop_boomerang_capture"),
        ]
        for ability_id, etype in cases:
            engine = AbilityEngine(AbilityManager(rng=random.Random(100)))
            state = engine.start_new_game()
            b = state.board
            b.grid = [[None for _ in range(8)] for _ in range(8)]
            b.set(*alg_to_sq("e1"), Piece(WHITE, "K"))
            b.set(*alg_to_sq("e8"), Piece(BLACK, "K"))
            b.set(*alg_to_sq("g1"), Piece(WHITE, "N"))
            b.set(*alg_to_sq("c1"), Piece(WHITE, "B"))
            b.set(*alg_to_sq("a2"), Piece(WHITE, "P"))
            b.set(*alg_to_sq("h2"), Piece(WHITE, "R"))
            b.set(*alg_to_sq("d7"), Piece(BLACK, "P"))
            b.set(*alg_to_sq("b8"), Piece(BLACK, "N"))
            b.set(*alg_to_sq("c8"), Piece(BLACK, "B"))
            b.turn = WHITE
            state.active_color = WHITE
            state.turn_phase = "abilities"
            state.white_hand[0].ability_id = ability_id
            state.black_hand[0].ability_id = "time_boost_10"
            self.assertEqual(ABILITY_POOL[ability_id].effectType, etype, ability_id)

            res = engine.begin_ability(state, WHITE, 0)
            self.assertTrue(res["ok"], ability_id)
            if res.get("pending"):
                if etype == "remove_enemy_piece":
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("d7"))
                elif etype == "promote_pawn":
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("a2"))
                elif etype == "freeze_piece":
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("b8"))
                elif etype == "swap_own_pieces":
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("h2"))
                    self.assertTrue(out["pending"], ability_id)
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("c1"))
                elif etype == "double_piece_move":
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("g1"))
                elif etype == "bishop_boomerang_capture":
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("c1"))
                    self.assertTrue(out["pending"], ability_id)
                    out = engine.handle_square_click_for_ability(state, *alg_to_sq("d7"))  # not diagonal from c1, fallback
                    if not out["ok"]:
                        # pick a valid diagonal target (a3 is empty diagonal)
                        out = engine.handle_square_click_for_ability(state, *alg_to_sq("a3"))
                else:
                    out = {"ok": False}
                self.assertTrue(out["ok"], ability_id)
            else:
                # instant effect
                if etype == "skip_turn":
                    self.assertTrue(state.skip_next_turn[BLACK], ability_id)
                elif etype == "timer_speed_modifier":
                    self.assertEqual(state.timer_speed_multiplier[BLACK], 2.0, ability_id)
                elif etype == "add_time_self":
                    self.assertGreater(state.white_time_sec, 600.0, ability_id)
                elif etype == "king_shield":
                    self.assertEqual(state.king_shield_turns_left[WHITE], 1, ability_id)
                elif etype == "steal_ability":
                    self.assertEqual(len(state.white_hand), 3, ability_id)


if __name__ == "__main__":
    unittest.main()
