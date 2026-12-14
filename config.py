# -*- coding: utf-8 -*-
"""
config.py — 基本設定

這裡只放「跟規則無關」的設定：檔案在哪、哪一欄是站點名稱、結果存到哪。
規則本身請寫在 rules.py。
"""

# 輸入的 detail CSV 路徑（可以在執行時用 --input 覆蓋）
INPUT_CSV = "examples/fake_detail.csv"

# 輸出結果的路徑（可以在執行時用 --output 覆蓋）
# .xlsx：原檔案的所有欄位 + 「分類」「製程類別」「原因」三欄，另有「站點彙總」工作表
# .csv ：只有原檔案的所有欄位 + 「分類」「製程類別」「原因」三欄
OUTPUT_PATH = "output/classification_result.xlsx"

# 用哪些欄位來分組：每一種「組合」會各自得到一個分類結果
#   ["OPER_NAME"]         → 每個站點一個結果
#   ["OPER_NAME", "KEY"]  → 同一站點、不同 KEY 各自判斷
# 第一個欄位要放站點；後面可以放一個或多個 key 欄位（改成真實 CSV 的欄位名稱）
GROUP_COLUMNS = ["OPER_NAME", "KEY"]

# 讀 CSV 時依序嘗試的編碼。
# 公司系統匯出的檔案常見 utf-8（含 BOM）或 Big5 / cp950（繁體中文 Windows）。
# 如果讀出來是亂碼，可以在執行時加上 --encoding 強制指定，例如 --encoding cp950
ENCODINGS_TO_TRY = ["utf-8-sig", "cp950", "big5hkscs", "gb18030"]

# 輸出用 utf-8-sig，Excel 直接打開時中文才不會變亂碼
OUTPUT_ENCODING = "utf-8-sig"
