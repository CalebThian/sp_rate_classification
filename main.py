# -*- coding: utf-8 -*-
"""
main.py — 執行入口

用法：
    python main.py                                   # 使用 config.py 裡的路徑
    python main.py --input 你的檔案.csv               # 指定輸入檔
    python main.py --input a.csv --output 結果.csv    # 同時指定輸出檔
"""

import argparse
import os

import config
import rules
from engine import Settings, classify, read_csv


def main():
    parser = argparse.ArgumentParser(description="依 OPER_NAME 分類 sampling rate")
    parser.add_argument("--input", default=config.INPUT_CSV, help="detail CSV 路徑")
    parser.add_argument("--output", default=config.OUTPUT_CSV, help="結果 CSV 路徑")
    args = parser.parse_args()

    df, enc = read_csv(args.input, config.ENCODINGS_TO_TRY)
    print(f"讀取 {args.input}（編碼 {enc}）：{len(df)} 列，{df[config.GROUP_COLUMN].nunique()} 個 {config.GROUP_COLUMN}")

    cfg = Settings(
        columns=rules.COLUMNS,
        categories=rules.CATEGORIES,
        special_rules=rules.SPECIAL_RULES,
        required_fields=rules.REQUIRED_FIELDS,
        mode=rules.COMPARE_MODE,
        high_th=rules.HIGH_THRESHOLD,
        low_th=rules.LOW_THRESHOLD,
        normal_label=rules.NORMAL_LABEL,
        high_label=rules.HIGH_LABEL,
        low_label=rules.LOW_LABEL,
    )
    result = classify(df, config.GROUP_COLUMN, cfg)

    out_dir = os.path.dirname(args.output)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    result.to_csv(args.output, index=False, encoding=config.OUTPUT_ENCODING)

    print("\n分類統計：")
    print(result["分類"].value_counts().to_string())
    print(f"\n結果已存到 {args.output}")


if __name__ == "__main__":
    main()
