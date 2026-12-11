# -*- coding: utf-8 -*-
"""
excel_output.py — 把分類結果寫回「原檔案格式」的 Excel（一般情況不需要修改）

輸出的 Excel：
  工作表 1「分類結果」：原 CSV 的每一列、每一欄都保持原樣，最後新增「分類」「原因」兩欄
                        （同一個 OPER_NAME 的每一列都會填上同樣的分類與原因）
  工作表 2「站點彙總」：每個 OPER_NAME 一列，含製程類別、標準抽樣率、資料問題等，方便核對
"""

import re

import pandas as pd

from engine import ERROR_LABEL, _normalize_text

EXCEL_MAX_ROWS = 1_048_576
_NUMBER = re.compile(r"^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
_LEADING_ZERO = re.compile(r"^[+-]?0\d")


def to_excel_value(v):
    """CSV 的文字 → Excel 儲存格的值。

    - 空白 → 空儲存格
    - 一般數字（25、1.33）→ 數字，Excel 才能排序、計算
    - 開頭是 0 的代碼（007）、超過 15 位數的編號 → 保持文字，避免被 Excel 改掉
    - 其他（25%、中文、代碼）→ 保持原文字
    """
    if not isinstance(v, str):
        return v
    if v == "":
        return None
    text = v.strip()
    if _NUMBER.match(text) and not _LEADING_ZERO.match(text):
        digits = sum(ch.isdigit() for ch in text)
        if digits <= 15:
            number = float(text)
            if number.is_integer() and "." not in text and "e" not in text.lower():
                return int(number)
            return number
    return v


def _unique_name(name, existing):
    """原檔案已經有同名欄位時，自動改名，避免蓋掉原資料。"""
    candidate, i = name, 2
    while candidate in existing:
        candidate = f"{name}_{i}"
        i += 1
    return candidate


def build_output(raw, result, group_column, label_col="分類", reason_col="原因"):
    """原始表格 + 每列對應的分類與原因。"""
    group_column = _normalize_text(group_column)
    raw_cols = {_normalize_text(str(c)).lstrip("﻿"): c for c in raw.columns}
    if group_column not in raw_cols:
        raise KeyError(f"原檔案找不到欄位 '{group_column}'")

    # 用與分類時相同的方式整理站點名稱（全形轉半形、去空白），才對得起來
    keys = raw[raw_cols[group_column]].map(lambda v: _normalize_text(v) if isinstance(v, str) else v)
    label_map = dict(zip(result[group_column].astype(str), result["分類"]))
    reason_map = dict(zip(result[group_column].astype(str), result["原因"]))

    labels, reasons = [], []
    for k in keys:
        if not isinstance(k, str) or k == "":
            labels.append(ERROR_LABEL)
            reasons.append(f"{group_column} 是空白")
        else:
            labels.append(label_map.get(k, ERROR_LABEL))
            reasons.append(reason_map.get(k, "找不到這個站點的分類結果"))

    out = raw.copy()
    for col in out.columns:
        out[col] = out[col].map(to_excel_value)
    label_name = _unique_name(label_col, set(out.columns))
    out[label_name] = labels
    reason_name = _unique_name(reason_col, set(out.columns))
    out[reason_name] = reasons
    return out, [label_name, reason_name]


def _display_width(text):
    """估計欄寬：中文字算 2 格、英數算 1 格。"""
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in str(text))


def write_excel(path, out, new_cols, summary):
    if len(out) + 1 > EXCEL_MAX_ROWS:
        raise ValueError(f"資料有 {len(out)} 列，超過 Excel 上限 {EXCEL_MAX_ROWS - 1} 列，請改用 --output xxx.csv")

    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out.to_excel(writer, sheet_name="分類結果", index=False)
        summary.to_excel(writer, sheet_name="站點彙總", index=False)

        new_fill = PatternFill("solid", fgColor="FFF2CC")  # 新增的兩欄用淡黃色標題
        for name, df in (("分類結果", out), ("站點彙總", summary)):
            ws = writer.sheets[name]
            ws.freeze_panes = "A2"                 # 凍結標題列
            ws.auto_filter.ref = ws.dimensions     # 標題加篩選按鈕
            for i, col in enumerate(df.columns, start=1):
                cell = ws.cell(row=1, column=i)
                cell.font = Font(bold=True)
                if name == "分類結果" and col in new_cols:
                    cell.fill = new_fill
                sample = [col] + df[col].head(200).tolist()
                width = max(_display_width(v) for v in sample if v is not None)
                ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 8), 60)
