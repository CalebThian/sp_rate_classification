# -*- coding: utf-8 -*-
"""
engine.py — 分類引擎（一般情況不需要修改）

做的事情：
  1. 讀 CSV（自動嘗試不同編碼）
  2. 依 OPER_NAME 分組
  3. 每組呼叫 rules.summarize() 算出指標
  4. 由上往下套用 rules.RULES，第一條符合的就是分類結果
  5. 某一組出錯時不會讓整個程式停掉，而是標記為「無法判斷」並寫出錯誤原因
"""

from dataclasses import dataclass
from typing import Any, Callable, Dict, List

import pandas as pd

UNMATCHED_LABEL = "未分類"   # 沒有任何規則符合
ERROR_LABEL = "無法判斷"     # 計算過程出錯（例如欄位不存在、資料是空的）


@dataclass
class Rule:
    name: str
    label: str
    when: Callable[[Dict[str, Any]], bool]
    reason: str = ""


def read_csv(path, encodings):
    """依序嘗試不同編碼讀檔，回傳 (DataFrame, 實際使用的編碼)。"""
    last_error = None
    for enc in encodings:
        try:
            return pd.read_csv(path, encoding=enc), enc
        except UnicodeDecodeError as e:
            last_error = e
    raise ValueError(f"無法用這些編碼讀取 {path}：{encodings}。最後的錯誤：{last_error}")


def classify_one(summary, rules):
    """對一個站點的指標套用規則，回傳 (分類, 命中規則, 原因)。"""
    # 有空值時不分類：空值跟任何數字比較都會得到 False，
    # 會悄悄掉到最後的「正常」，造成誤判，所以直接擋下來。
    missing = [k for k, v in summary.items() if v is None or (isinstance(v, float) and pd.isna(v))]
    if missing:
        return ERROR_LABEL, "", f"指標有空值：{missing}"

    for rule in rules:
        if rule.when(summary):
            try:
                reason = rule.reason.format(**summary)
            except (KeyError, ValueError, IndexError):
                reason = rule.reason
            return rule.label, rule.name, reason
    return UNMATCHED_LABEL, "", "沒有任何規則符合"


def classify(df, group_column, summarize, rules: List[Rule]):
    """對每個 group_column 的值做分類，回傳結果 DataFrame。"""
    if group_column not in df.columns:
        raise KeyError(
            f"CSV 裡找不到欄位 '{group_column}'。實際欄位有：{list(df.columns)}"
        )

    results = []
    for name, group in df.groupby(group_column, sort=True):
        row = {group_column: name}
        try:
            summary = summarize(group)
            label, rule_name, reason = classify_one(summary, rules)
            row.update({"分類": label, "命中規則": rule_name, "原因": reason})
            row.update(summary)
        except Exception as e:  # 一組出錯不影響其他組
            row.update({
                "分類": ERROR_LABEL,
                "命中規則": "",
                "原因": f"{type(e).__name__}: {e}",
            })
        results.append(row)

    return pd.DataFrame(results)
