# -*- coding: utf-8 -*-
"""test_charts.py — 測試統計圖表（執行：python -m unittest -v）"""

import os
import tempfile
import unittest

import numpy as np
import pandas as pd

from charts import (breakdown_text, gap_bin_edges, make_html_report, make_png_charts,
                    split_by_threshold, type_breakdown)
from engine import Category, Settings, SpecialRule, classify

try:
    import matplotlib  # noqa: F401
    HAS_MPL = True
except ImportError:
    HAS_MPL = False
try:
    import plotly  # noqa: F401
    HAS_PLOTLY = True
except ImportError:
    HAS_PLOTLY = False


def sample_result():
    df = pd.DataFrame({
        "OPER_NAME": ["A", "A", "B", "C", "D", "E", None],
        "KEY": ["K1", "K2", "K1", "K1", "K1", "K1", "K1"],
        "RATE": [25, 50, 10, 30, 25, None, 25],
        "CPK": [1.8, 1.8, 1.8, 1.8, 0.5, 1.8, 1.8],
    })
    cfg = Settings(
        columns={"抽樣率": "RATE", "min_cpk": "CPK"},
        categories=[Category("蝕刻類", lambda s: True, standard_rate=25)],
        special_rules=[SpecialRule("低Cpk", lambda s: s["min_cpk"] < 1.0)],
        required_fields=["抽樣率"],
        normal_label="正常", high_label="過高", low_label="過低",
    )
    return classify(df, ["OPER_NAME", "KEY"], cfg), cfg


class TestBins(unittest.TestCase):
    def test_threshold_value_falls_in_normal_bin(self):
        _, cfg = sample_result()
        g = pd.Series([-90, -20, 0, 20, 21, 100, 200])
        edges = np.asarray(gap_bin_edges(g, cfg))
        parts, _, _ = split_by_threshold(g, cfg)
        self.assertEqual([len(p) for p in parts], [1, 3, 3])  # ±20 算正常
        # 每一箱只屬於一個區間
        owner = [set() for _ in range(len(edges) - 1)]
        for i, part in enumerate(parts):
            for idx in np.nonzero(np.histogram(part, bins=edges)[0])[0]:
                owner[idx].add(i)
        self.assertTrue(all(len(o) <= 1 for o in owner))


class TestTypeBreakdown(unittest.TestCase):
    def df(self, types, labels):
        return pd.DataFrame({"分類": labels, "站點類別": types})

    def test_counts_per_type(self):
        df = self.df(["ECD", "ECD", "THK", "REG", "REG", "REG", "REG"],
                     ["過高", "過高", "過高", "過高", "過高", "過高", "正常"])
        table, colors = type_breakdown(df, ["過高", "過低", "正常"])
        self.assertEqual(table.loc["過高"].to_dict(), {"REG": 3, "ECD": 2, "THK": 1})
        self.assertEqual(table.loc["正常"].to_dict(), {"REG": 1, "ECD": 0, "THK": 0})
        self.assertEqual(breakdown_text(table.loc["過高"], len(df)), "6 組（86%）：REG 3、ECD 2、THK 1")
        self.assertEqual(list(table.index), ["過高", "正常"])        # 分類照固定順序

    def test_color_follows_type(self):
        a, ca = type_breakdown(self.df(["ECD", "THK"], ["過高", "過高"]), ["過高"])
        b, cb = type_breakdown(self.df(["ECD", "THK"], ["正常", "正常"]), ["正常"])
        self.assertEqual(ca["ECD"], cb["ECD"])

    def test_blank_and_too_many_types(self):
        types = ["A"] * 7 + ["B"] * 6 + ["C"] * 5 + ["D"] * 4 + ["E"] * 3 + ["F"] * 2 + ["G"] + [None]
        table, colors = type_breakdown(self.df(types, ["過高"] * len(types)), ["過高"])
        self.assertIn("其他", table.columns)                         # F、G 合併成其他
        self.assertIn("（空白）", table.columns)
        self.assertEqual(int(table.loc["過高"].sum()), len(types))


@unittest.skipUnless(HAS_MPL, "沒有安裝 matplotlib")
class TestPng(unittest.TestCase):
    def test_creates_five_pngs(self):
        result, cfg = sample_result()
        d = tempfile.mkdtemp()
        files = make_png_charts(result, cfg, ["OPER_NAME", "KEY"], d)
        self.assertEqual(len(files), 5)
        self.assertTrue(all(os.path.getsize(f) > 1000 for f in files))

    def test_all_errors_does_not_crash(self):
        result, cfg = sample_result()
        result = result.assign(分類="無法判斷", 差距=np.nan, 標準抽樣率=np.nan)
        files = make_png_charts(result, cfg, ["OPER_NAME", "KEY"], tempfile.mkdtemp())
        self.assertGreaterEqual(len(files), 1)  # 至少有分類數量圖


@unittest.skipUnless(HAS_PLOTLY, "沒有安裝 plotly")
class TestHtml(unittest.TestCase):
    def test_creates_offline_html(self):
        result, cfg = sample_result()
        path = os.path.join(tempfile.mkdtemp(), "統計圖表.html")
        make_html_report(result, cfg, ["OPER_NAME", "KEY"], path)
        html = open(path, encoding="utf-8").read()
        self.assertIn("Sampling Rate 分類統計", html)
        self.assertIn("K2", html)                     # 組合名稱在 hover 資料中
        self.assertIn("plotly.js v", html)            # plotly 程式碼已內嵌
        self.assertNotIn('<script src="http', html)   # 不從網路載入，離線也能開


if __name__ == "__main__":
    unittest.main()
