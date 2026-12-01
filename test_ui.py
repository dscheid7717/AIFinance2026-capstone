"""Tests for ui.py's formatters and HTML helpers (display only; no finance here).

Run from the capstone folder:   python -m unittest test_ui -v
"""

import math
import unittest

import ui

M = "−"


class Formatters(unittest.TestCase):
    def test_missing_values_are_an_em_dash(self):
        for f in (ui.fmt_money, ui.fmt_money_big, ui.fmt_pct, ui.fmt_pp, ui.fmt_bp, ui.fmt_delta, ui.fmt_ratio):
            self.assertEqual(f(None), "—", f.__name__)
            self.assertEqual(f(math.nan), "—", f.__name__)

    def test_negative_numbers_use_a_true_minus(self):
        self.assertEqual(ui.fmt_money(-3.5), M + "$3.50")
        self.assertEqual(ui.fmt_pct(-1.25), M + "1.25%")
        self.assertEqual(ui.fmt_pp(-3.7), M + "3.70 pp")
        self.assertEqual(ui.fmt_delta(-63.46), M + "63.5%")
        self.assertNotIn("-", ui.fmt_delta(-63.46))

    def test_deltas_are_always_signed(self):
        self.assertEqual(ui.fmt_delta(2.5), "+2.5%")
        self.assertEqual(ui.fmt_pp(0.5), "+0.50 pp")
        self.assertEqual(ui.fmt_bp(-21), M + "21 bp")

    def test_money_and_dates(self):
        self.assertEqual(ui.fmt_money(221.3), "$221.30")
        self.assertEqual(ui.fmt_money_big(4_300_000), "$4.3T")
        self.assertEqual(ui.fmt_money_big(812_400), "$812.4B")
        self.assertEqual(ui.fmt_money_big(950), "$950M")
        self.assertEqual(ui.fmt_ratio(2.807), "2.81×")
        self.assertEqual(ui.fmt_date("2026-10-14"), "14 Oct 2026")
        self.assertEqual(ui.fmt_date(None), "—")


class Html(unittest.TestCase):
    def test_text_is_escaped(self):
        self.assertIn("&lt;b&gt;", ui.pill("pass", "<b>"))
        html = ui.table_html([{"key": "a", "label": "A"}], [{"a": "<script>"}])
        self.assertNotIn("<script>", html)

    def test_pills_carry_a_glyph_and_a_word(self):
        self.assertIn("✓ MEETS", ui.pill("pass", "MEETS"))
        self.assertIn("✕ FAIL", ui.pill("fail", "FAIL"))

    def test_table_shows_missing_cells_as_a_dash_and_highlights_rows(self):
        html = ui.table_html([{"key": "a", "label": "A"}, {"key": "s", "label": "S", "kind": "pill"}],
                             [{"a": None, "s": ("warn", "WEAKENED")}, {"a": 1, "s": None}], highlight=1)
        self.assertIn("—", html)
        self.assertIn("! WEAKENED", html)
        self.assertEqual(html.count('class="hl"'), 1)


if __name__ == "__main__":
    unittest.main()
