# -*- coding: utf-8 -*-
import os
import tempfile
import unittest

try:
    import tkinter as tk
except Exception:  # pragma: no cover
    tk = None

from abilities import ABILITY_DEFINITIONS
from gui import ChessGUI


class TestGUIReference(unittest.TestCase):
    def setUp(self):
        if tk is None:
            self.skipTest("tkinter not available")
        try:
            self.root = tk.Tk()
            self.root.withdraw()
        except Exception as e:  # pragma: no cover
            self.skipTest(f"Tk unavailable: {e}")
        self._tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".json")
        self._tmp.close()
        os.unlink(self._tmp.name)
        self.gui = ChessGUI(self.root, save_path=self._tmp.name)
        self.root.update()

    def tearDown(self):
        if hasattr(self, "gui"):
            try:
                self.gui._on_close()
            except Exception:
                try:
                    self.root.destroy()
                except Exception:
                    pass
        try:
            if os.path.exists(self._tmp.name):
                os.unlink(self._tmp.name)
        except Exception:
            pass

    def test_f1_opens_reference_and_esc_closes(self):
        self.assertIsNone(self.gui.reference_window)
        self.root.event_generate("<F1>")
        self.root.update()
        self.assertIsNotNone(self.gui.reference_window)
        self.assertTrue(self.gui.reference_window.winfo_exists())
        # contains all abilities
        self.assertIsNotNone(self.gui._reference_list_frame)
        labels = [w for w in self.gui._reference_list_frame.winfo_children()]
        self.assertEqual(len(labels), len(ABILITY_DEFINITIONS))
        # close by Esc
        self.gui.reference_window.focus_force()
        self.gui.reference_window.update()
        self.gui.reference_window.event_generate("<Escape>")
        self.root.update()
        self.assertTrue(self.gui.reference_window is None or not self.gui.reference_window.winfo_exists())

    def test_reference_has_search_and_condition_text(self):
        self.gui.open_reference_window()
        self.root.update()
        self.assertIsNotNone(self.gui._reference_search_var)
        # search narrows list
        self.gui._reference_search_var.set("Конь")
        self.gui._render_reference_list()
        self.root.update()
        children = self.gui._reference_list_frame.winfo_children()
        self.assertTrue(0 < len(children) < len(ABILITY_DEFINITIONS))
        # ensure condition text present in rendered labels
        texts = []
        for card in children:
            for w in card.winfo_children():
                if isinstance(w, tk.Label):
                    texts.append(w.cget("text"))
        self.assertTrue(any("Условие доступности:" in t for t in texts))
        self.assertTrue(any(("Требуется" in t) or ("Без условий" in t) for t in texts))


if __name__ == "__main__":
    unittest.main()
