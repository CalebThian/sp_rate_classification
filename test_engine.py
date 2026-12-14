# -*- coding: utf-8 -*-
"""
test_engine.py — 自動測試引擎是否正常

執行：python -m unittest -v
這些測試用自己定義的小設定，不依賴 rules.py，所以你改 rules.py 不會讓測試壞掉。
"""

import os
import tempfile
import unittest

import pandas as pd

from engine import (ERROR_LABEL, UNMATCHED_LABEL, Category, Settings,
                    SpecialRule, classify, compare, is_missing, read_csv,
                    RuleFormatError)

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


ENCODINGS = ["utf-8-sig", "cp950", "big5hkscs", "gb18030"]
CHINESE_CSV = "站點名稱,站點類別,抽樣率,最小Cpk,規格\n蝕刻站_01,蝕刻,25,1.8,內部規格\n黃光站_02,黃光,５０％,1.2,外部規格\n"


class TestReadChinese(unittest.TestCase):
    def write(self, text, encoding, name="中文檔名.csv"):
        d = tempfile.mkdtemp()
        path = os.path.join(d, name)
        with open(path, "w", encoding=encoding, newline="") as f:
            f.write(text)
        return path

    def check(self, df):
        self.assertEqual(list(df.columns), ["站點名稱", "站點類別", "抽樣率", "最小Cpk", "規格"])
        self.assertEqual(df.loc[0, "站點名稱"], "蝕刻站_01")
        self.assertEqual(df.loc[1, "規格"], "外部規格")
        self.assertEqual(df.loc[1, "抽樣率"], "50%")  # 全形 ５０％ 轉成半形

    def test_utf8_bom(self):
        df, enc = read_csv(self.write(CHINESE_CSV, "utf-8-sig"), ENCODINGS)
        self.check(df)

    def test_utf8_no_bom(self):
        df, enc = read_csv(self.write(CHINESE_CSV, "utf-8"), ENCODINGS)
        self.check(df)
        self.assertEqual(enc, "utf-8-sig")

    def test_big5(self):
        df, enc = read_csv(self.write(CHINESE_CSV, "cp950"), ENCODINGS)
        self.check(df)
        self.assertEqual(enc, "cp950")

    def test_utf16_tab(self):
        df, enc = read_csv(self.write(CHINESE_CSV.replace(",", "\t"), "utf-16"), ENCODINGS)
        self.check(df)
        self.assertEqual(enc, "utf-16")

    def test_forced_encoding(self):
        df, enc = read_csv(self.write(CHINESE_CSV, "gb18030"), ["gb18030"])
        self.check(df)

    def test_classify_with_chinese_columns(self):
        df, _ = read_csv(self.write(CHINESE_CSV, "cp950"), ENCODINGS)
        cfg = Settings(
            columns={"抽樣率": "抽樣率", "min_cpk": "最小Cpk", "spec": "規格", "站點類別": "站點類別"},
            categories=[Category("蝕刻", lambda s: s["站點類別"] == "蝕刻", standard_rate=25),
                        Category("黃光", lambda s: s["站點類別"] == "黃光", standard_rate=25)],
            special_rules=[SpecialRule("外部規格類", lambda s: s["spec"] == "外部規格" and s["初步分類"] == "過高")],
            required_fields=["抽樣率", "min_cpk", "spec", "站點類別"],
            normal_label="正常", high_label="過高", low_label="過低",
        )
        out = classify(df, "站點名稱", cfg).set_index("站點名稱")
        self.assertEqual(out.loc["蝕刻站_01", "分類"], "正常")
        self.assertEqual(out.loc["黃光站_02", "分類"], "外部規格類")
        self.assertEqual(out.loc["黃光站_02", "抽樣率"], 50.0)

    def test_output_readable_in_excel(self):
        df = pd.DataFrame({"分類": ["過高"]})
        d = tempfile.mkdtemp()
        path = os.path.join(d, "結果.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        with open(path, "rb") as f:
            self.assertTrue(f.read().startswith(b"\xef\xbb\xbf"))  # 有 BOM，Excel 才認得 UTF-8


class TestSpecialRuleBeforeError(unittest.TestCase):
    """特殊規則優先：符合時不判成「無法判斷」或「未分類」"""

    def cfg(self):
        return make_cfg(special=[
            SpecialRule("無規格類", lambda s: s["spec"] == "NO_SPEC", "spec={spec}"),
            SpecialRule("低Cpk類", lambda s: s["min_cpk"] < 1.0, "cpk={min_cpk}"),
        ])

    def test_missing_value_but_special_matches(self):
        out = run(df_of(("A", "ECD", None, None, "NO_SPEC")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "無規格類")
        self.assertEqual(out.loc["A", "初步分類"], ERROR_LABEL)
        self.assertIn("Missing value: Sampling Rate", out.loc["A", "資料問題"])
        self.assertIn("Missing value: Min Cpk", out.loc["A", "資料問題"])

    def test_later_rule_matches_when_earlier_errors_on_none(self):
        # 第一條比較 spec（None == "NO_SPEC" → False），第二條 cpk 0.8 → 符合
        out = run(df_of(("A", "ECD", 25, 0.8, None)), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "低Cpk類")

    def test_none_comparison_does_not_crash(self):
        # cpk 是空值：None < 1.0 會出錯，但只視為不符合；最後因資料缺漏判為無法判斷
        out = run(df_of(("A", "ECD", 25, None, "S")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)
        self.assertIn("Missing value: Min Cpk", out.loc["A", "原因"])

    def test_conflicting_values_but_special_matches(self):
        out = run(df_of(("A", "ECD", 25, 0.8, "S"), ("A", "ECD", 50, 0.8, "S")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "低Cpk類")
        self.assertIn("多個不同值", out.loc["A", "資料問題"])

    def test_missing_column_but_special_matches(self):
        df = pd.DataFrame({"OPER_NAME": ["A"], "TYPE": ["ECD"], "RATE": [25], "CPK": [0.5]})  # 沒有 SPEC 欄
        out = run(df, self.cfg())
        self.assertEqual(out.loc["A", "分類"], "低Cpk類")

    def test_unmatched_category_but_special_matches(self):
        out = run(df_of(("A", "THK", 25, 1.8, "NO_SPEC")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "無規格類")
        self.assertEqual(out.loc["A", "初步分類"], UNMATCHED_LABEL)

    def test_rule_typo_is_reported(self):
        cfg = make_cfg(special=[SpecialRule("打錯字", lambda s: s["mincpk"] < 1.0)])
        out = run(df_of(("A", "ECD", 25, 1.8, "S")), cfg)
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)
        self.assertIn("不存在的指標", out.loc["A", "原因"])


class TestIsMissingInRules(unittest.TestCase):
    def cfg(self):
        return make_cfg(special=[
            SpecialRule("Cpk空值或過低",
                        lambda s: is_missing(s["min_cpk"]) or s["min_cpk"] < 1.0,
                        "Min Cpk = {min_cpk}"),
        ])

    def test_blank_cell(self):
        out = run(df_of(("A", "ECD", 25, None, "S")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "Cpk空值或過低")
        self.assertEqual(out.loc["A", "原因"], "Min Cpk = 空值")

    def test_na_text_from_csv(self):
        path = os.path.join(tempfile.mkdtemp(), "a.csv")
        with open(path, "w", encoding="utf-8") as f:
            f.write("OPER_NAME,TYPE,RATE,CPK,SPEC\nA,ECD,25,N/A,S\nB,ECD,25, ,S\nC,ECD,25,1.8,S\n")
        df, _ = read_csv(path, ["utf-8-sig"])
        out = run(df, self.cfg())
        self.assertEqual(out.loc["A", "分類"], "Cpk空值或過低")   # N/A
        self.assertEqual(out.loc["B", "分類"], "Cpk空值或過低")   # 只有空白
        self.assertEqual(out.loc["C", "分類"], "正常")

    def test_low_value(self):
        out = run(df_of(("A", "ECD", 25, 0.5, "S")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "Cpk空值或過低")

    def test_conflicting_values_count_as_missing(self):
        out = run(df_of(("A", "ECD", 25, 1.8, "S"), ("A", "ECD", 25, 2.0, "S")), self.cfg())
        self.assertEqual(out.loc["A", "分類"], "Cpk空值或過低")
        self.assertIn("多個不同值", out.loc["A", "資料問題"])


class TestRuleFormatCheck(unittest.TestCase):
    def test_string_in_special_rules(self):
        with self.assertRaises(RuleFormatError) as cm:
            make_cfg(special=[SpecialRule("A", lambda s: True), "SPEC = {spec}"])
        self.assertIn("第 2 個", str(cm.exception))

    def test_when_not_callable(self):
        with self.assertRaises(RuleFormatError):
            make_cfg(special=[SpecialRule("A", "s['spec'] == 'X'")])

    def test_bad_category(self):
        with self.assertRaises(RuleFormatError):
            make_cfg(cats=[("ECD", 25)])

    def test_real_rules_file_is_valid(self):
        import main
        main.build_settings()  # rules.py 格式正確時不會出錯


class TestGroupByKey(unittest.TestCase):
    """同一站點、不同 key → 各自判斷"""

    def df(self):
        return pd.DataFrame({
            "OPER_NAME": ["A", "A", "A", "A", "B", None],
            "KEY":       ["K1", "K1", "K2", None, "K1", "K1"],
            "TYPE":      ["ECD"] * 6,
            "RATE":      [25, 25, 50, 10, 25, 25],
            "CPK":       [1.8] * 6,
            "SPEC":      ["S"] * 6,
        })

    def test_each_key_separately(self):
        out = classify(self.df(), ["OPER_NAME", "KEY"], make_cfg())
        get = lambda o, k: out[(out.OPER_NAME == o) & ((out.KEY == k) if k else out.KEY.isna())].iloc[0]
        self.assertEqual(get("A", "K1")["分類"], "正常")    # 25 vs 25
        self.assertEqual(get("A", "K2")["分類"], "過高")    # 50 vs 25
        self.assertEqual(get("A", None)["分類"], "過低")    # key 空白 → 自成一組
        self.assertEqual(get("B", "K1")["分類"], "正常")
        self.assertEqual(out[out.OPER_NAME.isna()].iloc[0]["分類"], ERROR_LABEL)  # 站點空白

    def test_only_oper_name_conflicts(self):
        out = classify(self.df(), "OPER_NAME", make_cfg()).set_index("OPER_NAME")
        self.assertEqual(out.loc["A", "分類"], ERROR_LABEL)
        self.assertIn("GROUP_COLUMNS", out.loc["A", "原因"])   # 提示把 key 加進分組

    def test_missing_key_column(self):
        with self.assertRaises(KeyError):
            classify(self.df(), ["OPER_NAME", "NOT_EXIST"], make_cfg())


if __name__ == "__main__":
    unittest.main()
