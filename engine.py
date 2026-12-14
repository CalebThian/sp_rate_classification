# -*- coding: utf-8 -*-
"""
engine.py — 分類引擎（一般情況不需要修改）

📌 抽樣率與門檻一律是百分比數字：100 = 100%

每個 OPER_NAME 的處理流程：
  1. 從 CSV 取出 COLUMNS 指定的欄位
  2. 比對 CATEGORIES        → 製程類別 + 標準抽樣率
  3. 目前抽樣率 vs 標準      → 正常 / 過高 / 過低（初步分類）
  4. 比對 SPECIAL_RULES     → 符合時覆蓋初步分類
     （特殊規則優先：符合時，即使資料有缺漏也不會被判成「無法判斷」）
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

# 訊息中顯示的指標名稱，例如「Missing value: Sampling Rate」
# 想改顯示文字就改右邊；不在清單裡的指標直接顯示原名稱
FIELD_DISPLAY_NAMES = {
    "抽樣率": "Sampling Rate",
    "min_cpk": "Min Cpk",
    "spec": "SPEC",
    "站點類別": "Oper Type",
}


def display_name(key):
    return FIELD_DISPLAY_NAMES.get(key, key)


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

    def __post_init__(self):
        """一開始就檢查 rules.py 的格式，寫錯時直接指出是哪一條，而不是每個站點都出錯。"""
        _check_list("CATEGORIES", self.categories, Category,
                    'Category("名稱", lambda s: 條件, standard_rate=25)')
        _check_list("SPECIAL_RULES", self.special_rules, SpecialRule,
                    'SpecialRule(label="類別", when=lambda s: 條件, reason="說明")')


class RuleFormatError(ValueError):
    pass


def _check_list(list_name, items, cls, example):
    if not isinstance(items, (list, tuple)):
        raise RuleFormatError(f"rules.py 的 {list_name} 必須是清單 [ ... ]，目前是 {type(items).__name__}")
    for i, item in enumerate(items, start=1):
        if not isinstance(item, cls):
            raise RuleFormatError(
                f"rules.py 的 {list_name} 第 {i} 個項目格式錯誤：\n"
                f"  目前是 {type(item).__name__}：{item!r}\n"
                f"  應該是 {example}\n"
                f"  常見原因：括號 ) 提早關閉、少寫 label= / when= / reason=、或多了一段文字。"
            )
        if not callable(item.when):
            raise RuleFormatError(
                f"rules.py 的 {list_name} 第 {i} 個項目的 when 不是條件：{item.when!r}\n"
                f"  應該寫成 when=lambda s: 條件"
            )


def read_csv(path, encodings):
    """讀 CSV，回傳 (DataFrame, 實際使用的編碼)。

    中文 CSV 常見的編碼：
      utf-8-sig : Excel「CSV UTF-8」、多數新系統
      cp950/big5: 繁體中文 Windows、舊系統
      gb18030   : 簡體中文
      utf-16    : Excel「Unicode 文字」（自動偵測）
    """
    raw, enc = read_csv_raw(path, encodings)
    return clean_raw(raw), enc


NA_TEXTS = ("NA", "N/A", "NULL", "nan", "NaN", "#N/A")


def clean_raw(raw):
    """把原始文字表格整理成分類用的表格：空白與 NA 類文字 → 空值，全形 → 半形。"""
    df = raw.replace("", np.nan)
    for na in NA_TEXTS:
        df = df.replace(na, np.nan)
    return _clean(df)


def read_csv_raw(path, encodings):
    """原封不動讀 CSV（全部當文字、空白保持空白），用來輸出「原檔案格式」的 Excel。"""
    # Excel「Unicode 文字」匯出的是 UTF-16（開頭有 BOM），而且通常用 Tab 分隔
    with open(path, "rb") as f:
        head = f.read(4)
    if head.startswith((b"\xff\xfe", b"\xfe\xff")):
        df = pd.read_csv(path, encoding="utf-16", sep=None, engine="python",
                         dtype=str, keep_default_na=False)
        return df, "utf-16"

    errors = []
    for enc in encodings:
        try:
            # dtype=str：全部先當文字讀，避免站點代碼的開頭 0 被吃掉；數字稍後再轉
            df = pd.read_csv(path, encoding=enc, dtype=str, keep_default_na=False)
            return df, enc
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


def is_missing(v):
    """是否為空值。可以在 rules.py 的規則裡使用，例如 is_missing(s["min_cpk"])。

    以下都算空值：CSV 儲存格空白、只有空白字元、NA、N/A、NULL、nan，
    以及資料有問題（同站點數值不一致、缺欄位）而被設成 None 的指標。
    """
    if v is None:
        return True
    try:
        return bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


_is_missing = is_missing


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
    """數字顯示成乾淨的樣子：25.0 → 25，12.345 → 12.35；空值顯示「空值」"""
    if is_missing(v):
        return "空值"
    if isinstance(v, float):
        return f"{v:.2f}".rstrip("0").rstrip(".")
    return str(v)


def extract(group, columns):
    """從同一組（OPER_NAME，或 OPER_NAME + key）的資料取出指標，回傳 (指標, 資料問題清單)。

    有問題的欄位（CSV 沒有這欄、同站點出現多個不同值）會設成 None 並記錄問題，
    但不會馬上判為「無法判斷」，因為特殊規則可能仍然判斷得出來。
    """
    columns = {k: _normalize_text(c) for k, c in columns.items()}
    s, problems = {}, []
    for key, col in columns.items():
        if col not in group.columns:
            s[key] = None
            problems.append(f"CSV 裡找不到欄位 {col}")
            continue
        # 先轉成數字再比較，"25" 和 "25.0" 視為同一個值
        values = pd.unique(group[col].dropna().map(_to_number))
        if len(values) > 1:
            s[key] = None
            problems.append(f"同一組的 {col} 有多個不同值：{list(values)[:5]}")
        else:
            s[key] = _to_number(values[0]) if len(values) == 1 else None
    return s, problems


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


def _standard_compare(s, cfg: Settings):
    """步驟 2 + 3：製程類別與門檻比較。

    回傳 (初步分類, 結果欄位, 比較說明, 資料問題清單)。
    資料有問題時初步分類是「無法判斷」；沒有對應類別時是「未分類」。
    """
    problems = [f"Missing value: {display_name(k)}" for k in cfg.required_fields if _is_missing(s.get(k))]
    rate = s.get(RATE_KEY)
    if not _is_missing(rate) and not isinstance(rate, float):
        problems.append(f"抽樣率不是數字：{rate!r}")
    if problems:
        return ERROR_LABEL, {}, "", problems

    try:
        cat = next((c for c in cfg.categories if c.when(s)), None)
    except Exception as e:
        empty = [k for k, v in s.items() if is_missing(v)]
        if empty and isinstance(e, TypeError):
            # 最常見的情況：CATEGORIES 拿空值去比大小，例如 None < 1.5
            return ERROR_LABEL, {}, "", [
                f"無法判斷製程類別，因為 {empty} 是空值"
                f"（CATEGORIES 的條件需要用到它；若空值要歸到某一類，請在條件裡加上 is_missing）"
            ]
        return ERROR_LABEL, {}, "", [f"製程類別判斷出錯：{type(e).__name__}: {e}"]
    if cat is None:
        return UNMATCHED_LABEL, {}, "不屬於任何製程類別", []

    h = cat.high_threshold if cat.high_threshold is not None else cfg.high_th
    l = cat.low_threshold if cat.low_threshold is not None else cfg.low_th
    try:
        result, gap = compare(rate, cat.standard_rate, cfg.mode, h, l)
    except ValueError as e:
        return ERROR_LABEL, {"製程類別": cat.name, "標準抽樣率": cat.standard_rate}, "", [str(e)]

    label = {"high": cfg.high_label, "low": cfg.low_label, "normal": cfg.normal_label}[result]
    unit = "%" if cfg.mode == "relative" else " 個百分點"
    reason = (f"目前 {_fmt(rate)}% vs 標準 {_fmt(cat.standard_rate)}%，"
              f"差距 {gap:+g}{unit}（門檻 +{_fmt(h)} / -{_fmt(l)}）")
    fields = {"製程類別": cat.name, "標準抽樣率": cat.standard_rate, "差距": gap}
    return label, fields, reason, []


def classify_one(s, cfg: Settings, problems=()):
    """對一個站點做分類，回傳要寫進結果的欄位。

    順序：
      1. 先做標準比較，得到「初步分類」（可能是 正常/過高/過低/未分類/無法判斷）
      2. 檢查特殊規則：只要有一條符合，就採用它 ——
         即使資料有缺漏、或不屬於任何製程類別，也不會被判成「無法判斷」/「未分類」
      3. 都不符合：資料有問題 → 無法判斷；否則維持初步分類
    """
    problems = list(problems)
    first_label, fields, compare_reason, more = _standard_compare(s, cfg)
    problems += more
    if problems:
        first_label = ERROR_LABEL

    # 特殊規則看得到 4 個欄位 + 比較結果（算不出來的值是 None）
    s2 = dict(s, 標準抽樣率=fields.get("標準抽樣率"), 差距=fields.get("差距"), 初步分類=first_label)
    complete = first_label not in (ERROR_LABEL, UNMATCHED_LABEL)
    rule_errors = []
    for rule in cfg.special_rules:
        try:
            matched = rule.when(s2)
        except KeyError as e:
            # 用了不存在的指標名稱 → 規則本身寫錯，一定要讓人看到
            rule_errors.append(f"特殊規則「{rule.label}」用了不存在的指標 {e}")
            continue
        except Exception as e:
            # 資料缺漏時（例如 None < 1.0）出錯是正常的，視為「不符合」
            if complete:
                rule_errors.append(f"特殊規則「{rule.label}」出錯：{type(e).__name__}: {e}")
            continue
        if matched:
            try:
                reason = rule.reason.format(**{k: _fmt(v) for k, v in s2.items()})
            except (KeyError, ValueError, IndexError):
                reason = rule.reason
            if compare_reason:
                reason += f"（比較結果：{compare_reason}）"
            out = dict(fields, 初步分類=first_label, 分類=rule.label, 原因=reason)
            if problems:
                out["資料問題"] = "；".join(problems)
            return out

    if rule_errors:
        problems += rule_errors
    if problems:
        return dict(fields, 初步分類=first_label, 分類=ERROR_LABEL,
                    原因="；".join(problems), 資料問題="；".join(problems))
    return dict(fields, 初步分類=first_label, 分類=first_label, 原因=compare_reason)


def as_column_list(group_columns):
    """'OPER_NAME' 或 ['OPER_NAME', 'KEY'] 都轉成整理過的欄位名稱清單。"""
    if isinstance(group_columns, str):
        group_columns = [group_columns]
    return [_normalize_text(c) for c in group_columns]


def group_key(values):
    """把一組分組欄位的值轉成比對用的 key：空值一律視為 ""。"""
    return tuple("" if is_missing(v) else str(v) for v in values)


def classify(df, group_columns, cfg: Settings):
    """依分組欄位的每一種組合做分類，回傳結果 DataFrame。

    group_columns 可以是一個欄位（'OPER_NAME'），
    也可以是多個欄位（['OPER_NAME', 'KEY']）：同一站點、不同 key 會各自判斷。
    第一個欄位（站點）空白的組合判為「無法判斷」；其他 key 欄位空白視為一個獨立的組合。
    """
    group_columns = as_column_list(group_columns)
    missing_cols = [c for c in group_columns if c not in df.columns]
    if missing_cols:
        raise KeyError(f"CSV 裡找不到分組欄位 {missing_cols}。實際欄位有：{list(df.columns)}")
    if RATE_KEY not in cfg.columns:
        raise KeyError(f"COLUMNS 裡一定要有 '{RATE_KEY}'")

    results = []
    for name, group in df.groupby(group_columns, sort=True, dropna=False):
        if not isinstance(name, tuple):
            name = (name,)
        row = dict(zip(group_columns, name))
        if is_missing(name[0]):
            row.update({"分類": ERROR_LABEL, "原因": f"{group_columns[0]} 是空白"})
            results.append(row)
            continue
        try:
            s, problems = extract(group, cfg.columns)
            if any("多個不同值" in p for p in problems) and len(group_columns) == 1:
                problems.append("若是因為其他欄位（例如 key）不同，請把該欄位加進 config.py 的 GROUP_COLUMNS")
            row.update(s)
            row.update(classify_one(s, cfg, problems))
        except Exception as e:  # 一組出錯不影響其他組
            row.update({"分類": ERROR_LABEL, "原因": f"{type(e).__name__}: {e}"})
        results.append(row)

    front = group_columns + ["分類", "初步分類", "製程類別", RATE_KEY, "標準抽樣率", "差距", "原因", "資料問題"]
    out = pd.DataFrame(results)
    cols = [c for c in front if c in out.columns] + [c for c in out.columns if c not in front]
    return out[cols]
