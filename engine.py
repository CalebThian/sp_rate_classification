# -*- coding: utf-8 -*-
"""
engine.py — 分類引擎（一般情況不需要修改）

每個 OPER_NAME 的處理流程：
  1. summarize(group)      → 指標
  2. 比對 CATEGORIES       → 製程類別 + 標準抽樣率
  3. 目前抽樣率 vs 標準     → 過高 / 過低 / 正常
任何一組出錯都不會讓程式停掉，而是標記為「無法判斷」並寫出原因。
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

import pandas as pd

HIGH_LABEL = "過高"
LOW_LABEL = "過低"
NORMAL_LABEL = "正常"
UNMATCHED_LABEL = "未分類"   # 不屬於任何製程類別
ERROR_LABEL = "無法判斷"     # 計算出錯或指標有空值

CURRENT_RATE_KEY = "目前抽樣率"  # summarize() 必須回傳這個 key


@dataclass
class Category:
    name: str
    when: Callable[[Dict[str, Any]], bool]
    standard_rate: float
    high_threshold: Optional[float] = None  # None = 使用共用門檻
    low_threshold: Optional[float] = None


def read_csv(path, encodings):
    """依序嘗試不同編碼讀檔，回傳 (DataFrame, 實際使用的編碼)。"""
    last_error = None
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc), enc
        except UnicodeDecodeError as e:
            last_error = e
    raise ValueError(f"無法用這些編碼讀取 {path}：{encodings}。最後的錯誤：{last_error}")


def _is_missing(v):
    return v is None or (isinstance(v, float) and pd.isna(v))


def compare(current, standard, mode, high_th, low_th):
    """比較目前與標準抽樣率，回傳 (分類, 差距)。"""
    if mode == "relative":
        if standard == 0:
            raise ValueError("標準抽樣率為 0，無法用 relative 模式計算")
        gap = (current - standard) / standard
    elif mode == "absolute":
        gap = current - standard
    else:
        raise ValueError(f"COMPARE_MODE 必須是 'relative' 或 'absolute'，目前是 {mode!r}")

    # 電腦的小數有極微小誤差（例如 0.2 可能算成 0.20000000001），
    # 先四捨五入，避免剛好等於門檻時被誤判
    gap = round(gap, 9)
    if gap > high_th:
        return HIGH_LABEL, gap
    if gap < -low_th:
        return LOW_LABEL, gap
    return NORMAL_LABEL, gap


def classify_one(summary, categories, mode, high_th, low_th):
    """回傳一個 dict：製程類別、標準抽樣率、差距、分類、原因。"""
    missing = [k for k, v in summary.items() if _is_missing(v)]
    if missing:
        return {"分類": ERROR_LABEL, "原因": f"指標有空值：{missing}"}
    if CURRENT_RATE_KEY not in summary:
        return {"分類": ERROR_LABEL, "原因": f"summarize() 沒有回傳 '{CURRENT_RATE_KEY}'"}

    category = next((c for c in categories if c.when(summary)), None)
    if category is None:
        return {"分類": UNMATCHED_LABEL, "原因": "不屬於任何製程類別"}

    h = category.high_threshold if category.high_threshold is not None else high_th
    l = category.low_threshold if category.low_threshold is not None else low_th
    current = summary[CURRENT_RATE_KEY]
    label, gap = compare(current, category.standard_rate, mode, h, l)

    unit = "%" if mode == "relative" else " 個百分點"
    gap_text = f"{gap * 100:+.1f}{unit}"
    th_text = f"門檻 +{h * 100:g}{unit} / -{l * 100:g}{unit}"
    return {
        "製程類別": category.name,
        "標準抽樣率": category.standard_rate,
        "差距": round(gap, 4),
        "分類": label,
        "原因": f"目前 {current:.1%} vs 標準 {category.standard_rate:.1%}，差距 {gap_text}（{th_text}）",
    }


def classify(df, group_column, summarize, categories: List[Category],
             mode="relative", high_th=0.2, low_th=0.2):
    """對每個 group_column 的值做分類，回傳結果 DataFrame。"""
    if group_column not in df.columns:
        raise KeyError(f"CSV 裡找不到欄位 '{group_column}'。實際欄位有：{list(df.columns)}")

    results = []
    for name, group in df.groupby(group_column, sort=True):
        row = {group_column: name}
        try:
            summary = summarize(group)
            row.update(classify_one(summary, categories, mode, high_th, low_th))
            row.update(summary)
        except Exception as e:  # 一組出錯不影響其他組
            row.update({"分類": ERROR_LABEL, "原因": f"{type(e).__name__}: {e}"})
        results.append(row)

    # 固定前面幾欄的順序，方便閱讀
    front = [group_column, "分類", "製程類別", CURRENT_RATE_KEY, "標準抽樣率", "差距", "原因"]
    out = pd.DataFrame(results)
    cols = [c for c in front if c in out.columns] + [c for c in out.columns if c not in front]
    return out[cols]
