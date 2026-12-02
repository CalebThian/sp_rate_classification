# -*- coding: utf-8 -*-
"""
test_engine.py — 自動測試引擎是否正常

執行：python -m unittest -v
這些測試用自己定義的小類別，不依賴 rules.py，所以你改 rules.py 不會讓測試壞掉。
"""

import unittest

import pandas as pd

from engine import (ERROR_LABEL, HIGH_LABEL, LOW_LABEL, NORMAL_LABEL,
                    UNMATCHED_LABEL, Category, classify, compare)


def summary(group):
    return {
        "type": group["TYPE"].iloc[0],
        "min_cpk": float(group["CPK"].min()),
        "目前抽樣率": float(group["RATE"].iloc[0]),
    }


CATS = [
    Category("ECD 低", lambda s: s["type"] == "ECD" and s["min_cpk"] < 1.5, standard_rate=0.5),
    Category("ECD 高", lambda s: s["type"] == "ECD" and s["min_cpk"] >= 1.5, standard_rate=0.25),
]


class TestCompare(unittest.TestCase):
    def test_relative(self):
        self.assertEqual(compare(0.31, 0.25, "relative", 0.2, 0.2)[0], HIGH_LABEL)  # +24%
        self.assertEqual(compare(0.30, 0.25, "relative", 0.2, 0.2)[0], NORMAL_LABEL)  # 剛好 +20%
        self.assertEqual(compare(0.19, 0.25, "relative", 0.2, 0.2)[0], LOW_LABEL)  # -24%

    def test_absolute(self):
        self.assertEqual(compare(0.31, 0.25, "absolute", 0.05, 0.05)[0], HIGH_LABEL)
        self.assertEqual(compare(0.27, 0.25, "absolute", 0.05, 0.05)[0], NORMAL_LABEL)

    def test_bad_mode(self):
        with self.assertRaises(ValueError):
            compare(0.3, 0.25, "xxx", 0.2, 0.2)


class TestClassify(unittest.TestCase):
    def run_df(self, df, cats=CATS):
        return classify(df, "OPER_NAME", summary, cats).set_index("OPER_NAME")

    def test_category_and_label(self):
        df = pd.DataFrame({
            "OPER_NAME": ["A", "A", "B", "C"],
            "TYPE": ["ECD", "ECD", "ECD", "THK"],
            "CPK": [2.0, 1.2, 1.8, 2.0],
            "RATE": [0.5, 0.5, 0.5, 0.1],
        })
        out = self.run_df(df)
        self.assertEqual(out.loc["A", "製程類別"], "ECD 低")  # min cpk 1.2
        self.assertEqual(out.loc["A", "分類"], NORMAL_LABEL)  # 0.5 vs 0.5
        self.assertEqual(out.loc["B", "製程類別"], "ECD 高")
        self.assertEqual(out.loc["B", "分類"], HIGH_LABEL)    # 0.5 vs 0.25
        self.assertEqual(out.loc["C", "分類"], UNMATCHED_LABEL)

    def test_category_threshold_override(self):
        cats = [Category("X", lambda s: True, standard_rate=0.25, high_threshold=1.5)]
        df = pd.DataFrame({"OPER_NAME": ["A"], "TYPE": ["ECD"], "CPK": [2.0], "RATE": [0.5]})
        self.assertEqual(self.run_df(df, cats).loc["A", "分類"], NORMAL_LABEL)  # +100% < 150%

    def test_missing_value(self):
        df = pd.DataFrame({"OPER_NAME": ["A"], "TYPE": ["ECD"], "CPK": [2.0], "RATE": [float("nan")]})
        self.assertEqual(self.run_df(df).loc["A", "分類"], ERROR_LABEL)

    def test_error_does_not_stop_others(self):
        df = pd.DataFrame({
            "OPER_NAME": ["A", "B"], "TYPE": ["ECD", "ECD"], "CPK": [2.0, 2.0], "RATE": [0.25, 0.25],
        })
        def bad(group):
            if group["OPER_NAME"].iloc[0] == "B":
                raise ValueError("壞資料")
            return summary(group)
        out = classify(df, "OPER_NAME", bad, CATS).set_index("OPER_NAME")
        self.assertEqual(out.loc["B", "分類"], ERROR_LABEL)
        self.assertEqual(out.loc["A", "分類"], NORMAL_LABEL)

    def test_missing_group_column(self):
        with self.assertRaises(KeyError):
            classify(pd.DataFrame({"X": [1]}), "OPER_NAME", summary, CATS)


if __name__ == "__main__":
    unittest.main()
