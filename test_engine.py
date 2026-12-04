# -*- coding: utf-8 -*-
"""
test_engine.py — 自動測試引擎是否正常

執行：python -m unittest -v
這些測試用自己定義的小設定，不依賴 rules.py，所以你改 rules.py 不會讓測試壞掉。
"""

import unittest

import pandas as pd

from engine import (ERROR_LABEL, UNMATCHED_LABEL, Category, Settings,
                    SpecialRule, classify, compare)

COLS = {"抽樣率": "RATE", "min_cpk": "CPK", "spec": "SPEC", "站點類別": "TYPE"}


def make_cfg(special=None, cats=None, mode="relative"):
    return Settings(
        columns=COLS,
        categories=cats or [
            Category("ECD 低", lambda s: s["站點類別"] == "ECD" and s["min_cpk"] < 1.5, standard_rate=50),
            Category("ECD 高", lambda s: s["站點類別"] == "ECD" and s["min_cpk"] >= 1.5, standard_rate=25),
        ],
        special_rules=special or [],
        required_fields=list(COLS),
        mode=mode, high_th=20, low_th=20,
        normal_label="正常", high_label="過高", low_label="過低",
    )


def df_of(*rows):
    return pd.DataFrame(rows, columns=["OPER_NAME", "TYPE", "RATE", "CPK", "SPEC"])


def run(df, cfg):
    return classify(df, "OPER_NAME", cfg).set_index("OPER_NAME")


class TestCompare(unittest.TestCase):
    def test_relative_percent(self):
        self.assertEqual(compare(31, 25, "relative", 20, 20)[0], "high")    # +24
        self.assertEqual(compare(30, 25, "relative", 20, 20), ("normal", 20))  # 剛好門檻
        self.assertEqual(compare(19, 25, "relative", 20, 20)[0], "low")     # -24

    def test_absolute_percent(self):
        self.assertEqual(compare(31, 25, "absolute", 5, 5)[0], "high")      # +6 個百分點
        self.assertEqual(compare(30, 25, "absolute", 5, 5)[0], "normal")    # 剛好 +5


class TestClassify(unittest.TestCase):
    def test_basic(self):
        out = run(df_of(
            ("A", "ECD", 50, 1.2, "S"),
            ("B", "ECD", 50, 1.8, "S"),
            ("C", "ECD", 10, 1.8, "S"),
            ("D", "THK", 10, 1.8, "S"),
        ), make_cfg())
        self.assertEqual(out.loc["A", "分類"], "正常")   # 50 vs 50
        self.assertEqual(out.loc["B", "分類"], "過高")   # 50 vs 25
        self.assertEqual(out.loc["C", "分類"], "過低")   # 10 vs 25
        self.assertEqual(out.loc["D", "分類"], UNMATCHED_LABEL)

    def test_percent_string(self):
        out = run(df_of(("A", "ECD", "25%", 1.8, "S")), make_cfg())
        self.assertEqual(out.loc["A", "分類"], "正常")

    def test_special_rule_overrides(self):
        cfg = make_cfg(special=[
            SpecialRule("特殊X", lambda s: s["spec"] == "NO_SPEC", "spec={spec}"),
            SpecialRule("特殊Y", lambda s: s["初步分類"] == "過高" and s["min_cpk"] > 2, "cpk={min_cpk}"),
        ])
        out = run(df_of(
            ("A", "ECD", 25, 1.8, "NO_SPEC"),
            ("B", "ECD", 50, 2.5, "S"),
            ("C", "ECD", 50, 1.8, "S"),
        ), cfg)
        self.assertEqual(out.loc["A", "分類"], "特殊X")
        self.assertEqual(out.loc["A", "初步分類"], "正常")
        self.assertTrue(out.loc["A", "原因"].startswith("spec=NO_SPEC"))
        self.assertEqual(out.loc["B", "分類"], "特殊Y")
        self.assertEqual(out.loc["C", "分類"], "過高")  # 沒符合特殊規則，維持初步分類

    def test_first_special_rule_wins(self):
        cfg = make_cfg(special=[SpecialRule("先", lambda s: True), SpecialRule("後", lambda s: True)])
        out = run(df_of(("A", "ECD", 25, 1.8, "S")), cfg)
        self.assertEqual(out.loc["A", "分類"], "先")

    def test_missing_value(self):
        out = run(df_of(("A", "ECD", 25, None, "S")), make_cfg())
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)

    def test_inconsistent_values_in_group(self):
        out = run(df_of(("A", "ECD", 25, 1.8, "S"), ("A", "ECD", 50, 1.8, "S")), make_cfg())
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)
        self.assertIn("多個不同值", out.loc["A", "原因"])

    def test_repeated_rows_ok(self):
        out = run(df_of(("A", "ECD", 25, 1.8, "S"), ("A", "ECD", 25, 1.8, "S")), make_cfg())
        self.assertEqual(out.loc["A", "分類"], "正常")

    def test_error_does_not_stop_others(self):
        cats = [Category("壞", lambda s: s["站點類別"] == "BAD" and 1 / 0, standard_rate=25),
                Category("好", lambda s: True, standard_rate=25)]
        out = run(df_of(("A", "BAD", 25, 1.8, "S"), ("B", "ECD", 25, 1.8, "S")), make_cfg(cats=cats))
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)
        self.assertEqual(out.loc["B", "分類"], "正常")

    def test_missing_column(self):
        out = run(pd.DataFrame({"OPER_NAME": ["A"], "RATE": [25]}), make_cfg())
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)


if __name__ == "__main__":
    unittest.main()
