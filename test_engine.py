# -*- coding: utf-8 -*-
"""
test_engine.py — 自動測試引擎是否正常

執行：python -m unittest -v
這些測試用自己寫的小規則，不依賴 rules.py，所以你改 rules.py 不會讓測試壞掉。
"""

import unittest

import pandas as pd

from engine import ERROR_LABEL, UNMATCHED_LABEL, Rule, classify


def simple_summary(group):
    return {"min_cpk": float(group["CPK"].min())}


RULES = [
    Rule("低", "過低", lambda s: s["min_cpk"] < 1.0, "cpk={min_cpk}"),
    Rule("高", "過高", lambda s: s["min_cpk"] >= 2.0, "cpk={min_cpk}"),
]


class TestClassify(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame({
            "OPER_NAME": ["A", "A", "B", "C"],
            "CPK": [2.5, 0.9, 2.2, 1.5],
        })

    def test_labels(self):
        out = classify(self.df, "OPER_NAME", simple_summary, RULES).set_index("OPER_NAME")
        self.assertEqual(out.loc["A", "分類"], "過低")       # 取最低 0.9
        self.assertEqual(out.loc["B", "分類"], "過高")
        self.assertEqual(out.loc["C", "分類"], UNMATCHED_LABEL)

    def test_first_match_wins(self):
        rules = [Rule("先", "X", lambda s: True), Rule("後", "Y", lambda s: True)]
        out = classify(self.df, "OPER_NAME", simple_summary, rules)
        self.assertTrue((out["分類"] == "X").all())

    def test_reason_formatting(self):
        out = classify(self.df, "OPER_NAME", simple_summary, RULES).set_index("OPER_NAME")
        self.assertEqual(out.loc["A", "原因"], "cpk=0.9")

    def test_error_does_not_stop_others(self):
        def bad_summary(group):
            if group["OPER_NAME"].iloc[0] == "B":
                raise ValueError("壞資料")
            return simple_summary(group)
        out = classify(self.df, "OPER_NAME", bad_summary, RULES).set_index("OPER_NAME")
        self.assertEqual(out.loc["B", "分類"], ERROR_LABEL)
        self.assertEqual(out.loc["A", "分類"], "過低")

    def test_missing_group_column(self):
        with self.assertRaises(KeyError):
            classify(self.df, "NOT_EXIST", simple_summary, RULES)


if __name__ == "__main__":
    unittest.main()
