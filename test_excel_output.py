# -*- coding: utf-8 -*-
"""test_excel_output.py — 測試 Excel 輸出（執行：python -m unittest -v）"""

import os
import tempfile
import unittest

import pandas as pd

try:
    import openpyxl
except ImportError:  # 沒有安裝 openpyxl 時，略過寫 Excel 的測試
    openpyxl = None

from engine import Category, Settings, classify, clean_raw
from excel_output import build_output, to_excel_value, write_excel


class TestToExcelValue(unittest.TestCase):
    def test_values(self):
        self.assertEqual(to_excel_value("25"), 25)
        self.assertEqual(to_excel_value("1.33"), 1.33)
        self.assertEqual(to_excel_value("007"), "007")                # 開頭 0 保持文字
        self.assertEqual(to_excel_value("1234567890123456"), "1234567890123456")  # 太長保持文字
        self.assertEqual(to_excel_value("25%"), "25%")
        self.assertEqual(to_excel_value("蝕刻"), "蝕刻")
        self.assertIsNone(to_excel_value(""))


class TestBuildOutput(unittest.TestCase):
    def setUp(self):
        self.raw = pd.DataFrame({
            "OPER_NAME": ["A", "A", "Ｂ", ""],
            "LOT": ["007", "008", "009", "010"],
            "RATE": ["25", "25", "50", "25"],
            "CPK": ["1.8", "1.8", "", "1.8"],
            "分類": ["舊", "", "", ""],
        })
        cfg = Settings(
            columns={"抽樣率": "RATE", "min_cpk": "CPK"},
            categories=[Category("X", lambda s: s["min_cpk"] >= 1.5, standard_rate=25)],
            special_rules=[], required_fields=["抽樣率"],
            normal_label="正常", high_label="過高", low_label="過低",
        )
        self.result = classify(clean_raw(self.raw), "OPER_NAME", cfg)

    def test_rows_and_columns_kept(self):
        out, cols = build_output(self.raw, self.result, "OPER_NAME")
        self.assertEqual(len(out), len(self.raw))
        self.assertEqual(list(out.columns)[:5], list(self.raw.columns))
        self.assertEqual(cols, ["分類_2", "製程類別", "原因"])  # 原檔已有「分類」，不覆蓋
        self.assertEqual(out["分類"].tolist()[0], "舊")
        self.assertEqual(out["LOT"].tolist()[0], "007")

    def test_labels_per_row(self):
        out, cols = build_output(self.raw, self.result, "OPER_NAME")
        labels = out[cols[0]].tolist()
        self.assertEqual(labels[:2], ["正常", "正常"])     # 同站點每列都填
        self.assertEqual(labels[2], "無法判斷")             # 全形 Ｂ 對得到，cpk 空值
        self.assertIn("空值", out[cols[2]].tolist()[2])
        self.assertEqual(out[cols[1]].tolist()[:2], ["X", "X"])   # 製程類別
        self.assertTrue(pd.isna(out[cols[1]].tolist()[3]))         # 無法判斷 → 空白
        self.assertEqual(labels[3], "無法判斷")             # 站點名稱空白
        self.assertEqual(out["OPER_NAME"].tolist()[2], "Ｂ")  # 原文字保持不變

    @unittest.skipIf(openpyxl is None, "沒有安裝 openpyxl")
    def test_write_excel(self):
        out, cols = build_output(self.raw, self.result, "OPER_NAME")
        path = os.path.join(tempfile.mkdtemp(), "結果.xlsx")
        write_excel(path, out, cols, self.result)
        wb = openpyxl.load_workbook(path)
        self.assertEqual(wb.sheetnames, ["分類結果", "站點彙總"])
        ws = wb["分類結果"]
        self.assertEqual(ws.max_row, 5)
        self.assertEqual(ws.cell(row=1, column=7).value, "製程類別")
        self.assertEqual(ws.cell(row=1, column=8).value, "原因")
        self.assertEqual(ws.cell(row=2, column=3).value, 25)          # 數字是數字
        self.assertEqual(ws.cell(row=2, column=2).value, "007")       # 代碼保持文字


class TestBuildOutputWithKey(unittest.TestCase):
    def test_rows_get_their_own_key_result(self):
        raw = pd.DataFrame({
            "OPER_NAME": ["A", "A", "A", "Ａ"],
            "KEY": ["K1", "K2", "", "K2"],
            "RATE": ["25", "50", "10", "50"],
            "CPK": ["1.8"] * 4,
        })
        cfg = Settings(
            columns={"抽樣率": "RATE", "min_cpk": "CPK"},
            categories=[Category("X", lambda s: True, standard_rate=25)],
            special_rules=[], required_fields=["抽樣率"],
            normal_label="正常", high_label="過高", low_label="過低",
        )
        result = classify(clean_raw(raw), ["OPER_NAME", "KEY"], cfg)
        out, cols = build_output(raw, result, ["OPER_NAME", "KEY"])
        self.assertEqual(out[cols[0]].tolist(), ["正常", "過高", "過低", "過高"])
        self.assertEqual(len(result), 3)  # A+K1、A+K2、A+空白（全形 Ａ 與 A 視為同一站點）


if __name__ == "__main__":
    unittest.main()
