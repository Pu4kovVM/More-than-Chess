# -*- coding: utf-8 -*-
from pathlib import Path
p=Path('test_abilities.py')
t=p.read_text(encoding='utf-8')
old='''    def test_double_move_force_skip_resets_stuck_state(self):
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
        self.assertEqual(state.active_color, WHITE)'''
new='''    def test_double_move_force_skip_resets_stuck_state(self):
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
            self.assertTrue(mv3["ok"], ability_id)'''
if old not in t:
    print('NOTFOUND')
else:
    p.write_text(t.replace(old,new), encoding='utf-8')
    print('ok')
