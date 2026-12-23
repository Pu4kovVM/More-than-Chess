# -*- coding: utf-8 -*-
"""Tkinter GUI for More than Chess."""

from __future__ import annotations

import json
import os
import threading
import time
import tkinter as tk
from tkinter import messagebox

from chess_logic import WHITE, BLACK, sq_to_alg
from abilities import AbilityEngine, GameState, ABILITY_POOL, ABILITY_DEFINITIONS

try:
    from auth_client import AuthClient
except Exception:  # pragma: no cover
    AuthClient = None

try:
    from network import GameServer, GameClient
except Exception:  # pragma: no cover
    GameServer = None
    GameClient = None

BOARD_SIZE = 8
SQUARE_SIZE = 72
BOARD_PIXELS = BOARD_SIZE * SQUARE_SIZE
LIGHT_COLOR = "#F0D9B5"
DARK_COLOR = "#B58863"
SELECT_COLOR = "#F6F669"
MOVE_DOT_COLOR = "#6BA368"
CAPTURE_COLOR = "#D96C6C"
CHECK_COLOR = "#E05A47"
INVALID_COLOR = "#E53935"


class ToolTip:
    def __init__(self, widget: tk.Widget, text: str = "") -> None:
        self.widget = widget
        self.text = text
        self.tipwindow: tk.Toplevel | None = None
        widget.bind("<Enter>", self.show)
        widget.bind("<Leave>", self.hide)

    def set_text(self, text: str) -> None:
        self.text = text

    def show(self, _event=None) -> None:
        if not self.text or self.tipwindow:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 5
        self.tipwindow = tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(
            tw,
            text=self.text,
            justify="left",
            background="#ffffe0",
            relief=tk.SOLID,
            borderwidth=1,
            font=("Segoe UI", 9),
            wraplength=320,
        )
        label.pack(ipadx=6, ipady=4)

    def hide(self, _event=None) -> None:
        if self.tipwindow:
            self.tipwindow.destroy()
            self.tipwindow = None


class ChessGUI:
    def __init__(self, root: tk.Tk, save_path: str = "more_than_chess_save.json") -> None:
        self.root = root
        self.save_path = save_path
        self.root.title("More than Chess")
        self.root.geometry("1120x760")
        self.root.resizable(False, False)

        self.engine = AbilityEngine()
        self.state: GameState = self.engine.start_new_game()
        self.legal_targets: list[tuple[int, int]] = []
        self.last_tick_ms: int | None = None
        self.invalid_square: tuple[int, int] | None = None
        self.invalid_square_job: str | None = None
        self.last_action_ms: int = int(time.time() * 1000)
        self.force_skip_btn: tk.Button | None = None
        self._autosave_job: str | None = None
        self._autosave_interval_ms: int = 30000
        self._autosave_lock = threading.Lock()
        self._autosave_inflight = False
        self.reference_window: tk.Toplevel | None = None
        self._reference_search_var: tk.StringVar | None = None
        self._reference_list_frame: tk.Frame | None = None
        self._reference_canvas: tk.Canvas | None = None

        self.auth_token: str | None = None
        self.auth_login: str | None = None
        self.auth_client = AuthClient() if AuthClient is not None else None

        self._build_menu()
        self._build_ui()
        self.mode = "menu"
        self.online_role: str | None = None
        self.current_player_color: str | None = None
        self._result_recorded: bool = False
        self.player_logins: dict = {}
        self.offline_p1_login: str | None = None
        self.offline_p2_login: str | None = None
        self.offline_p1_mode: str = "guest"
        self.offline_p2_mode: str = "guest"
        self.game_server = None
        self.game_client = None
        self.opponent_connected = False
        self.menu_frame: tk.Frame | None = None
        self._build_main_menu()
        self._show_main_menu()
        self._bind_events()
        self._offer_resume_saved_game()
        self.draw()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self._schedule_tick()
        self._schedule_autosave()

    def _build_menu(self) -> None:
        menubar = tk.Menu(self.root)
        main_menu = tk.Menu(menubar, tearoff=0)
        main_menu.add_command(label="Новая игра", command=self.new_game)
        main_menu.add_command(label="Справочник (F1)", command=self.open_reference_window)
        main_menu.add_separator()
        main_menu.add_command(label="Сохранить игру", command=self.save_game)
        main_menu.add_command(label="Загрузить игру", command=self.load_game)
        menubar.add_cascade(label="Меню", menu=main_menu)

        account_menu = tk.Menu(menubar, tearoff=0)
        account_menu.add_command(label="Вход / Регистрация", command=self.open_auth_dialog)
        account_menu.add_command(label="Выход из аккаунта", command=self.auth_logout)
        account_menu.add_command(label="Текущий аккаунт", command=self.show_auth_status)
        menubar.add_cascade(label="Аккаунт", menu=account_menu)
        self.root.config(menu=menubar)

    def open_auth_dialog(self, slot: int | None = None) -> None:
        if self.auth_client is None:
            messagebox.showerror("Аккаунт", "Модуль авторизации недоступен.", parent=self.root)
            return
        win = tk.Toplevel(self.root)
        win.title("Вход / Регистрация")
        win.geometry("360x260")
        win.configure(bg="#2b2b2b")
        win.transient(self.root)
        try:
            win.grab_set()
        except Exception:
            pass

        tk.Label(win, text="Логин (имя аккаунта):", fg="white", bg="#2b2b2b").pack(anchor="w", padx=12, pady=(12, 2))
        login_var = tk.StringVar()
        login_entry = tk.Entry(win, textvariable=login_var)
        login_entry.pack(fill=tk.X, padx=12)

        tk.Label(win, text="Пароль:", fg="white", bg="#2b2b2b").pack(anchor="w", padx=12, pady=(8, 2))
        password_var = tk.StringVar()
        password_entry = tk.Entry(win, textvariable=password_var, show="*")
        password_entry.pack(fill=tk.X, padx=12)

        status_var = tk.StringVar(value=f"Текущий: {self.auth_login or 'не выполнен вход'}")
        tk.Label(win, textvariable=status_var, fg="#cccccc", bg="#2b2b2b", wraplength=320).pack(pady=(8, 4))

        def do_register():
            res = self.auth_client.register(login_var.get(), password_var.get())
            if res.get("ok"):
                self.auth_login = res.get("login", login_var.get().strip())
                login_res = self.auth_client.login(login_var.get(), password_var.get())
                if login_res.get("ok"):
                    self.auth_token = login_res.get("token")
                if slot == 1:
                    self.offline_p1_login = self.auth_login
                    self.offline_p1_mode = "account"
                elif slot == 2:
                    self.offline_p2_login = self.auth_login
                    self.offline_p2_mode = "account"
                if getattr(self, "menu_screen", None) == "offline_setup":
                    self._render_menu("offline_setup")
                status_var.set(f"Зарегистрирован и выполнен вход: {self.auth_login}")
                messagebox.showinfo("Аккаунт", f"Аккаунт {self.auth_login} создан.", parent=win)
                if slot is None:
                    win.destroy()
                    self._show_main_menu()
                    self._render_menu("account")
                else:
                    win.destroy()
                    if getattr(self, "menu_screen", None) == "offline_setup":
                        self._render_menu("offline_setup")
            else:
                status_var.set(res.get("error", "Ошибка регистрации"))
                messagebox.showerror("Аккаунт", res.get("error", "Ошибка регистрации"), parent=win)

        def do_login():
            res = self.auth_client.login(login_var.get(), password_var.get())
            if res.get("ok"):
                self.auth_token = res.get("token")
                self.auth_login = res.get("login", login_var.get().strip())
                if slot == 1:
                    self.offline_p1_login = self.auth_login
                    self.offline_p1_mode = "account"
                elif slot == 2:
                    self.offline_p2_login = self.auth_login
                    self.offline_p2_mode = "account"
                if getattr(self, "menu_screen", None) == "offline_setup":
                    self._render_menu("offline_setup")
                status_var.set(f"Вход выполнен: {self.auth_login}")
                messagebox.showinfo("Аккаунт", f"Вход выполнен: {self.auth_login}", parent=win)
                if slot is None:
                    win.destroy()
                    self._show_main_menu()
                    self._render_menu("account")
                else:
                    win.destroy()
                    if getattr(self, "menu_screen", None) == "offline_setup":
                        self._render_menu("offline_setup")
            else:
                status_var.set(res.get("error", "Ошибка входа"))
                messagebox.showerror("Аккаунт", res.get("error", "Ошибка входа"), parent=win)

        btns = tk.Frame(win, bg="#2b2b2b")
        btns.pack(fill=tk.X, padx=12, pady=8)
        tk.Button(btns, text="Регистрация", command=do_register, bg="#3f5a3f", fg="white").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 2))
        tk.Button(btns, text="Вход", command=do_login, bg="#1565C0", fg="white").pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(2, 0))

        def close():
            try:
                win.grab_release()
            except Exception:
                pass
            win.destroy()

        tk.Button(win, text="Закрыть", command=close, bg="#444444", fg="white").pack(pady=(0, 8))
        win.protocol("WM_DELETE_WINDOW", close)

    def auth_logout(self) -> None:
        if self.auth_client is None:
            return
        if not self.auth_token:
            messagebox.showinfo("Аккаунт", "Вход не выполнен.", parent=self.root)
            return
        res = self.auth_client.logout()
        self.auth_token = None
        self.auth_login = None
        if res.get("ok"):
            messagebox.showinfo("Аккаунт", "Выход выполнен.", parent=self.root)
        else:
            messagebox.showwarning("Аккаунт", res.get("error", "Ошибка выхода"), parent=self.root)
        self._show_main_menu()
        self._render_menu("account")

    def show_auth_status(self) -> None:
        if self.auth_token and self.auth_login:
            messagebox.showinfo("Аккаунт", f"Вы вошли как: {self.auth_login}", parent=self.root)
        else:
            messagebox.showinfo("Аккаунт", "Вход не выполнен.", parent=self.root)

    def open_reference_window(self) -> None:
        if self.reference_window is not None and self.reference_window.winfo_exists():
            self.reference_window.lift()
            self.reference_window.focus_force()
            return

        win = tk.Toplevel(self.root)
        self.reference_window = win
        win.title("Справочник способностей")
        win.geometry("760x620")
        win.configure(bg="#2b2b2b")
        win.transient(self.root)
        try:
            win.grab_set()
        except Exception:
            pass

        header = tk.Frame(win, bg="#2b2b2b")
        header.pack(fill=tk.X, padx=12, pady=(12, 6))
        tk.Label(
            header,
            text="Справочник способностей (50)",
            font=("Segoe UI", 14, "bold"),
            fg="white",
            bg="#2b2b2b",
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Таймер партии не ставится на паузу при открытии справочника.",
            font=("Segoe UI", 9),
            fg="#cccccc",
            bg="#2b2b2b",
        ).pack(anchor="w", pady=(2, 0))

        search_row = tk.Frame(win, bg="#2b2b2b")
        search_row.pack(fill=tk.X, padx=12, pady=(0, 8))
        tk.Label(search_row, text="Поиск:", font=("Segoe UI", 10), fg="white", bg="#2b2b2b").pack(side=tk.LEFT)
        self._reference_search_var = tk.StringVar()
        search_entry = tk.Entry(search_row, textvariable=self._reference_search_var, font=("Segoe UI", 10))
        search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(8, 0))
        search_entry.bind("<KeyRelease>", lambda _e: self._render_reference_list())

        body = tk.Frame(win, bg="#2b2b2b")
        body.pack(fill=tk.BOTH, expand=True, padx=12, pady=(0, 12))
        canvas = tk.Canvas(body, bg="#1f1f1f", highlightthickness=0)
        scrollbar = tk.Scrollbar(body, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self._reference_canvas = canvas

        list_frame = tk.Frame(canvas, bg="#1f1f1f")
        self._reference_list_frame = list_frame
        window_id = canvas.create_window((0, 0), window=list_frame, anchor="nw")

        def _on_frame_configure(_event=None):
            canvas.configure(scrollregion=canvas.bbox("all"))

        def _on_canvas_configure(event):
            canvas.itemconfigure(window_id, width=event.width)

        list_frame.bind("<Configure>", _on_frame_configure)
        canvas.bind("<Configure>", _on_canvas_configure)

        def _on_mousewheel(event):
            if not canvas.winfo_exists():
                return
            delta = event.delta
            if delta == 0 and hasattr(event, "num"):
                delta = 120 if event.num == 4 else -120
            canvas.yview_scroll(int(-1 * (delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)
        canvas.bind_all("<Button-4>", _on_mousewheel)
        canvas.bind_all("<Button-5>", _on_mousewheel)

        def _close(_event=None):
            if self.reference_window is not None and self.reference_window.winfo_exists():
                try:
                    canvas.unbind_all("<MouseWheel>")
                    canvas.unbind_all("<Button-4>")
                    canvas.unbind_all("<Button-5>")
                except Exception:
                    pass
                try:
                    win.grab_release()
                except Exception:
                    pass
                self.reference_window.destroy()
            self.reference_window = None
            self._reference_search_var = None
            self._reference_list_frame = None
            self._reference_canvas = None

        win.protocol("WM_DELETE_WINDOW", _close)
        win.bind("<Escape>", _close)
        win.bind_all("<Escape>", _close)
        search_entry.bind("<Escape>", _close)
        search_entry.focus_set()
        self._render_reference_list()

    def _reference_condition_text(self, ability) -> str:
        req = ability.requiredPieceType
        names = {"B": "слон", "P": "пешка", "N": "конь", "R": "ладья", "Q": "ферзь", "K": "король"}
        if req:
            return f"Требуется {names.get(req, req)} на доске"
        return "Без условий"

    def _render_reference_list(self) -> None:
        frame = self._reference_list_frame
        if frame is None or not frame.winfo_exists():
            return
        for child in frame.winfo_children():
            child.destroy()

        query = ""
        if self._reference_search_var is not None:
            query = self._reference_search_var.get().strip().lower()

        items = [ABILITY_POOL[d["id"]] for d in ABILITY_DEFINITIONS if d["id"] in ABILITY_POOL]
        if query:
            items = [a for a in items if query in a.name.lower() or query in a.id.lower()]

        if not items:
            tk.Label(
                frame,
                text="Ничего не найдено.",
                font=("Segoe UI", 10),
                fg="#dddddd",
                bg="#1f1f1f",
                pady=12,
            ).pack(anchor="w", padx=10, pady=10)
            return

        for i, ability in enumerate(items, start=1):
            row = tk.Frame(frame, bg="#2a2a2a", bd=1, relief=tk.SOLID)
            row.pack(fill=tk.X, padx=8, pady=4)
            title = f"{i}. {ability.name}"
            tk.Label(
                row,
                text=title,
                font=("Segoe UI", 10, "bold"),
                fg="#f5f5f5",
                bg="#2a2a2a",
                anchor="w",
                justify="left",
                wraplength=680,
            ).pack(fill=tk.X, padx=8, pady=(6, 2))
            tk.Label(
                row,
                text=ability.description,
                font=("Segoe UI", 9),
                fg="#dddddd",
                bg="#2a2a2a",
                anchor="w",
                justify="left",
                wraplength=680,
            ).pack(fill=tk.X, padx=8, pady=(0, 2))
            tk.Label(
                row,
                text=f"Условие доступности: {self._reference_condition_text(ability)}",
                font=("Segoe UI", 9, "italic"),
                fg="#b8d7ff",
                bg="#2a2a2a",
                anchor="w",
                justify="left",
                wraplength=680,
            ).pack(fill=tk.X, padx=8, pady=(0, 6))

        if self._reference_canvas is not None:
            self._reference_canvas.configure(scrollregion=self._reference_canvas.bbox("all"))

    def _build_ui(self) -> None:
        self.main = tk.Frame(self.root, bg="#2b2b2b")
        self.main.pack(fill=tk.BOTH, expand=True)

        # Board on the left/center
        board_wrap = tk.Frame(self.main, bg="#2b2b2b")
        board_wrap.pack(side=tk.LEFT, padx=16, pady=16, expand=True, anchor="center")
        self.canvas = tk.Canvas(
            board_wrap,
            width=BOARD_PIXELS,
            height=BOARD_PIXELS,
            highlightthickness=0,
            bg="#333333",
        )
        self.canvas.pack()

        # Right panel: abilities, players, timers, controls
        right = tk.Frame(self.main, bg="#2b2b2b", width=420, height=BOARD_PIXELS)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 16), pady=16)
        right.pack_propagate(False)

        # Opponent abilities (top)
        tk.Label(right, text="Способности оппонента", fg="#bbbbbb", bg="#2b2b2b", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 4))
        self.opponent_ability_buttons: list[tk.Button] = []
        self.opponent_ability_name_vars: list[tk.StringVar] = []
        self.opponent_ability_tooltips: list[ToolTip] = []
        for i in range(3):
            name_var = tk.StringVar(value=f"Ability {i+1}")
            self.opponent_ability_name_vars.append(name_var)
            btn = tk.Button(
                right,
                textvariable=name_var,
                font=("Segoe UI", 9),
                wraplength=380,
                justify="left",
                anchor="w",
                bg="#3a3a3a",
                fg="#aaaaaa",
                activebackground="#3a3a3a",
                activeforeground="#aaaaaa",
                disabledforeground="#9a9a9a",
                relief=tk.GROOVE,
                state=tk.DISABLED,
                takefocus=0,
            )
            btn.pack(fill=tk.X, pady=2)
            self.opponent_ability_buttons.append(btn)
            self.opponent_ability_tooltips.append(ToolTip(btn, ""))

        # Opponent name + timer
        self.opponent_name_var = tk.StringVar(value="Оппонент")
        self.opponent_name_label = tk.Label(right, textvariable=self.opponent_name_var, font=("Segoe UI", 12, "bold"), fg="white", bg="#2b2b2b")
        self.opponent_name_label.pack(pady=(10, 0))
        self.black_timer_var = tk.StringVar()
        self.black_timer_label = tk.Label(right, textvariable=self.black_timer_var, font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b")
        self.black_timer_label.pack()

        # VS
        tk.Label(right, text="VS", font=("Segoe UI", 14, "bold"), fg="#FFD54F", bg="#2b2b2b").pack(pady=4)

        # Player name + timer
        self.player_name_var = tk.StringVar(value="Игрок")
        self.player_name_label = tk.Label(right, textvariable=self.player_name_var, font=("Segoe UI", 12, "bold"), fg="white", bg="#2b2b2b")
        self.player_name_label.pack()
        self.white_timer_var = tk.StringVar()
        self.white_timer_label = tk.Label(right, textvariable=self.white_timer_var, font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b")
        self.white_timer_label.pack()

        # Your abilities (bottom)
        tk.Label(right, text="Ваши способности", fg="white", bg="#2b2b2b", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(10, 4))
        self.ability_buttons: list[tk.Button] = []
        self.ability_name_vars: list[tk.StringVar] = []
        self.ability_tooltips: list[ToolTip] = []
        for i in range(3):
            name_var = tk.StringVar(value=f"Ability {i+1}")
            self.ability_name_vars.append(name_var)
            btn = tk.Button(
                right,
                textvariable=name_var,
                font=("Segoe UI", 9),
                wraplength=380,
                justify="left",
                anchor="w",
                bg="#444444",
                fg="white",
                activebackground="#666666",
                activeforeground="white",
                disabledforeground="#888888",
                relief=tk.RAISED,
                command=lambda idx=i: self.on_ability_click(idx),
            )
            btn.pack(fill=tk.X, pady=2)
            self.ability_buttons.append(btn)
            self.ability_tooltips.append(ToolTip(btn, ""))

        # Hint
        self.phase_hint_var = tk.StringVar(value="Делай ход!")
        tk.Label(right, textvariable=self.phase_hint_var, font=("Segoe UI", 10, "bold"), fg="#FFD54F", bg="#2b2b2b").pack(pady=(8, 4))

        self.status_var = tk.StringVar()
        self.status_label = tk.Label(right, textvariable=self.status_var, font=("Segoe UI", 10), fg="#f2f2f2", bg="#2b2b2b", wraplength=380, justify="left")
        self.status_label.pack(anchor="w", pady=(4, 8))

        controls = tk.Frame(right, bg="#2b2b2b")
        controls.pack(fill=tk.X, pady=(4, 8))
        self.reset_btn = tk.Button(controls, text="Сбросить способность (1/ход)", command=self.on_reset_ability_prompt, bg="#5a4b2f", fg="white")
        self.reset_btn.pack(fill=tk.X, pady=2)
        self.cancel_ability_btn = tk.Button(controls, text="Отменить выбор способности", command=self.on_cancel_pending_ability, bg="#5a2f2f", fg="white")
        self.cancel_ability_btn.pack(fill=tk.X, pady=2)
        tk.Button(controls, text="Справочник (F1)", command=self.open_reference_window, bg="#4a4f6a", fg="white").pack(fill=tk.X, pady=2)
        self.force_skip_btn = tk.Button(
            controls,
            text="⚠ Пропустить ход (сброс)",
            command=lambda: self.on_force_skip_turn(manual=True),
            bg="#6b4a1f",
            fg="white",
            activebackground="#8a5f25",
            disabledforeground="#9a9a9a",
            state=tk.DISABLED,
        )
        self.force_skip_btn.pack(fill=tk.X, pady=2)
        tk.Button(controls, text="Выйти в главное меню", command=self.exit_game_to_menu_confirm, bg="#b35a00", fg="white").pack(fill=tk.X, pady=(8, 2))

    def _bind_events(self) -> None:
        self.canvas.bind("<Button-1>", self.on_board_click)
        self.root.bind("<F2>", lambda _e: self.on_force_skip_turn(manual=True))
        self.root.bind("<F1>", lambda _e: self.open_reference_window())

    def _schedule_tick(self) -> None:
        self._tick()
        self.root.after(200, self._schedule_tick)

    def _schedule_autosave(self) -> None:
        if self._autosave_job is not None:
            try:
                self.root.after_cancel(self._autosave_job)
            except Exception:
                pass
        self._autosave_job = self.root.after(self._autosave_interval_ms, self._autosave_tick)

    def _autosave_tick(self) -> None:
        if not self.state.game_over:
            self._autosave_async()
        self._schedule_autosave()

    def _autosave_async(self) -> None:
        with self._autosave_lock:
            if self._autosave_inflight:
                return
            self._autosave_inflight = True
            data = self._collect_save_data()
            save_path = self.save_path

        def worker() -> None:
            try:
                tmp_path = save_path + ".tmp"
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
                os.replace(tmp_path, save_path)
            except Exception:
                pass
            finally:
                with self._autosave_lock:
                    self._autosave_inflight = False

        threading.Thread(target=worker, daemon=True).start()

    def _offer_resume_saved_game(self) -> None:
        if not os.path.exists(self.save_path):
            return
        try:
            with open(self.save_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return
        resume = messagebox.askyesno(
            "Незавершённая партия",
            "Найдена незавершённая партия. Продолжить партию?",
            parent=self.root,
        )
        if resume:
            try:
                self._apply_loaded_data(data)
                self.state.status_message = f"Партия загружена из {self.save_path}"
            except Exception:
                messagebox.showerror("Ошибка", "Не удалось загрузить сохранённую партию.", parent=self.root)
                try:
                    os.remove(self.save_path)
                except Exception:
                    pass
        else:
            try:
                os.remove(self.save_path)
            except Exception:
                pass

    def _mark_action(self) -> None:
        self.last_action_ms = int(time.time() * 1000)

    def _is_stuck(self) -> bool:
        if self.state.game_over:
            return False
        return (int(time.time() * 1000) - self.last_action_ms) >= 30000

    def _tick(self) -> None:
        ms = int(time.time() * 1000)
        if self.last_tick_ms is None:
            self.last_tick_ms = ms
            return
        delta_ms = ms - self.last_tick_ms
        self.last_tick_ms = ms
        if getattr(self, "online_role", None) == "client":
            self._refresh_timers_only()
            self._update_force_skip_button()
            return
        if delta_ms <= 0 or self.state.game_over:
            self._refresh_timers_only()
            self._update_force_skip_button()
            if getattr(self, "online_role", None) == "host" and getattr(self, "game_server", None) is not None:
                try:
                    self.game_server.broadcast({"type": "state", "state": self.state.to_dict()})
                except Exception:
                    pass
            return
        self.engine.tick(self.state, delta_ms / 1000.0)
        self._refresh_timers_only()
        self._update_force_skip_button()
        if getattr(self, "online_role", None) == "host" and getattr(self, "game_server", None) is not None:
            try:
                self.game_server.broadcast({"type": "state", "state": self.state.to_dict()})
            except Exception:
                pass
        if self.state.game_over:
            self.draw()

    def _refresh_timers_only(self) -> None:
        self.white_timer_var.set(f"Белые: {self._fmt_time(self.state.white_time_sec)}")
        self.black_timer_var.set(f"Чёрные: {self._fmt_time(self.state.black_time_sec)}")
        active = self.state.active_color
        self.white_timer_label.configure(
            fg="#7CFC90" if active == WHITE and not self.state.game_over else "white"
        )
        self.black_timer_label.configure(
            fg="#7CFC90" if active == BLACK and not self.state.game_over else "white"
        )

    @staticmethod
    def _fmt_time(seconds: float) -> str:
        seconds = max(0, int(seconds + 0.999)) if seconds > 0 else 0
        m, s = divmod(int(seconds), 60)
        return f"{m:02d}:{s:02d}"

    def draw(self) -> None:
        if self.state.game_over:
            self._record_game_result()
        if getattr(self, "online_role", None) == "host" and getattr(self, "game_server", None) is not None:
            try:
                self.game_server.broadcast({"type": "state", "state": self.state.to_dict()})
            except Exception:
                pass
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
        for color in (WHITE, BLACK):
            if board.in_check(color):
                kpos = board.find_king(color)
                if kpos:
                    self._highlight_square(kpos[0], kpos[1], CHECK_COLOR)

        if self.invalid_square is not None:
            self._highlight_square(self.invalid_square[0], self.invalid_square[1], INVALID_COLOR)

        sel = self.state.selected_square
        if sel:
            self._highlight_square(sel[0], sel[1], SELECT_COLOR)
            for (r, c) in self.legal_targets:
                target = board.get(r, c)
                x = c * SQUARE_SIZE + SQUARE_SIZE // 2
                y = r * SQUARE_SIZE + SQUARE_SIZE // 2
                if target is not None:
                    self.canvas.create_rectangle(
                        c * SQUARE_SIZE + 3,
                        r * SQUARE_SIZE + 3,
                        (c + 1) * SQUARE_SIZE - 3,
                        (r + 1) * SQUARE_SIZE - 3,
                        outline=CAPTURE_COLOR,
                        width=4,
                    )
                else:
                    rad = 10
                    self.canvas.create_oval(x - rad, y - rad, x + rad, y + rad, fill=MOVE_DOT_COLOR, outline="")

        if self.state.pending_ability_source:
            r, c = self.state.pending_ability_source
            self.canvas.create_rectangle(
                c * SQUARE_SIZE + 2,
                r * SQUARE_SIZE + 2,
                (c + 1) * SQUARE_SIZE - 2,
                (r + 1) * SQUARE_SIZE - 2,
                outline="#4FC3F7",
                width=4,
            )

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
                self.canvas.create_text(x + 1, y + 2, text=piece.symbol, font=("Segoe UI Symbol", 38), fill="#222222")
                self.canvas.create_text(
                    x,
                    y,
                    text=piece.symbol,
                    font=("Segoe UI Symbol", 38),
                    fill="#FFFFFF" if piece.color == WHITE else "#111111",
                )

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
        # nicknames
        if self.online_role == "host":
            self.player_name_var.set(self.auth_login or "Игрок 1")
            self.opponent_name_var.set("Соперник")
        elif self.online_role == "client":
            self.player_name_var.set(self.auth_login or "Игрок 2")
            self.opponent_name_var.set("Хост")
        else:
            self.player_name_var.set(self.player_logins.get("white") or "Игрок 1")
            self.opponent_name_var.set(self.player_logins.get("black") or "Игрок 2")

        self.status_var.set(self.state.status_message)
        self._refresh_timers_only()

        hand = self.state.hand_for(self.state.active_color)
        for i, btn in enumerate(self.ability_buttons):
            if i < len(hand):
                ability = ABILITY_POOL.get(hand[i].ability_id)
                name = ability.name if ability else hand[i].ability_id
                prefix = ""
                if self.state.pending_ability == hand[i].ability_id:
                    prefix = "[Выбрано] "
                elif self.state.used_ability_slot.get(self.state.active_color) == i:
                    prefix = "[Использовано] "
                elif self.state.reset_ability_slot.get(self.state.active_color) == i:
                    prefix = "[Сброшено] "
                self.ability_name_vars[i].set(prefix + name)

                can_use, reason = self.engine.can_use_ability(self.state, self.state.active_color, i)
                tip = self._ability_tooltip(hand[i].ability_id, can_use, reason)
                self.ability_tooltips[i].set_text(tip)

                is_pending = self.state.pending_ability == hand[i].ability_id
                if self.state.game_over:
                    state_btn = tk.DISABLED
                elif is_pending:
                    state_btn = tk.NORMAL
                elif can_use:
                    state_btn = tk.NORMAL
                else:
                    state_btn = tk.DISABLED
                btn.configure(state=state_btn, bg="#2f6f3a" if is_pending else ("#444444" if state_btn == tk.NORMAL else "#3a3a3a"))
            else:
                self.ability_name_vars[i].set("-")
                self.ability_tooltips[i].set_text("")
                btn.configure(state=tk.DISABLED, bg="#3a3a3a")

        self._refresh_opponent_abilities_panel()

        can_use_any = False
        can_reset = False
        if not self.state.game_over:
            for i in range(3):
                if i < len(hand):
                    cu, _ = self.engine.can_use_ability(self.state, self.state.active_color, i)
                    if cu:
                        can_use_any = True
            can_reset = (
                self.state.turn_phase == "abilities"
                and not self.state.reset_used_this_turn
                and not self.state.ability_used_this_turn
                and not self.state.pending_ability
            )
        if self.state.game_over:
            self.phase_hint_var.set("Игра завершена.")
        elif can_use_any or can_reset:
            self.phase_hint_var.set("Можно использовать или сбросить способность.")
        else:
            self.phase_hint_var.set("Делай ход!")

        self.reset_btn.configure(state=(tk.NORMAL if (not self.state.game_over and can_reset) else tk.DISABLED))
        self.cancel_ability_btn.configure(state=(tk.NORMAL if self.state.pending_ability else tk.DISABLED))

        if self.force_skip_btn is not None:
            if self.state.game_over:
                self.force_skip_btn.configure(state=tk.DISABLED, bg="#6b4a1f")
            elif self._is_stuck():
                self.force_skip_btn.configure(state=tk.NORMAL, bg="#b35a00")
            else:
                self.force_skip_btn.configure(state=tk.DISABLED, bg="#6b4a1f")

    def _refresh_opponent_abilities_panel(self) -> None:
        if not hasattr(self, "opponent_ability_buttons"):
            return
        opponent = "black" if self.state.active_color == "white" else "white"
        hand = self.state.hand_for(opponent)
        for i, btn in enumerate(self.opponent_ability_buttons):
            if i < len(hand):
                ability = ABILITY_POOL.get(hand[i].ability_id)
                name = ability.name if ability else hand[i].ability_id
                self.opponent_ability_name_vars[i].set(name)
                tip = self._opponent_ability_tooltip(hand[i].ability_id)
                self.opponent_ability_tooltips[i].set_text(tip)
            else:
                self.opponent_ability_name_vars[i].set("-")
                self.opponent_ability_tooltips[i].set_text("")
            btn.configure(state=tk.DISABLED, bg="#3a3a3a", fg="#a8a8a8")

    def _ability_tooltip(self, ability_id: str, can_use: bool, reason: str) -> str:
        ability = ABILITY_POOL.get(ability_id)
        if not ability:
            return "Неизвестная способность"
        lines = [ability.name, "", ability.description, ""]
        req = ability.requiredPieceType
        req_names = {"B": "слон", "P": "пешка", "N": "конь", "R": "ладья", "Q": "ферзь", "K": "король"}
        if req:
            lines.append(f"Условие: на доске должна быть {req_names.get(req, req)}.")
        else:
            lines.append("Условие: нет требования по типу фигуры.")
        if ability_id in ("remote_capture", "remote_capture_non_queen"):
            lines.append("Ограничение: нельзя снимать ферзя.")
        if self.state.turn_phase != "abilities":
            lines.append("Сейчас недоступно: способности только в фазе 1.")
        elif self.state.pending_ability and self.state.pending_ability != ability_id:
            lines.append("Сейчас недоступно: завершите/отмените выбранную способность.")
        elif self.state.used_ability_slot.get(self.state.active_color) is not None and not can_use:
            if reason == "Ability already used this turn":
                lines.append("Недоступно: способность уже использована в этот ход.")
            elif reason:
                lines.append(f"Недоступно: {self._ru_reason(reason)}")
            else:
                lines.append("Недоступно в этот ход.")
        elif self.state.reset_ability_slot.get(self.state.active_color) is not None and reason == "Reset already used this turn":
            lines.append("Недоступно: в этот ход уже был сброс способности.")
        elif not can_use and reason:
            lines.append(f"Недоступно: {self._ru_reason(reason)}")
        else:
            lines.append("Доступно: можно использовать в фазе 1.")
        return "\n".join(lines)

    def _opponent_ability_tooltip(self, ability_id: str) -> str:
        ability = ABILITY_POOL.get(ability_id)
        if not ability:
            return "Неизвестная способность"
        req = ability.requiredPieceType
        req_names = {"B": "слон", "P": "пешка", "N": "конь", "R": "ладья", "Q": "ферзь", "K": "король"}
        condition = f"Нужна фигура: {req_names.get(req, req)}." if req else "Нет требования по типу фигуры."
        extra = ""
        if ability_id in ("remote_capture", "remote_capture_non_queen"):
            extra = "\nОграничение: нельзя снимать ферзя."
        return f"{ability.name}\n\n{ability.description}\n\nУсловие доступности: {condition}{extra}\n\nТолько просмотр."

    def _ru_reason(self, reason: str) -> str:
        mapping = {
            "Game is over": "игра завершена",
            "Not your turn": "сейчас не ваш ход",
            "Abilities can only be used in Phase 1": "способности доступны только в Фазе 1",
            "Ability already used this turn": "в этом ходу уже использована способность",
            "Reset already used this turn": "в этом ходу уже выполнен сброс",
            "Finish or cancel pending ability first": "сначала завершите или отмените выбор способности",
            "Invalid ability": "некорректная способность",
            "Unknown ability": "неизвестная способность",
            "This ability was already used/reset this turn": "эта способность уже использована/сброшена в этом ходу",
            "Not in ability phase": "сейчас не Фаза 1",
            "End ability phase before moving": "сначала завершите Фазу способностей",
            "Not your piece": "это не ваша фигура",
            "Illegal move": "недопустимый ход",
            "This piece is frozen": "эта фигура заморожена",
            "You must continue with the selected piece": "нужно продолжать ход той же фигурой",
            "Wrong piece for double move": "для двойного хода выбрана неверная фигура",
            "No valid enemy piece to target": "нет подходящей цели у противника",
            "Not enough own pieces to swap": "недостаточно своих фигур для обмена",
            "Opponent has no abilities to steal": "у противника нет способностей для кражи",
            "No enemy piece to freeze": "нет фигуры противника для заморозки",
        }
        if reason in mapping:
            return mapping[reason]
        if reason.startswith("No ") and reason.endswith(" available"):
            name = reason[len("No ") : -len(" available")]
            names = {"bishop": "слона", "pawn": "пешки", "knight": "коня", "rook": "ладьи", "queen": "ферзя", "king": "короля"}
            return f"на доске нет {names.get(name, name)}"
        return reason

    def _flash_invalid_square(self, row: int, col: int) -> None:
        self.invalid_square = (row, col)
        if self.invalid_square_job is not None:
            try:
                self.root.after_cancel(self.invalid_square_job)
            except Exception:
                pass
        self.draw()
        self.invalid_square_job = self.root.after(450, self._clear_invalid_square)

    def _clear_invalid_square(self) -> None:
        self.invalid_square = None
        self.invalid_square_job = None
        self.draw()

    def _show_error(self, message: str) -> None:
        messagebox.showerror("Недопустимое действие", message, parent=self.root)

    def on_board_click(self, event: tk.Event) -> None:
        col = event.x // SQUARE_SIZE
        row = event.y // SQUARE_SIZE
        if not (0 <= row < 8 and 0 <= col < 8):
            return
        self.handle_board_click(row, col)

    def handle_board_click(self, row: int, col: int) -> None:
        if self.state.game_over:
            return
        if getattr(self, "online_role", None) == "client":
            if getattr(self, "game_client", None) is not None:
                self.game_client.send({"type": "click", "row": row, "col": col})
            return
        self._mark_action()
        self._mark_action()

        if self.state.pending_ability:
            result = self.engine.handle_square_click_for_ability(self.state, row, col)
            if not result.get("ok"):
                self._flash_invalid_square(row, col)
                self.state.status_message = self._ru_reason(result.get("error", "Ability action failed"))
                self._show_error(self.state.status_message)
            else:
                if result.get("double_move") and self.state.selected_square:
                    self.legal_targets = [m.end for m in self.engine.legal_moves_for_square(self.state, *self.state.selected_square)]
            self.draw()
            return

        # Abilities are optional: allow moving directly in the abilities phase.
        # (No separate "end phase" button is required.)

        board = self.state.board
        piece = board.get(row, col)
        selected = self.state.selected_square

        if selected is None:
            if piece and piece.color == board.turn:
                moves = self.engine.legal_moves_for_square(self.state, row, col)
                if not moves and self.engine._is_frozen(self.state, board.turn, row, col):
                    msg = "Эта фигура заморожена и не может ходить."
                    self.state.status_message = msg
                    self._flash_invalid_square(row, col)
                    self._show_error(msg)
                    self.draw()
                    return
                self.state.selected_square = (row, col)
                self.legal_targets = [m.end for m in moves]
                self.state.status_message = f"Выбрана фигура {sq_to_alg(row, col)}. Выберите клетку для хода."
            else:
                if piece is not None:
                    self._flash_invalid_square(row, col)
                    msg = "Сейчас ход другой стороны."
                    self.state.status_message = msg
                    self._show_error(msg)
                else:
                    self.state.status_message = "Выберите свою фигуру для хода."
            self.draw()
            return

        if piece and piece.color == board.turn:
            dm = self.state.double_move_piece.get(self.state.active_color)
            if dm and tuple(dm.get("pos", [])) != (row, col):
                msg = "Двойной ход: нужно продолжать той же фигурой."
                self.state.status_message = msg
                self._flash_invalid_square(row, col)
                self._show_error(msg)
                self.draw()
                return
            moves = self.engine.legal_moves_for_square(self.state, row, col)
            if not moves and self.engine._is_frozen(self.state, board.turn, row, col):
                msg = "Эта фигура заморожена и не может ходить."
                self.state.status_message = msg
                self._flash_invalid_square(row, col)
                self._show_error(msg)
                self.draw()
                return
            self.state.selected_square = (row, col)
            self.legal_targets = [m.end for m in moves]
            self.state.status_message = f"Выбрана фигура {sq_to_alg(row, col)}. Выберите клетку для хода."
            self.draw()
            return

        if (row, col) in self.legal_targets:
            result = self.engine.move_piece(self.state, selected, (row, col), promotion="Q")
            if not result.get("ok"):
                self._flash_invalid_square(row, col)
                msg = self._ru_reason(result.get("error", "Illegal move"))
                self.state.status_message = msg
                self._show_error(msg)
            else:
                if result.get("continue_turn") and self.state.selected_square:
                    self.legal_targets = [
                        m.end for m in self.engine.legal_moves_for_square(self.state, *self.state.selected_square)
                    ]
                    self.draw()
                    return
                self.state.selected_square = None
                self.legal_targets = []
        else:
            self._flash_invalid_square(row, col)
            msg = "Недопустимый ход для выбранной фигуры."
            self.state.status_message = msg
            self._show_error(msg)
            self.state.selected_square = None
            self.legal_targets = []
        self.draw()

    def on_ability_click(self, index: int) -> None:
        if getattr(self, "online_role", None) == "client" and getattr(self, "game_client", None) is not None:
            self.game_client.send({"type": "ability_click", "index": index})
            return
        if self.state.game_over:
            return
        self._mark_action()
        self._mark_action()
        color = self.state.active_color
        result = self.engine.begin_ability(self.state, color, index)
        if not result.get("ok"):
            msg = self._ru_reason(result.get("error", "Cannot use ability"))
            self.state.status_message = msg
            self._show_error(msg)
        else:
            if result.get("double_move") and self.state.selected_square:
                self.legal_targets = [m.end for m in self.engine.legal_moves_for_square(self.state, *self.state.selected_square)]
        self.draw()

    def on_cancel_pending_ability(self) -> None:
        if getattr(self, "online_role", None) == "client" and getattr(self, "game_client", None) is not None:
            self.game_client.send({"type": "cancel_ability"})
            return
        if self.state.pending_ability:
            self.engine.cancel_pending_ability(self.state)
            self.state.status_message = "Выбор способности отменён."
            self._mark_action()
            self.draw()

    def on_end_phase(self) -> None:
        if getattr(self, "online_role", None) == "client" and getattr(self, "game_client", None) is not None:
            self.game_client.send({"type": "end_phase"})
            return
        result = self.engine.end_ability_phase(self.state)
        if not result.get("ok"):
            msg = self._ru_reason(result.get("error", "Cannot end phase"))
            self.state.status_message = msg
            self._show_error(msg)
        else:
            self._mark_action()
        self.draw()

    def _update_force_skip_button(self) -> None:
        if not self.force_skip_btn:
            return
        if self.state.game_over:
            self.force_skip_btn.configure(state=tk.DISABLED)
            return
        if self._is_stuck():
            self.force_skip_btn.configure(state=tk.NORMAL, bg="#b35a00")
        else:
            self.force_skip_btn.configure(state=tk.DISABLED, bg="#6b4a1f")

    def on_force_skip_turn(self, manual: bool = False) -> None:
        if self.state.game_over:
            return
        if manual:
            ok = messagebox.askyesno(
                "Пропустить ход",
                "Вы уверены? Ход будет завершён без применения эффекта способности.",
                parent=self.root,
            )
            if not ok:
                return
            reason = "manual-f2"
        else:
            reason = "idle-timeout"
        res = self.engine.force_skip_turn(self.state, reason=reason)
        if not res.get("ok"):
            self._show_error(self._ru_reason(res.get("error", "Cannot skip turn")))
        self.legal_targets = []
        self.invalid_square = None
        self.last_tick_ms = int(time.time() * 1000)
        self._mark_action()
        self.draw()

    def on_reset_ability_prompt(self) -> None:
        if self.state.game_over or self.state.reset_used_this_turn or self.state.ability_used_this_turn or self.state.pending_ability or self.state.turn_phase != "abilities":
            msg = "Сброс доступен только в Фазе 1 и только один раз за ход (если способность не использовалась)."
            self.state.status_message = msg
            self._show_error(msg)
            self.draw()
            return
        hand = self.state.hand_for(self.state.active_color)
        if not hand:
            return
        win = tk.Toplevel(self.root)
        win.title("Сбросить способность")
        win.configure(bg="#2b2b2b")
        win.geometry("380x240")
        tk.Label(
            win,
            text="Выберите способность для сброса (без применения эффекта). Замена произойдёт в конце хода.",
            fg="white",
            bg="#2b2b2b",
            wraplength=340,
            justify="left",
        ).pack(padx=10, pady=10)
        for i, inst in enumerate(hand):
            ab = ABILITY_POOL.get(inst.ability_id)
            name = ab.name if ab else inst.ability_id
            tk.Button(
                win,
                text=name,
                wraplength=320,
                justify="left",
                command=lambda idx=i: self._do_reset(win, idx),
                bg="#444",
                fg="white",
            ).pack(fill=tk.X, padx=10, pady=4)

    def _do_reset(self, win: tk.Toplevel, idx: int) -> None:
        res = self.engine.reset_ability(self.state, self.state.active_color, idx)
        if not res.get("ok"):
            messagebox.showerror("Сброс способности", self._ru_reason(res.get("error", "Ошибка")), parent=win)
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
        self.invalid_square = None
        self._result_recorded = False
        self.player_logins = {}
        self._mark_action()
        self.draw()

    def _collect_save_data(self) -> dict:
        data = self.state.to_dict()
        data["save_version"] = 1
        data["saved_at"] = time.time()
        return data

    def _apply_loaded_data(self, data: dict) -> None:
        self.state = GameState.from_dict(data)
        self.engine = AbilityEngine()
        self.legal_targets = []
        self.last_tick_ms = None
        self.invalid_square = None
        self.state.selected_square = None
        self.state.pending_ability = None
        self.state.pending_ability_source = None
        self.state.active_color = self.state.board.turn
        if not self.state.status_message:
            self.state.status_message = self.state.board.status_text()
        if "turn_phase" not in data:
            self.state.turn_phase = "abilities"
        self._mark_action()

    def save_game(self, silent: bool = False) -> bool:
        try:
            data = self._collect_save_data()
            tmp_path = self.save_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, self.save_path)
            if not silent:
                self.state.status_message = f"Партия сохранена: {self.save_path}"
                self.draw()
            return True
        except Exception as e:
            if not silent:
                messagebox.showerror("Сохранение", f"Не удалось сохранить: {e}")
            return False

    def load_game(self) -> None:
        if not os.path.exists(self.save_path):
            messagebox.showinfo("Загрузка", f"Файл сохранения не найден: {self.save_path}")
            return
        try:
            with open(self.save_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            self._apply_loaded_data(data)
            self.state.status_message = f"Партия загружена: {self.save_path}"
            self.draw()
        except Exception as e:
            messagebox.showerror("Загрузка", f"Не удалось загрузить: {e}")


    def _build_main_menu(self) -> None:
        self.menu_frame = tk.Frame(self.root, bg="#2b2b2b")
        self.menu_title_var = tk.StringVar(value="More than Chess")
        self._render_menu("main")

    def _clear_menu(self) -> None:
        if self.menu_frame is None:
            return
        for child in self.menu_frame.winfo_children():
            child.destroy()

    def _show_main_menu(self) -> None:
        if self.main.winfo_manager():
            self.main.pack_forget()
        if self.menu_frame is not None and not self.menu_frame.winfo_manager():
            self.menu_frame.pack(fill=tk.BOTH, expand=True)
        self._render_menu("main")

    def _hide_main_menu(self) -> None:
        if self.menu_frame is not None and self.menu_frame.winfo_manager():
            self.menu_frame.pack_forget()

    def _show_game(self) -> None:
        self._hide_main_menu()
        if not self.main.winfo_manager():
            self.main.pack(fill=tk.BOTH, expand=True)

    def _render_menu(self, screen: str) -> None:
        self.menu_screen = screen
        self._clear_menu()
        if self.menu_frame is None:
            return
        frame = self.menu_frame
        tk.Label(frame, text="More than Chess", font=("Segoe UI", 24, "bold"), fg="white", bg="#2b2b2b").pack(pady=(40, 20))

        if screen == "main":
            self._menu_button(frame, "Начать игру", lambda: self._render_menu("start"))
            self._menu_button(frame, "Загрузить игру", lambda: self._render_menu("load"))
            account_label = "Аккаунт" if self.auth_token else "Войти / Зарегистрироваться"
            self._menu_button(frame, account_label, lambda: self._render_menu("account"))
            self._menu_button(frame, "Настройки", lambda: self._render_menu("settings"))
            self._menu_button(frame, "Помощь", self.open_reference_window)
            self._menu_button(frame, "Выход", self._confirm_exit)

        elif screen == "start":
            self._menu_button(frame, "Играть оффлайн (на одном устройстве)", lambda: self._render_menu("offline_setup"))
            self._menu_button(frame, "Играть онлайн", lambda: self._render_menu("online"))
            self._menu_button(frame, "Назад", lambda: self._render_menu("main"))

        elif screen == "online":
            self._menu_button(frame, "Случайный противник", self._online_random)
            self._menu_button(frame, "Создать партию", lambda: self._render_menu("create"))
            self._menu_button(frame, "Подключиться к партии", lambda: self._render_menu("join"))
            self._menu_button(frame, "Назад", lambda: self._render_menu("start"))

        elif screen == "create":
            self._render_create_form(frame)

        elif screen == "join":
            self._render_join_form(frame)

        elif screen == "offline_setup":
            self._render_offline_setup(frame)

        elif screen == "lobby":
            self._render_lobby(frame)

        elif screen == "load":
            self._render_load_menu(frame)

        elif screen == "account":
            self._render_account_menu(frame)

        elif screen == "settings":
            self._render_settings(frame)

    def _menu_button(self, parent, text, command) -> None:
        tk.Button(
            parent,
            text=text,
            command=command,
            font=("Segoe UI", 12),
            bg="#1565C0",
            fg="white",
            activebackground="#1E88E5",
            width=40,
            pady=8,
        ).pack(pady=6)

    def _start_offline(self) -> None:
        self.mode = "offline"
        self.online_role = None
        self.current_player_color = None
        self._result_recorded = False
        self.new_game()
        self._show_game()

    def _online_random(self) -> None:
        messagebox.showinfo("Онлайн", "Поиск случайного противника (заглушка).", parent=self.root)

    def _render_create_form(self, frame) -> None:
        tk.Label(frame, text="Создание онлайн-партии", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))

        tk.Label(frame, text="Время игроку (мин):", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40)
        self.create_time_var = tk.StringVar(value="10")
        time_row = tk.Frame(frame, bg="#2b2b2b")
        time_row.pack(fill=tk.X, padx=40, pady=4)
        for t in ("1", "5", "10", "15", "60"):
            tk.Radiobutton(time_row, text=t, variable=self.create_time_var, value=t, fg="white", bg="#2b2b2b", selectcolor="#444").pack(side=tk.LEFT, padx=4)

        tk.Label(frame, text="Добавочное время за ход (сек):", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40, pady=(8, 0))
        self.create_inc_var = tk.StringVar(value="0")
        inc_row = tk.Frame(frame, bg="#2b2b2b")
        inc_row.pack(fill=tk.X, padx=40, pady=4)
        for t in ("0", "0.5", "1", "2", "5", "10", "15", "30", "60"):
            tk.Radiobutton(inc_row, text=t, variable=self.create_inc_var, value=t, fg="white", bg="#2b2b2b", selectcolor="#444").pack(side=tk.LEFT, padx=2)

        tk.Label(frame, text="Сторона:", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40, pady=(8, 0))
        self.create_side_var = tk.StringVar(value="random")
        side_row = tk.Frame(frame, bg="#2b2b2b")
        side_row.pack(fill=tk.X, padx=40, pady=4)
        for val, txt in (("random", "Случайно"), ("white", "Я белыми"), ("black", "Я чёрными")):
            tk.Radiobutton(side_row, text=txt, variable=self.create_side_var, value=val, fg="white", bg="#2b2b2b", selectcolor="#444").pack(side=tk.LEFT, padx=4)

        def do_create():
            import uuid
            self.room_code = uuid.uuid4().hex[:6].upper()
            self.room_settings = {
                "time_min": self.create_time_var.get(),
                "increment_sec": self.create_inc_var.get(),
                "side": self.create_side_var.get(),
            }
            self.opponent_connected = False
            self.online_role = "host"
            if GameServer is not None:
                if self.game_server is not None:
                    try:
                        self.game_server.stop()
                    except Exception:
                        pass
                try:
                    game_port = int(os.environ.get("GAME_PORT", "8766"))
                except ValueError:
                    game_port = 8766
                try:
                    self.game_server = GameServer(port=game_port, room_code=self.room_code)
                except OSError:
                    self.game_server = GameServer(port=0, room_code=self.room_code)
                self.game_server.settings = dict(self.room_settings)
                self.game_server.on_client_connect = lambda _c: self.root.after(0, self._host_on_client_connect)
                self.game_server.on_message = lambda _c, msg: self.root.after(0, lambda m=msg, c=_c: self._host_on_message(c, m))
                self.game_server.on_client_disconnect = lambda _c: self.root.after(0, self._host_on_disconnect)
            self._render_menu("lobby")

        tk.Button(frame, text="Создать партию", command=do_create, bg="#2E7D32", fg="white", pady=8, width=24).pack(pady=12)
        tk.Button(frame, text="Назад", command=lambda: self._render_menu("online"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _render_join_form(self, frame) -> None:
        tk.Label(frame, text="Подключение к партии", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))
        tk.Label(frame, text="Адрес хоста:", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40)
        self.join_host_var = tk.StringVar(value="127.0.0.1")
        tk.Entry(frame, textvariable=self.join_host_var, font=("Segoe UI", 12)).pack(fill=tk.X, padx=40, pady=4)
        tk.Label(frame, text="Порт:", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40)
        self.join_port_var = tk.StringVar(value="8766")
        tk.Entry(frame, textvariable=self.join_port_var, font=("Segoe UI", 12)).pack(fill=tk.X, padx=40, pady=4)
        tk.Label(frame, text="Код комнаты:", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40)
        self.join_code_var = tk.StringVar()
        tk.Entry(frame, textvariable=self.join_code_var, font=("Segoe UI", 12)).pack(fill=tk.X, padx=40, pady=4)

        info = getattr(self, "join_room_info", None)
        if info:
            s = info.get("settings", {})
            tk.Label(frame, text=f"Параметры: время {s.get('time_min')} мин, добавка {s.get('increment_sec')} сек, сторона {s.get('side')}", fg="#7CFC90", bg="#2b2b2b", wraplength=400).pack(pady=8)

        def do_connect():
            if GameClient is None:
                messagebox.showerror("Онлайн", "Сеть недоступна.", parent=self.root)
                return
            host = self.join_host_var.get().strip()
            try:
                port = int(self.join_port_var.get().strip())
            except ValueError:
                messagebox.showerror("Онлайн", "Неверный порт.", parent=self.root)
                return
            code = self.join_code_var.get().strip().upper()
            if self.game_client is not None:
                try:
                    self.game_client.close()
                except Exception:
                    pass
            self.game_client = GameClient(host, port)
            self.game_client.on_message = lambda msg: self.root.after(0, lambda m=msg: self._client_on_message(m))
            self.game_client.on_disconnect = lambda: self.root.after(0, self._client_on_disconnect)
            if not self.game_client.connect():
                messagebox.showerror("Онлайн", "Не удалось подключиться.", parent=self.root)
                return
            self.game_client.send({"type": "join", "code": code})
            self.join_pending_code = code

        tk.Button(frame, text="Подключиться", command=do_connect, bg="#1565C0", fg="white", pady=8, width=24).pack(pady=6)

        if getattr(self, "join_room_info", None):
            tk.Button(frame, text="Войти в партию", command=self._client_join_game, bg="#2E7D32", fg="white", pady=8, width=24).pack(pady=6)

        tk.Button(frame, text="Назад", command=lambda: self._render_menu("online"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _client_on_message(self, msg: dict) -> None:
        if not isinstance(msg, dict):
            return
        mtype = msg.get("type")
        if mtype == "room_info":
            self.join_room_info = msg
            if getattr(self, "menu_screen", None) == "join":
                self._render_menu("join")
        elif mtype == "joined":
            pass
        elif mtype == "start":
            self.state = GameState.from_dict(msg["state"])
            self.engine = AbilityEngine()
            self.legal_targets = []
            self.last_tick_ms = int(time.time() * 1000)
            self.invalid_square = None
            self.online_role = "client"
            host_side = msg.get("host_side", "white")
            self.current_player_color = "black" if host_side == "white" else "white"
            self._result_recorded = False
            self.player_logins = {}
            if self.auth_login:
                self.player_logins[self.current_player_color] = self.auth_login
            self.mode = "game"
            self._show_game()
            self.draw()
        elif mtype == "state":
            self.state = GameState.from_dict(msg["state"])
            self.legal_targets = []
            if self.state.selected_square:
                try:
                    self.legal_targets = [m.end for m in self.engine.legal_moves_for_square(self.state, *self.state.selected_square)]
                except Exception:
                    pass
            self.last_tick_ms = int(time.time() * 1000)
            self.draw()

    def _client_on_disconnect(self) -> None:
        messagebox.showwarning("Онлайн", "Соединение потеряно.", parent=self.root)

    def _client_join_game(self) -> None:
        # request already connected; game starts when host sends start
        messagebox.showinfo("Онлайн", "Ожидание начала партии от хоста.", parent=self.root)

    def _render_lobby(self, frame) -> None:
        tk.Label(frame, text="Комната создана", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))
        code = self.room_code or ""
        code_lbl = tk.Label(frame, text=code, font=("Segoe UI", 20, "bold"), fg="#7CFC90", bg="#2b2b2b", cursor="hand2")
        code_lbl.pack(pady=8)
        code_lbl.bind("<Button-1>", lambda _e: self._copy_room_code(code))
        tk.Label(frame, text="Нажмите на код, чтобы скопировать", fg="#cccccc", bg="#2b2b2b").pack()
        port = getattr(self.game_server, "port", None) if self.game_server is not None else None
        tk.Label(frame, text=f"Порт для подключения: {port or 8766}", fg="white", bg="#2b2b2b").pack(pady=4)
        tk.Label(frame, text="Сообщите сопернику ваш IP-адрес и порт (или используйте VPN/LAN).", fg="#cccccc", bg="#2b2b2b", wraplength=400).pack(pady=4)

        s = self.room_settings or {}
        tk.Label(frame, text=f"Время: {s.get('time_min')} мин, добавка: {s.get('increment_sec')} сек, сторона: {s.get('side')}", fg="white", bg="#2b2b2b").pack(pady=8)

        status = "Ожидание подключения соперника..." if not getattr(self, "opponent_connected", False) else "Соперник подключился. Можно начинать."
        tk.Label(frame, text=status, fg="#cccccc", bg="#2b2b2b").pack(pady=8)

        start_btn = tk.Button(frame, text="Начать партию", bg="#808080", fg="white", pady=8, width=24, state=tk.DISABLED)
        if getattr(self, "opponent_connected", False):
            start_btn.configure(bg="#2E7D32", state=tk.NORMAL, command=self._host_start_game)
        start_btn.pack(pady=6)
        tk.Button(frame, text="Назад", command=lambda: self._render_menu("create"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _host_on_client_connect(self) -> None:
        self.opponent_connected = True
        if getattr(self, "menu_screen", None) == "lobby":
            self._render_menu("lobby")

    def _host_on_disconnect(self) -> None:
        self.opponent_connected = False
        if getattr(self, "menu_screen", None) == "lobby":
            self._render_menu("lobby")

    def _host_on_message(self, client, msg: dict) -> None:
        if not isinstance(msg, dict):
            return
        mtype = msg.get("type")
        if mtype == "join":
            if msg.get("code") == self.room_code:
                if self.game_server is not None:
                    self.game_server.send(client, {"type": "room_info", "settings": self.room_settings})
                    self.game_server.send(client, {"type": "joined"})
                self.opponent_connected = True
                if getattr(self, "menu_screen", None) == "lobby":
                    self._render_menu("lobby")
        elif mtype == "click":
            try:
                self.handle_board_click(int(msg.get("row")), int(msg.get("col")))
            except Exception:
                pass
        elif mtype == "ability_click":
            try:
                self.on_ability_click(int(msg.get("index")))
            except Exception:
                pass
        elif mtype == "end_phase":
            self.on_end_phase()
        elif mtype == "cancel_ability":
            self.on_cancel_pending_ability()
        elif mtype == "force_skip":
            self.on_force_skip_turn(manual=False)

    def _host_start_game(self) -> None:
        side = (self.room_settings or {}).get("side", "random")
        if side == "random":
            import random
            side = random.choice(["white", "black"])
        self.current_player_color = side
        self.player_logins = {}
        if self.auth_login:
            self.player_logins[side] = self.auth_login
        self.engine = AbilityEngine()
        self.state = self.engine.start_new_game()
        tmin = float((self.room_settings or {}).get("time_min", "10"))
        self.state.white_time_sec = tmin * 60.0
        self.state.black_time_sec = tmin * 60.0
        self.legal_targets = []
        self.last_tick_ms = None
        self.invalid_square = None
        self._result_recorded = False
        self.mode = "game"
        self._show_game()
        if self.game_server is not None:
            self.game_server.broadcast({"type": "start", "state": self.state.to_dict(), "host_side": side})

    def _render_offline_setup(self, frame) -> None:
        tk.Label(frame, text="Настройка оффлайн-партии", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))

        # Player 1
        tk.Label(frame, text="Игрок 1 (белые):", fg="white", bg="#2b2b2b", font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=40, pady=(8, 2))

        def refresh_p1():
            if self.offline_p1_mode == "account" and self.offline_p1_login:
                p1_status.set(f"Аккаунт: {self.offline_p1_login}")
            else:
                p1_status.set("Игрок 1")

        p1_status = tk.StringVar()
        refresh_p1()
        tk.Label(frame, textvariable=p1_status, fg="#cccccc", bg="#2b2b2b").pack(anchor="w", padx=40)
        p1_row = tk.Frame(frame, bg="#2b2b2b")
        p1_row.pack(fill=tk.X, padx=40, pady=2)

        def p1_guest():
            self.offline_p1_mode = "guest"
            refresh_p1()
            self._render_menu("offline_setup")

        def p1_account():
            self.offline_p1_mode = "account"
            if not self.offline_p1_login:
                self.open_auth_dialog(slot=1)
            else:
                refresh_p1()
                self._render_menu("offline_setup")

        tk.Button(p1_row, text="Игрок 1", command=p1_guest, bg=("#2E7D32" if self.offline_p1_mode == "guest" else "#444444"), fg="white").pack(side=tk.LEFT, padx=2)
        tk.Button(p1_row, text="Аккаунт", command=p1_account, bg=("#2E7D32" if self.offline_p1_mode == "account" else "#444444"), fg="white").pack(side=tk.LEFT, padx=2)
        tk.Button(p1_row, text="Сменить аккаунт", command=lambda: self.open_auth_dialog(slot=1), bg="#1565C0", fg="white").pack(side=tk.LEFT, padx=2)

        # Player 2
        tk.Label(frame, text="Игрок 2 (чёрные):", fg="white", bg="#2b2b2b", font=("Segoe UI", 11, "bold")).pack(anchor="w", padx=40, pady=(8, 2))

        def refresh_p2():
            if self.offline_p2_mode == "account" and self.offline_p2_login:
                p2_status.set(f"Аккаунт: {self.offline_p2_login}")
            else:
                p2_status.set("Игрок 2")

        p2_status = tk.StringVar()
        refresh_p2()
        tk.Label(frame, textvariable=p2_status, fg="#cccccc", bg="#2b2b2b").pack(anchor="w", padx=40)
        p2_row = tk.Frame(frame, bg="#2b2b2b")
        p2_row.pack(fill=tk.X, padx=40, pady=2)

        def p2_guest():
            self.offline_p2_mode = "guest"
            refresh_p2()
            self._render_menu("offline_setup")

        def p2_account():
            self.offline_p2_mode = "account"
            if not self.offline_p2_login:
                self.open_auth_dialog(slot=2)
            else:
                refresh_p2()
                self._render_menu("offline_setup")

        tk.Button(p2_row, text="Игрок 2", command=p2_guest, bg=("#2E7D32" if self.offline_p2_mode == "guest" else "#444444"), fg="white").pack(side=tk.LEFT, padx=2)
        tk.Button(p2_row, text="Аккаунт", command=p2_account, bg=("#2E7D32" if self.offline_p2_mode == "account" else "#444444"), fg="white").pack(side=tk.LEFT, padx=2)
        tk.Button(p2_row, text="Сменить аккаунт", command=lambda: self.open_auth_dialog(slot=2), bg="#1565C0", fg="white").pack(side=tk.LEFT, padx=2)

        tk.Label(frame, text="Время игроку (мин):", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40, pady=(8, 0))
        self.offline_time_var = tk.StringVar(value="10")
        time_row = tk.Frame(frame, bg="#2b2b2b")
        time_row.pack(fill=tk.X, padx=40, pady=4)
        for t in ("1", "5", "10", "15", "60"):
            tk.Radiobutton(time_row, text=t, variable=self.offline_time_var, value=t, fg="white", bg="#2b2b2b", selectcolor="#444").pack(side=tk.LEFT, padx=4)

        tk.Label(frame, text="Добавочное время за ход (сек):", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40, pady=(8, 0))
        self.offline_inc_var = tk.StringVar(value="0")
        inc_row = tk.Frame(frame, bg="#2b2b2b")
        inc_row.pack(fill=tk.X, padx=40, pady=4)
        for t in ("0", "0.5", "1", "2", "5", "10", "15", "30", "60"):
            tk.Radiobutton(inc_row, text=t, variable=self.offline_inc_var, value=t, fg="white", bg="#2b2b2b", selectcolor="#444").pack(side=tk.LEFT, padx=2)

        tk.Label(frame, text="Сторона (первый ход):", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40, pady=(8, 0))
        self.offline_side_var = tk.StringVar(value="white")
        side_row = tk.Frame(frame, bg="#2b2b2b")
        side_row.pack(fill=tk.X, padx=40, pady=4)
        for val, txt in (("white", "Белые"), ("black", "Чёрные"), ("random", "Случайно")):
            tk.Radiobutton(side_row, text=txt, variable=self.offline_side_var, value=val, fg="white", bg="#2b2b2b", selectcolor="#444").pack(side=tk.LEFT, padx=4)

        def do_start():
            p1 = self.offline_p1_login if self.offline_p1_mode == "account" else None
            p2 = self.offline_p2_login if self.offline_p2_mode == "account" else None
            if p1 and p2 and p1 == p2:
                messagebox.showerror("Оффлайн", "Нельзя играть против самого себя. Выберите разных игроков.", parent=self.root)
                return
            self.mode = "offline"
            self.online_role = None
            self.current_player_color = None
            self.engine = AbilityEngine()
            self.state = self.engine.start_new_game()
            try:
                tmin = float(self.offline_time_var.get())
            except ValueError:
                tmin = 10.0
            self.state.white_time_sec = tmin * 60.0
            self.state.black_time_sec = tmin * 60.0
            self.legal_targets = []
            self.last_tick_ms = None
            self.invalid_square = None
            self._result_recorded = False
            self.player_logins = {}
            if p1:
                self.player_logins["white"] = p1
            if p2:
                self.player_logins["black"] = p2
            self._show_game()
            self.draw()

        tk.Button(frame, text="Начать партию", command=do_start, bg="#2E7D32", fg="white", pady=8, width=24).pack(pady=12)
        tk.Button(frame, text="Назад", command=lambda: self._render_menu("start"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _copy_room_code(self, code: str) -> None:
        try:
            self.root.clipboard_clear()
            self.root.clipboard_append(code)
            messagebox.showinfo("Код комнаты", f"Код {code} скопирован в буфер обмена.", parent=self.root)
        except Exception:
            pass

    def _render_load_menu(self, frame) -> None:
        tk.Label(frame, text="Загрузить игру", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))
        tk.Label(frame, text="1. Незавершённая онлайн-партия (если есть).", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40)
        tk.Label(frame, text="2. Последняя оффлайн-партия.", fg="white", bg="#2b2b2b").pack(anchor="w", padx=40)
        tk.Button(frame, text="Загрузить оффлайн-партию", command=self.load_game, bg="#1565C0", fg="white", pady=6, width=28).pack(pady=8)
        tk.Button(frame, text="Назад", command=lambda: self._render_menu("main"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _render_account_menu(self, frame) -> None:
        tk.Label(frame, text="Аккаунт", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))
        if self.auth_token and self.auth_login:
            tk.Label(frame, text=f"Вы вошли как: {self.auth_login}", fg="white", bg="#2b2b2b").pack(pady=6)
            try:
                from repositories import UserRepository
                from services import UserService
                profile = UserService(UserRepository()).ensure_profile(self.auth_login)
                tk.Label(frame, text=f"Рейтинг: {profile.rating}", fg="white", bg="#2b2b2b").pack(pady=2)
                tk.Label(frame, text=f"Победы: {profile.wins}  Поражения: {profile.losses}  Ничьи: {profile.draws}", fg="white", bg="#2b2b2b").pack(pady=2)
            except Exception:
                tk.Label(frame, text="Статистика недоступна.", fg="#cccccc", bg="#2b2b2b").pack(pady=6)
            tk.Button(frame, text="Выйти из аккаунта", command=self.auth_logout, bg="#b35a00", fg="white", pady=6, width=24).pack(pady=6)
        else:
            tk.Button(frame, text="Вход / Регистрация", command=self.open_auth_dialog, bg="#1565C0", fg="white", pady=6, width=24).pack(pady=6)
        tk.Button(frame, text="Назад", command=lambda: self._render_menu("main"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _render_settings(self, frame) -> None:
        tk.Label(frame, text="Настройки", font=("Segoe UI", 16, "bold"), fg="white", bg="#2b2b2b").pack(pady=(20, 10))
        tk.Label(frame, text="Настройки (заглушка).", fg="#cccccc", bg="#2b2b2b").pack(pady=8)
        tk.Button(frame, text="Назад", command=lambda: self._render_menu("main"), bg="#444444", fg="white", pady=6, width=24).pack()

    def _record_game_result(self) -> None:
        if self._result_recorded:
            return
        self._result_recorded = True
        logins = getattr(self, "player_logins", {}) or {}
        if not logins and self.auth_login and self.current_player_color:
            logins = {self.current_player_color: self.auth_login}
        if not logins:
            return
        try:
            from repositories import UserRepository
            from services import UserService
            from chess_logic import WHITE, BLACK
            repo = UserRepository()
            svc = UserService(repo)
            winner = self.state.winner
            for color, login in logins.items():
                if not login:
                    continue
                svc.ensure_profile(login)
                if winner is None:
                    svc.record_result(login, "draw")
                elif winner == color:
                    svc.record_result(login, "win")
                else:
                    svc.record_result(login, "loss")
        except Exception:
            pass

    def exit_game_to_menu_confirm(self) -> None:
        if not self.state.game_over:
            ok = messagebox.askyesno("Выход в меню", "Выйти в главное меню? Текущая партия будет засчитана как техническое поражение.", parent=self.root)
            if not ok:
                return
            opponent = "black" if self.state.active_color == "white" else "white"
            if self.current_player_color:
                opponent = "black" if self.current_player_color == "white" else "white"
            self.state.winner = opponent
            self.state.game_over = True
            self.state.status_message = "Техническое поражение (выход в меню)."
            self._record_game_result()
        # stop network
        if self.game_server is not None:
            try:
                self.game_server.stop()
            except Exception:
                pass
            self.game_server = None
        if self.game_client is not None:
            try:
                self.game_client.close()
            except Exception:
                pass
            self.game_client = None
        self.online_role = None
        self.mode = "menu"
        self._show_main_menu()

    def _confirm_exit(self) -> None:
        if messagebox.askyesno("Выход", "Выйти из приложения?", parent=self.root):
            self._on_close()

    def _on_close(self) -> None:
        # best-effort synchronous save on exit
        try:
            self.save_game(silent=True)
        except Exception:
            pass
        if self._autosave_job is not None:
            try:
                self.root.after_cancel(self._autosave_job)
            except Exception:
                pass
        self.root.destroy()

def run_gui() -> None:
    root = tk.Tk()
    root.option_add('*Font', ('Segoe UI', 10))
    ChessGUI(root)
    root.mainloop()
