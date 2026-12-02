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
from engine import classify, read_csv


def main():
    parser = argparse.ArgumentParser(description="依 OPER_NAME 分類 sampling rate：過高 / 過低 / 正常")
    parser.add_argument("--input", default=config.INPUT_CSV, help="detail CSV 路徑")
    parser.add_argument("--output", default=config.OUTPUT_CSV, help="結果 CSV 路徑")
    args = parser.parse_args()

    df, enc = read_csv(args.input, config.ENCODINGS_TO_TRY)
    print(f"讀取 {args.input}（編碼 {enc}）：{len(df)} 列，{df[config.GROUP_COLUMN].nunique()} 個 {config.GROUP_COLUMN}")

    result = classify(
        df, config.GROUP_COLUMN, rules.summarize, rules.CATEGORIES,
        mode=rules.COMPARE_MODE,
        high_th=rules.HIGH_THRESHOLD,
        low_th=rules.LOW_THRESHOLD,
    )

    out_dir = os.path.dirname(args.output)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    result.to_csv(args.output, index=False, encoding=config.OUTPUT_ENCODING)

    print("\n分類統計：")
    print(result["分類"].value_counts().to_string())
    print(f"\n結果已存到 {args.output}")


if __name__ == "__main__":
    main()
