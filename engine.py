# -*- coding: utf-8 -*-
"""
engine.py — 分類引擎（一般情況不需要修改）

📌 抽樣率與門檻一律是百分比數字：100 = 100%

每個 OPER_NAME 的處理流程：
  1. 從 CSV 取出 COLUMNS 指定的欄位
  2. 比對 CATEGORIES        → 製程類別 + 標準抽樣率
  3. 目前抽樣率 vs 標準      → 正常 / 過高 / 過低（初步分類）
  4. 比對 SPECIAL_RULES     → 符合時覆蓋初步分類
任何一組出錯都不會讓程式停掉，而是標記為「無法判斷」並寫出原因。
"""

import numbers
import unicodedata
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import numpy as np
import pandas as pd

UNMATCHED_LABEL = "未分類"   # 不屬於任何製程類別
ERROR_LABEL = "無法判斷"     # 計算出錯、空值、同站點數值不一致

RATE_KEY = "抽樣率"          # COLUMNS 裡一定要有這個 key


@dataclass
class Category:
    name: str
    when: Callable[[Dict[str, Any]], bool]
    standard_rate: float                    # 百分比數字，25 = 25%
    high_threshold: Optional[float] = None  # None = 使用共用門檻
    low_threshold: Optional[float] = None


@dataclass
class SpecialRule:
    label: str
    when: Callable[[Dict[str, Any]], bool]
    reason: str = ""


@dataclass
class Settings:
    columns: Dict[str, str]
    categories: List[Category]
    special_rules: List[SpecialRule]
    required_fields: List[str]
    mode: str = "relative"
    high_th: float = 20
    low_th: float = 20
    normal_label: str = "正常"
    high_label: str = "Sampling rate 過高"
    low_label: str = "Sampling rate 過低"


def read_csv(path, encodings):
    """讀 CSV，回傳 (DataFrame, 實際使用的編碼)。

    中文 CSV 常見的編碼：
      utf-8-sig : Excel「CSV UTF-8」、多數新系統
      cp950/big5: 繁體中文 Windows、舊系統
      gb18030   : 簡體中文
      utf-16    : Excel「Unicode 文字」（自動偵測）
    """
    # Excel「Unicode 文字」匯出的是 UTF-16（開頭有 BOM），而且通常用 Tab 分隔
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        df = pd.read_csv(path, encoding="utf-16", sep=None, engine="python", dtype=str)
        return _clean(df), "utf-16"

    errors = []
    for enc in encodings:
        try:
            # dtype=str：全部先當文字讀，避免站點代碼的開頭 0 被吃掉；數字稍後再轉
            df = pd.read_csv(path, encoding=enc, dtype=str)
            return _clean(df), enc
        except (UnicodeDecodeError, UnicodeError) as e:
            errors.append(f"{enc}: {e}")
    raise ValueError(
        f"無法讀取 {path}，試過的編碼都失敗：\n  " + "\n  ".join(errors) +
        "\n請用 --encoding 指定正確的編碼，或在 Excel 另存為「CSV UTF-8」。"
    )


def _normalize_text(v):
    """統一文字：全形轉半形（ＥＣＤ→ECD、２５％→25%）、去掉前後空白（含全形空白）"""
    return unicodedata.normalize("NFKC", v).strip()


def _clean(df):
    """整理讀進來的表格：欄位名稱與文字內容都做統一處理。"""
    df.columns = [_normalize_text(str(c)).lstrip("﻿") for c in df.columns]
    for col in df.columns:
        df[col] = df[col].map(lambda v: _normalize_text(v) if isinstance(v, str) else v)
        df[col] = df[col].replace("", np.nan)
    return df


def _is_missing(v):
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def _to_number(v):
    """把 '25%'、' 25 '、'25' 都轉成 25.0；轉不了就原樣回傳（例如文字類別）。"""
    if isinstance(v, str):
        text = v.strip().rstrip("%").strip()
        try:
            return float(text)
        except ValueError:
            return v.strip()
    if isinstance(v, numbers.Real) and not isinstance(v, (bool, np.bool_)):
        return float(v)  # 包含 numpy 的整數 / 小數型別
    return v


def _fmt(v):
    """數字顯示成乾淨的樣子：25.0 → 25，12.345 → 12.35"""
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def extract(group, columns):
    """從同一個 OPER_NAME 的資料取出指標。同站點若有多個不同值，視為資料有問題。"""
    columns = {k: _normalize_text(c) for k, c in columns.items()}
    missing_cols = [c for c in columns.values() if c not in group.columns]
    if missing_cols:
        raise KeyError(f"CSV 裡找不到欄位：{missing_cols}")

    s = {}
    for key, col in columns.items():
        # 先轉成數字再比較，"25" 和 "25.0" 視為同一個值
        values = pd.unique(group[col].dropna().map(_to_number))
        if len(values) > 1:
            raise ValueError(f"同一站點的 {col} 有多個不同值：{list(values)[:5]}")
        s[key] = _to_number(values[0]) if len(values) == 1 else None
    return s


def compare(current, standard, mode, high_th, low_th):
    """回傳 ('high' / 'low' / 'normal', 差距)。差距的單位與門檻相同。"""
    if mode == "relative":
        if standard == 0:
            raise ValueError("標準抽樣率為 0，無法用 relative 模式計算")
        gap = (current - standard) / standard * 100
    elif mode == "absolute":
        gap = current - standard
    else:
        raise ValueError(f"COMPARE_MODE 必須是 'relative' 或 'absolute'，目前是 {mode!r}")

    # 小數有極微小誤差，先四捨五入，避免剛好等於門檻時被誤判
    gap = round(gap, 6)
    if gap > high_th:
        return "high", gap
    if gap < -low_th:
        return "low", gap
    return "normal", gap


def classify_one(s, cfg: Settings):
    """對一個站點的指標做分類，回傳要寫進結果的欄位。"""
    missing = [k for k in cfg.required_fields if _is_missing(s.get(k))]
    if missing:
        return {"分類": ERROR_LABEL, "原因": f"指標有空值：{missing}"}
    if not isinstance(s.get(RATE_KEY), float):
        return {"分類": ERROR_LABEL, "原因": f"抽樣率不是數字：{s.get(RATE_KEY)!r}"}

    # 步驟 2：製程類別
    cat = next((c for c in cfg.categories if c.when(s)), None)
    if cat is None:
        return {"分類": UNMATCHED_LABEL, "原因": "不屬於任何製程類別"}

    # 步驟 3：門檻比較
    h = cat.high_threshold if cat.high_threshold is not None else cfg.high_th
    l = cat.low_threshold if cat.low_threshold is not None else cfg.low_th
    result, gap = compare(s[RATE_KEY], cat.standard_rate, cfg.mode, h, l)
    first_label = {"high": cfg.high_label, "low": cfg.low_label, "normal": cfg.normal_label}[result]

    unit = "%" if cfg.mode == "relative" else " 個百分點"
    compare_reason = (f"目前 {_fmt(s[RATE_KEY])}% vs 標準 {_fmt(cat.standard_rate)}%，"
                      f"差距 {gap:+g}{unit}（門檻 +{_fmt(h)} / -{_fmt(l)}）")

    out = {
        "製程類別": cat.name,
        "標準抽樣率": cat.standard_rate,
        "差距": gap,
        "初步分類": first_label,
        "分類": first_label,
        "原因": compare_reason,
    }

    # 步驟 4：特殊規則（可看到步驟 3 的結果）
    s2 = dict(s, 標準抽樣率=cat.standard_rate, 差距=gap, 初步分類=first_label)
    for rule in cfg.special_rules:
        if rule.when(s2):
            try:
                reason = rule.reason.format(**{k: _fmt(v) for k, v in s2.items()})
            except (KeyError, ValueError, IndexError):
                reason = rule.reason
            out["分類"] = rule.label
            out["原因"] = f"{reason}（比較結果：{compare_reason}）"
            break
    return out


def classify(df, group_column, cfg: Settings):
    """對每個 group_column 的值做分類，回傳結果 DataFrame。"""
    group_column = _normalize_text(group_column)
    if group_column not in df.columns:
        raise KeyError(f"CSV 裡找不到欄位 '{group_column}'。實際欄位有：{list(df.columns)}")
    if RATE_KEY not in cfg.columns:
        raise KeyError(f"COLUMNS 裡一定要有 '{RATE_KEY}'")

    results = []
    for name, group in df.groupby(group_column, sort=True):
        row = {group_column: name}
        try:
            s = extract(group, cfg.columns)
            row.update(s)
            row.update(classify_one(s, cfg))
        except Exception as e:  # 一組出錯不影響其他組
            row.update({"分類": ERROR_LABEL, "原因": f"{type(e).__name__}: {e}"})
        results.append(row)

    front = [group_column, "分類", "初步分類", "製程類別", RATE_KEY, "標準抽樣率", "差距", "原因"]
    out = pd.DataFrame(results)
    cols = [c for c in front if c in out.columns] + [c for c in out.columns if c not in front]
    return out[cols]
