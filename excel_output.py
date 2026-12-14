# -*- coding: utf-8 -*-
"""
excel_output.py — 把分類結果寫回「原檔案格式」的 Excel（一般情況不需要修改）

輸出的 Excel：
  工作表 1「分類結果」：原 CSV 的每一列、每一欄都保持原樣，最後新增「分類」「製程類別」「原因」三欄
                        （同一組 OPER_NAME + key 的每一列都會填上同樣的分類與原因）
  工作表 2「站點彙總」：每組 OPER_NAME + key 一列，含製程類別、標準抽樣率、資料問題等，方便核對
"""

import re

import pandas as pd

from engine import ERROR_LABEL, as_column_list, clean_raw, group_key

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


def build_output(raw, result, group_columns, label_col="分類", category_col="製程類別", reason_col="原因"):
    """原始表格 + 每列對應的「分類、製程類別、原因」（依分組欄位的組合對應）。"""
    group_columns = as_column_list(group_columns)

    # 用與分類時完全相同的整理方式（全形轉半形、去空白、NA → 空值），才對得起來
    clean = clean_raw(raw)
    missing_cols = [c for c in group_columns if c not in clean.columns]
    if missing_cols:
        raise KeyError(f"原檔案找不到分組欄位 {missing_cols}")

    result_keys = [group_key(v) for v in result[group_columns].itertuples(index=False)]
    label_map = dict(zip(result_keys, result["分類"]))
    reason_map = dict(zip(result_keys, result["原因"]))
    # 未分類 / 無法判斷 的組合沒有製程類別，留空白
    categories = result["製程類別"] if "製程類別" in result.columns else pd.Series([None] * len(result))
    category_map = {k: (None if pd.isna(c) else c) for k, c in zip(result_keys, categories)}

    labels, cats, reasons = [], [], []
    for values in clean[group_columns].itertuples(index=False):
        k = group_key(values)
        labels.append(label_map.get(k, ERROR_LABEL))
        cats.append(category_map.get(k))
        reasons.append(reason_map.get(k, "找不到這一組的分類結果"))

    out = raw.copy()
    for col in out.columns:
        out[col] = out[col].map(to_excel_value)
    new_cols = []
    for name, values in ((label_col, labels), (category_col, cats), (reason_col, reasons)):
        unique = _unique_name(name, set(out.columns))
        out[unique] = values
        new_cols.append(unique)
    return out, new_cols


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

        new_fill = PatternFill("solid", fgColor="FFF2CC")  # 新增的欄位用淡黃色標題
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
