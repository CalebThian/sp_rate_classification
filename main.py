# -*- coding: utf-8 -*-
"""
main.py — 執行入口

用法：
    python main.py                                   # 使用 config.py 裡的路徑
    python main.py --input 你的檔案.csv               # 指定輸入檔（檔名可以有中文）
    python main.py --input a.csv --output 結果.xlsx   # 同時指定輸出檔（.xlsx 或 .csv）
    python main.py --input a.csv --encoding cp950    # 讀出來是亂碼時，強制指定編碼
"""

import argparse
import os
import sys

import config
import rules
from engine import RuleFormatError, Settings, classify, clean_raw, read_csv_raw
from charts import make_html_report, make_png_charts
from excel_output import build_output, write_excel


def has_openpyxl():
    """檢查是否能輸出 Excel。"""
    try:
        import openpyxl  # noqa: F401
        return True
    except ImportError:
        return False


def build_settings():
    """把 rules.py 的內容組成設定；格式寫錯會丟出 RuleFormatError。"""
    return Settings(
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


def main():
    # Windows 命令列有時無法顯示部分字元，遇到時用 ? 代替，避免程式當掉
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")

    parser = argparse.ArgumentParser(description="依 OPER_NAME（+ key）分類 sampling rate")
    parser.add_argument("--input", default=config.INPUT_CSV, help="detail CSV 路徑")
    parser.add_argument("--output", default=config.OUTPUT_PATH,
                        help="結果檔路徑：.xlsx（預設）或 .csv")
    parser.add_argument("--encoding", default=None,
                        help="強制使用的編碼，例如 utf-8-sig、cp950、big5、gb18030（預設自動判斷）")
    parser.add_argument("--no-charts", action="store_true", help="不要產生統計圖表")
    args = parser.parse_args()

    # 先檢查 rules.py 格式，寫錯就直接告訴你是哪一條
    try:
        cfg = build_settings()
    except RuleFormatError as e:
        print(f"[錯誤] rules.py 寫法有誤，請修正後再執行：\n{e}")
        sys.exit(1)

    encodings = [args.encoding] if args.encoding else config.ENCODINGS_TO_TRY
    raw, enc = read_csv_raw(args.input, encodings)   # 原封不動，用來輸出
    df = clean_raw(raw)                               # 整理過，用來分類

    # 印出欄位名稱和第一列，讓你確認中文沒有變成亂碼
    print(f"讀取 {args.input}（編碼 {enc}）：{len(df)} 列")
    print(f"欄位：{list(df.columns)}")
    if len(df):
        print(f"第一列：{df.iloc[0].to_dict()}")
    print("→ 如果上面的中文是亂碼，請加上 --encoding 指定其他編碼再跑一次\n")

    result = classify(df, config.GROUP_COLUMNS, cfg)
    out, new_cols = build_output(raw, result, config.GROUP_COLUMNS)

    output = args.output
    if not output.lower().endswith(".csv") and not has_openpyxl():
        output = os.path.splitext(output)[0] + ".csv"
        print("[提醒] 這台電腦沒有安裝 openpyxl，無法輸出 Excel，改為輸出 CSV。")
        print("       （要輸出 Excel 請執行：pip install openpyxl）\n")

    out_dir = os.path.dirname(output)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    try:
        if output.lower().endswith(".csv"):
            # 主檔：原檔案格式 + 分類、製程類別、原因
            out.to_csv(output, index=False, encoding=config.OUTPUT_ENCODING)
            # 副檔：站點彙總（Excel 版是第二張工作表）
            summary_path = os.path.splitext(output)[0] + "_站點彙總.csv"
            result.to_csv(summary_path, index=False, encoding=config.OUTPUT_ENCODING)
            print(f"站點彙總已存到 {summary_path}")
        else:
            write_excel(output, out, new_cols, result)
    except PermissionError:
        print(f"[錯誤] 無法寫入 {output}：檔案可能正在 Excel 裡開著，請先關閉再執行")
        sys.exit(1)

    print(f"共 {len(result)} 組（{' + '.join(config.GROUP_COLUMNS)}），分類統計：")
    print(result["分類"].value_counts().to_string())
    print(f"\n結果已存到 {output}")

    if not args.no_charts:
        chart_dir = os.path.join(os.path.dirname(output) or ".", "charts")
        print("\n產生統計圖表……")
        pngs = make_png_charts(result, cfg, config.GROUP_COLUMNS, chart_dir)
        if pngs is None:
            print("  [略過] PNG 圖片：沒有安裝 matplotlib（pip install matplotlib）")
        else:
            print(f"  PNG 圖片 {len(pngs)} 張：{chart_dir}")
        html = make_html_report(result, cfg, config.GROUP_COLUMNS, os.path.join(chart_dir, "統計圖表.html"))
        if html is None:
            print("  [略過] 互動式網頁：沒有安裝 plotly（pip install plotly）")
        else:
            print(f"  互動式網頁：{html}（用瀏覽器開啟）")


if __name__ == "__main__":
    main()
