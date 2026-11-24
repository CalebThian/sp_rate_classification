# -*- coding: utf-8 -*-
"""
config.py — 基本設定

這裡只放「跟規則無關」的設定：檔案在哪、哪一欄是站點名稱、結果存到哪。
規則本身請寫在 rules.py。
"""

# 輸入的 detail CSV 路徑（可以在執行時用 --input 覆蓋）
INPUT_CSV = "examples/fake_detail.csv"

# 輸出結果的 CSV 路徑（可以在執行時用 --output 覆蓋）
OUTPUT_CSV = "output/classification_result.csv"

# 用哪一欄來分組：每個不同的值會得到一個分類結果
GROUP_COLUMN = "OPER_NAME"

# 讀 CSV 時依序嘗試的編碼。
# 公司系統匯出的檔案常見 utf-8（含 BOM）或 Big5 / cp950（繁體中文 Windows）。
ENCODINGS_TO_TRY = ["utf-8-sig", "cp950", "big5"]

# 輸出用 utf-8-sig，Excel 直接打開時中文才不會變亂碼
OUTPUT_ENCODING = "utf-8-sig"
