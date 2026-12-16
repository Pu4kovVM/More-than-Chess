"""Tkinter GUI for More than Chess."""

from __future__ import annotations

import json
import os
import tkinter as tk
from tkinter import messagebox

from chess_logic import Board, WHITE, BLACK, sq_to_alg, opposite
from abilities import AbilityEngine, GameState, ABILITY_POOL

BOARD_SIZE = 8
SQUARE_SIZE = 72
BOARD_PIXELS = BOARD_SIZE * SQUARE_SIZE
LIGHT_COLOR = "#F0D9B5"
DARK_COLOR = "#B58863"
SELECT_COLOR = "#F6F669"
MOVE_DOT_COLOR = "#6BA368"
CAPTURE_COLOR = "#D96C6C"
CHECK_COLOR = "#E05A47"


class ChessGUI:
    def __init__(self, root: tk.Tk, save_path: str = "saved_game.json") -> None:
        self.root = root
        self.save_path = save_path
        self.root.title("More than Chess")
        self.root.geometry("980x640")
        self.root.resizable(False, False)

        self.engine = AbilityEngine()
        self.state: GameState = self.engine.start_new_game()
        self.legal_targets: list[tuple[int, int]] = []
        self.last_tick_ms: int | None = None

        self._build_ui()
        self._bind_events()
        self.draw()
        self._schedule_tick()

    def _build_ui(self) -> None:
        self.main = tk.Frame(self.root, bg="#2b2b2b")
        self.main.pack(fill=tk.BOTH, expand=True)

        left = tk.Frame(self.main, bg="#2b2b2b")
        left.pack(side=tk.LEFT, padx=16, pady=16)

        self.canvas = tk.Canvas(
            left,
            width=BOARD_PIXELS,
            height=BOARD_PIXELS,
            highlightthickness=0,
            bg="#333333",
        )
        self.canvas.pack()

        right = tk.Frame(self.main, bg="#2b2b2b", width=340)
        right.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 16), pady=16)
        right.pack_propagate(False)

        title = tk.Label(
            right, text="More than Chess", font=("Segoe UI", 20, "bold"), fg="white", bg="#2b2b2b"
        )
        title.pack(anchor="w", pady=(0, 8))

        self.status_var = tk.StringVar()
        self.status_label = tk.Label(
            right,
            textvariable=self.status_var,
            font=("Segoe UI", 11),
            fg="#f2f2f2",
            bg="#2b2b2b",
            wraplength=320,
            justify="left",
        )
        self.status_label.pack(anchor="w", pady=(0, 12))

        # Timers
        timers = tk.LabelFrame(right, text="Таймеры", fg="white", bg="#2b2b2b", font=("Segoe UI", 10, "bold"),
                               labelanchor="n", bd=1, relief=tk.SOLID)
        timers.pack(fill=tk.X, pady=(0, 10))
        timers.configure(highlightbackground="#555", highlightcolor="#555")

        self.white_timer_var = tk.StringVar()
        self.black_timer_var = tk.StringVar()
        self.white_timer_label = tk.Label(timers, textvariable=self.white_timer_var, font=("Consolas", 16, "bold"),
                                          fg="white", bg="#2b2b2b", anchor="w")
        self.white_timer_label.pack(fill=tk.X, padx=10, pady=(8, 2))
        self.black_timer_label = tk.Label(timers, textvariable=self.black_timer_var, font=("Consolas", 16, "bold"),
                                          fg="white", bg="#2b2b2b", anchor="w")
        self.black_timer_label.pack(fill=tk.X, padx=10, pady=(2, 8))

        # Abilities
        abilities_frame = tk.LabelFrame(right, text="Способности (текущий игрок)", fg="white", bg="#2b2b2b",
                                        font=("Segoe UI", 10, "bold"), labelanchor="n", bd=1, relief=tk.SOLID)
        abilities_frame.pack(fill=tk.BOTH, expand=False, pady=(0, 10))

        self.ability_buttons: list[tk.Button] = []
        self.ability_desc_vars: list[tk.StringVar] = []
        for i in range(3):
            row = tk.Frame(abilities_frame, bg="#2b2b2b")
            row.pack(fill=tk.X, padx=8, pady=4)
            name_var = tk.StringVar(value=f"Ability {i+1}")
            desc_var = tk.StringVar(value="")
            self.ability_desc_vars.append(name_var)
            btn = tk.Button(
                row,
                textvariable=name_var,
                font=("Segoe UI", 9),
                wraplength=240,
                justify="left",
                anchor="w",
                bg="#444",
                fg="white",
                activebackground="#666",
                activeforeground="white",
                relief=tk.RAISED,
                command=lambda idx=i: self.on_ability_click(idx),
            )
            btn.pack(fill=tk.X)
            self.ability_buttons.append(btn)

        # Controls
        controls = tk.Frame(right, bg="#2b2b2b")
        controls.pack(fill=tk.X, pady=(4, 8))

        self.reset_btn = tk.Button(controls, text="Сбросить способность (1/ход)", command=self.on_reset_ability_prompt,
                                   bg="#5a4b2f", fg="white", activebackground="#7a6540")
        self.reset_btn.pack(fill=tk.X, pady=2)

        self.cancel_ability_btn = tk.Button(controls, text="Отменить выбор способности", command=self.on_cancel_pending_ability,
                                            bg="#5a2f2f", fg="white", activebackground="#7a4040")
        self.cancel_ability_btn.pack(fill=tk.X, pady=2)

        btn_row = tk.Frame(controls, bg="#2b2b2b")
        btn_row.pack(fill=tk.X, pady=2)
        tk.Button(btn_row, text="Новая игра", command=self.new_game, bg="#3f5a3f", fg="white").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        tk.Button(btn_row, text="Сохранить", command=self.save_game, bg="#3f4f5a", fg="white").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=2)
        tk.Button(btn_row, text="Загрузить", command=self.load_game, bg="#3f4f5a", fg="white").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))

        help_text = (
            "ЛКМ: выбрать фигуру/ход. "
            "Способность: нажать кнопку, затем цель на доске (если нужно). "
            "Способность используется как часть хода."
        )
        tk.Label(right, text=help_text, font=("Segoe UI", 9), fg="#cccccc", bg="#2b2b2b",
                 wraplength=320, justify="left").pack(anchor="w", pady=(8, 0))

    def _bind_events(self) -> None:
        self.canvas.bind("<Button-1>", self.on_board_click)

    def _schedule_tick(self) -> None:
        self._tick()
        self.root.after(200, self._schedule_tick)

    def _tick(self) -> None:
        now = self.root.winfo_fpixels("1i")  # meaningless; use tk clock via after only
        # Use Tk's clock in ms
        import time
        ms = int(time.time() * 1000)
        if self.last_tick_ms is None:
            self.last_tick_ms = ms
            return
        delta_ms = ms - self.last_tick_ms
        self.last_tick_ms = ms
        if delta_ms <= 0 or self.state.game_over:
            self._refresh_timers_only()
            return
        self.engine.tick(self.state, delta_ms / 1000.0)
        self._refresh_timers_only()
        if self.state.game_over:
            self.draw()  # update status

    def _refresh_timers_only(self) -> None:
        self.white_timer_var.set(f"Белые: {self._fmt_time(self.state.white_time_sec)}")
        self.black_timer_var.set(f"Чёрные: {self._fmt_time(self.state.black_time_sec)}")
        # highlight active
        active = self.state.active_color
        self.white_timer_label.configure(fg="#7CFC90" if active == WHITE and not self.state.game_over else "white")
        self.black_timer_label.configure(fg="#7CFC90" if active == BLACK and not self.state.game_over else "white")

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        seconds = max(0, int(seconds + 0.999)) if seconds > 0 else 0
        m, s = divmod(int(seconds), 60)
        return f"{m:02d}:{s:02d}"

    def draw(self) -> None:
        self.canvas.delete("all")
        self._draw_board()
        self._draw_highlights()
        self._draw_pieces()
        self._draw_coords()
        self._refresh_side_panel()

    def _draw_board(self) -> None:
        for r in range(8):
            for c in range(8):
                x1 = c * SQUARE_SIZE
                y1 = r * SQUARE_SIZE
                x2 = x1 + SQUARE_SIZE
                y2 = y1 + SQUARE_SIZE
                color = LIGHT_COLOR if (r + c) % 2 == 0 else DARK_COLOR
                self.canvas.create_rectangle(x1, y1, x2, y2, fill=color, outline=color)

    def _draw_highlights(self) -> None:
        board = self.state.board
        # King in check
        for color in (WHITE, BLACK):
            if board.in_check(color):
                kpos = board.find_king(color)
                if kpos:
                    self._highlight_square(kpos[0], kpos[1], CHECK_COLOR)

        sel = self.state.selected_square
        if sel:
            self._highlight_square(sel[0], sel[1], SELECT_COLOR)
            for (r, c) in self.legal_targets:
                target = board.get(r, c)
                x = c * SQUARE_SIZE + SQUARE_SIZE // 2
                y = r * SQUARE_SIZE + SQUARE_SIZE // 2
                if target is not None:
                    self.canvas.create_rectangle(c*SQUARE_SIZE+3, r*SQUARE_SIZE+3, (c+1)*SQUARE_SIZE-3, (r+1)*SQUARE_SIZE-3,
                                                 outline=CAPTURE_COLOR, width=4)
                else:
                    rad = 10
                    self.canvas.create_oval(x-rad, y-rad, x+rad, y+rad, fill=MOVE_DOT_COLOR, outline="")

        # Pending ability source highlight
        if self.state.pending_ability_source:
            r, c = self.state.pending_ability_source
            self.canvas.create_rectangle(c*SQUARE_SIZE+2, r*SQUARE_SIZE+2, (c+1)*SQUARE_SIZE-2, (r+1)*SQUARE_SIZE-2,
                                         outline="#4FC3F7", width=4)

    def _highlight_square(self, r: int, c: int, color: str) -> None:
        x1 = c * SQUARE_SIZE
        y1 = r * SQUARE_SIZE
        x2 = x1 + SQUARE_SIZE
        y2 = y1 + SQUARE_SIZE
        self.canvas.create_rectangle(x1, y1, x2, y2, fill=color, outline=color)

    def _draw_pieces(self) -> None:
        for r in range(8):
            for c in range(8):
                piece = self.state.board.get(r, c)
                if not piece:
                    continue
                x = c * SQUARE_SIZE + SQUARE_SIZE // 2
                y = r * SQUARE_SIZE + SQUARE_SIZE // 2
                # Shadow for contrast
                self.canvas.create_text(x+1, y+2, text=piece.symbol, font=("Segoe UI Symbol", 38), fill="#222222")
                self.canvas.create_text(x, y, text=piece.symbol, font=("Segoe UI Symbol", 38),
                                        fill="#FFFFFF" if piece.color == WHITE else "#111111")

    def _draw_coords(self) -> None:
        for c in range(8):
            file_char = "abcdefgh"[c]
            x = c * SQUARE_SIZE + SQUARE_SIZE - 8
            y = BOARD_PIXELS - 8
            color = DARK_COLOR if c % 2 == 0 else LIGHT_COLOR
            self.canvas.create_text(x, y, text=file_char, font=("Segoe UI", 9, "bold"), fill=color, anchor="se")
        for r in range(8):
            rank_char = str(8 - r)
            x = 4
            y = r * SQUARE_SIZE + 4
            color = DARK_COLOR if r % 2 == 0 else LIGHT_COLOR
            self.canvas.create_text(x, y, text=rank_char, font=("Segoe UI", 9, "bold"), fill=color, anchor="nw")

    def _refresh_side_panel(self) -> None:
        self.status_var.set(self.state.status_message)
        self._refresh_timers_only()

        hand = self.state.hand_for(self.state.active_color)
        for i, btn in enumerate(self.ability_buttons):
            if i < len(hand):
                ability = ABILITY_POOL.get(hand[i].ability_id)
                name = ability.name if ability else hand[i].ability_id
                prefix = ""
                if self.state.pending_ability == hand[i].ability_id:
                    prefix = "[ВЫБОР] "
                self.ability_desc_vars[i].set(prefix + name)
                state_btn = tk.NORMAL
                if self.state.game_over or self.state.ability_used_this_turn or self.state.active_color != self.state.board.turn:
                    if not (self.state.pending_ability == hand[i].ability_id):
                        state_btn = tk.DISABLED
                btn.configure(state=state_btn)
            else:
                self.ability_desc_vars[i].set("-")
                btn.configure(state=tk.DISABLED)

        self.reset_btn.configure(state=(tk.NORMAL if (not self.state.reset_used_this_turn and not self.state.game_over and not self.state.pending_ability) else tk.DISABLED))
        self.cancel_ability_btn.configure(state=(tk.NORMAL if self.state.pending_ability else tk.DISABLED))

    def on_board_click(self, event: tk.Event) -> None:
        if self.state.game_over:
            return
        col = event.x // SQUARE_SIZE
        row = event.y // SQUARE_SIZE
        if not (0 <= row < 8 and 0 <= col < 8):
            return

        # Ability target mode takes precedence
        if self.state.pending_ability:
            result = self.engine.handle_square_click_for_ability(self.state, row, col)
            if not result.get("ok"):
                self.state.status_message = result.get("error", "Ability action failed")
            else:
                if result.get("pending"):
                    pass
                else:
                    # Ability applied; may start double-move mode (selection set)
                    if result.get("double_move") and self.state.selected_square:
                        self.legal_targets = [m.end for m in self.engine.legal_moves_for_square(self.state, *self.state.selected_square)]
                    pass
            self.draw()
            return

        board = self.state.board
        piece = board.get(row, col)
        selected = self.state.selected_square

        if selected is None:
            if piece and piece.color == board.turn:
                moves = self.engine.legal_moves_for_square(self.state, row, col)
                if not moves and self.engine._is_frozen(self.state, board.turn, row, col):
                    self.state.status_message = "This piece is frozen."
                    self.draw()
                    return
                self.state.selected_square = (row, col)
                self.legal_targets = [m.end for m in moves]
                self.state.status_message = f"Selected {sq_to_alg(row, col)}. Choose target."
            else:
                self.state.status_message = board.status_text()
            self.draw()
            return

        # If clicking same color piece, reselect (unless double-move lock requires same piece)
        if piece and piece.color == board.turn:
            dm = self.state.double_move_piece.get(self.state.active_color)
            if dm and tuple(dm.get("pos", [])) != (row, col):
                self.state.status_message = "Double-move: continue with the selected piece."
                self.draw()
                return
            moves = self.engine.legal_moves_for_square(self.state, row, col)
            if not moves and self.engine._is_frozen(self.state, board.turn, row, col):
                self.state.status_message = "This piece is frozen."
                self.draw()
                return
            self.state.selected_square = (row, col)
            self.legal_targets = [m.end for m in moves]
            self.state.status_message = f"Selected {sq_to_alg(row, col)}. Choose target."
            self.draw()
            return

        # Try move
        if (row, col) in self.legal_targets:
            result = self.engine.move_piece(self.state, selected, (row, col), promotion="Q")
            if not result.get("ok"):
                self.state.status_message = result.get("error", "Illegal move")
            else:
                if result.get("continue_turn") and self.state.selected_square:
                    self.legal_targets = [m.end for m in self.engine.legal_moves_for_square(self.state, *self.state.selected_square)]
                    self.draw()
                    return
        else:
            self.state.status_message = "Illegal move."
        self.state.selected_square = None
        self.legal_targets = []
        self.draw()

    def on_ability_click(self, index: int) -> None:
        if self.state.game_over:
            return
        color = self.state.active_color
        # If clicking selected pending ability again, ignore
        result = self.engine.begin_ability(self.state, color, index)
        if not result.get("ok"):
            self.state.status_message = result.get("error", "Cannot use ability")
        self.draw()

    def on_cancel_pending_ability(self) -> None:
        if self.state.pending_ability:
            self.engine.cancel_pending_ability(self.state)
            self.draw()

    def on_reset_ability_prompt(self) -> None:
        if self.state.game_over or self.state.reset_used_this_turn or self.state.pending_ability:
            return
        hand = self.state.hand_for(self.state.active_color)
        if not hand:
            return
        # Simple prompt via dialog window
        win = tk.Toplevel(self.root)
        win.title("Сбросить способность")
        win.configure(bg="#2b2b2b")
        win.geometry("360x220")
        tk.Label(win, text="Выберите способность для замены (1 раз за ход):", fg="white", bg="#2b2b2b",
                 wraplength=320, justify="left").pack(padx=10, pady=10)
        for i, inst in enumerate(hand):
            ab = ABILITY_POOL.get(inst.ability_id)
            name = ab.name if ab else inst.ability_id
            tk.Button(
                win, text=name, wraplength=300, justify="left",
                command=lambda idx=i: self._do_reset(win, idx), bg="#444", fg="white"
            ).pack(fill=tk.X, padx=10, pady=4)

    def _do_reset(self, win: tk.Toplevel, idx: int) -> None:
        res = self.engine.reset_ability(self.state, self.state.active_color, idx)
        if not res.get("ok"):
            messagebox.showerror("Сброс способности", res.get("error", "Ошибка"), parent=win)
        win.destroy()
        self.draw()

    def new_game(self) -> None:
        if not self.state.game_over:
            if not messagebox.askyesno("Новая игра", "Начать новую игру? Текущая партия будет потеряна."):
                return
        self.engine = AbilityEngine()
        self.state = self.engine.start_new_game()
        self.legal_targets = []
        self.last_tick_ms = None
        self.draw()

    def save_game(self) -> None:
        try:
            data = self.state.to_dict()
            with open(self.save_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            self.state.status_message = f"Игра сохранена: {self.save_path}"
            self.draw()
        except Exception as e:
            messagebox.showerror("Сохранение", f"Не удалось сохранить: {e}")

    def load_game(self) -> None:
        if not os.path.exists(self.save_path):
            messagebox.showinfo("Загрузка", f"Файл сохранения не найден: {self.save_path}")
            return
        try:
            with open(self.save_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self.state = GameState.from_dict(data)
            # Rebuild manager/engine (hand replacement will work with fresh pool; acceptable for simple save)
            self.engine = AbilityEngine()
            self.legal_targets = []
            self.last_tick_ms = None
            # ensure turn consistency
            self.state.active_color = self.state.board.turn
            if not self.state.status_message:
                self.state.status_message = self.state.board.status_text()
            self.draw()
        except Exception as e:
            messagebox.showerror("Загрузка", f"Не удалось загрузить: {e}")


def run_gui() -> None:
    root = tk.Tk()
    # Use a safe default font setup; Unicode chess symbols need a font that supports them.
    try:
        # Windows usually has Segoe UI Symbol
        pass
    except Exception:
        pass
    ChessGUI(root)
    root.mainloop()
