# -*- coding: utf-8 -*-
"""
rules.py — 你唯一需要修改的檔案

📌 所有抽樣率、門檻一律用「百分比數字」：100 = 100%，25 = 25%，1 = 1%

判斷流程（每個 OPER_NAME 都走一次）：
  步驟 1  COLUMNS        ：從 CSV 取出 4 個欄位（抽樣率、Min Cpk、SPEC、站點類別）
  步驟 2  CATEGORIES     ：判斷製程類別，取得「標準抽樣率」
  步驟 3  門檻比較        ：目前抽樣率 vs 標準 → 正常 / 過高 / 過低（初步分類）
  步驟 4  SPECIAL_RULES  ：另外三種類別的判斷；符合時「覆蓋」初步分類

⚠ 目前的欄位名稱、類別、數字、特殊規則全部是示範用的假內容。
  請在公司電腦上依真實欄位與 SOP 修改。

✏ 欄位名稱、類別名稱都可以直接寫中文，例如 s["站點類別"] == "蝕刻"
  修改後請把這個檔案存成 UTF-8 編碼（VS Code 預設就是）。
"""

from engine import Category, SpecialRule, is_missing

# =====================================================================
# 步驟 1：欄位對照
#   左邊：程式內部使用的名稱（不要改）
#   右邊：真實 CSV 的欄位名稱（改成你的）
# =====================================================================
COLUMNS = {
    "抽樣率": "SAMPLING_RATE",
    "min_cpk": "MIN_CPK",
    "spec": "SPEC",
    "站點類別": "OPER_TYPE",
}

# 這些欄位不能是空值，空值的站點會標為「無法判斷」
# （空值跟數字比較永遠是「否」，若不擋下會被誤判成正常）
# 如果 SOP 允許某欄是空的（例如 SPEC 空白有特殊意義），就把它從清單拿掉
REQUIRED_FIELDS = ["抽樣率", "min_cpk", "spec", "站點類別"]


# =====================================================================
# 步驟 2：製程類別與標準抽樣率
#   s 裡可以用的指標：s["抽樣率"]、s["min_cpk"]、s["spec"]、s["站點類別"]
#   由上往下比對，第一個符合的類別就採用；都不符合 → 「未分類」
# =====================================================================
CATEGORIES = [
    Category("ECD, Cpk<1.5",  lambda s: s["站點類別"] == "ECD" and s["min_cpk"] < 1.5,  standard_rate=50),
    Category("ECD, Cpk>=1.5", lambda s: s["站點類別"] == "ECD" and s["min_cpk"] >= 1.5, standard_rate=25),
    Category("DCD, Cpk<1.5",  lambda s: s["站點類別"] == "DCD" and s["min_cpk"] < 1.5,  standard_rate=50),
    Category("DCD, Cpk>=1.5", lambda s: s["站點類別"] == "DCD" and s["min_cpk"] >= 1.5, standard_rate=25),
    Category("THK, Cpk<1.5",  lambda s: s["站點類別"] == "THK" and s["min_cpk"] < 1.5,  standard_rate=25),
    Category("THK, Cpk>=1.5", lambda s: s["站點類別"] == "THK" and s["min_cpk"] >= 1.5, standard_rate=10),
    # 某個類別可以有自己的門檻，覆蓋下面的共用門檻
    Category("REG", lambda s: s["站點類別"] == "REG", standard_rate=25,
             high_threshold=30, low_threshold=5),
]


# =====================================================================
# 步驟 3：門檻比較
#
# COMPARE_MODE：
#   "relative"（相對）：差距 = (目前 - 標準) / 標準 × 100
#                       例：標準 25、目前 30 → 差距 +20（多了兩成）
#   "absolute"（絕對）：差距 = 目前 - 標準
#                       例：標準 25、目前 30 → 差距 +5（多了 5 個百分點）
#
#   差距 >  HIGH_THRESHOLD → 過高
#   差距 < -LOW_THRESHOLD  → 過低
#   其他（含剛好等於門檻）  → 正常
# =====================================================================
COMPARE_MODE = "relative"
HIGH_THRESHOLD = 20
LOW_THRESHOLD = 20

# 分類名稱（想改顯示文字就改這裡）
NORMAL_LABEL = "正常"
HIGH_LABEL = "Sampling rate 過高"
LOW_LABEL = "Sampling rate 過低"


# =====================================================================
# 步驟 4：另外三種類別（特殊規則）
#
# 在步驟 3 算完「初步分類」之後才檢查，所以 s 裡除了 4 個欄位，還多了：
#   s["標準抽樣率"]、s["差距"]、s["初步分類"]
#
# 由上往下檢查，第一條符合的規則「取代」初步分類；都不符合就維持初步分類。
#
# 特殊規則優先於「無法判斷」和「未分類」：
#   即使某些欄位是空值、同站點數值不一致、或不屬於任何製程類別，
#   只要有一條特殊規則符合，就採用該類別（資料問題會另外寫在「資料問題」欄）。
#   算不出來的值是 None；規則碰到 None 出錯時，視為「不符合」，繼續檢查下一條。
#   此時 s["初步分類"] 會是 "無法判斷" 或 "未分類"。
#
# 檢查空值用 is_missing()：
#   is_missing(s["min_cpk"])                                 → min_cpk 是空值
#   not is_missing(s["min_cpk"])                             → min_cpk 有值
#   is_missing(s["min_cpk"]) and s["spec"] == "NO_SPEC"      → 空值「而且」SPEC 是 NO_SPEC
#   is_missing(s["min_cpk"]) or s["min_cpk"] < 1.0           → 空值「或」小於 1.0
#   not is_missing(s["min_cpk"]) and s["min_cpk"] < 1.0      → 有值「而且」小於 1.0
#   （空值檢查要寫在比大小的「前面」）
# 原因文字裡的 {min_cpk} 遇到空值時會顯示成「空值」。
#
# ⚠ 下面三條是隨便寫的示範，請換成 SOP 的三種類別與條件
# =====================================================================
SPECIAL_RULES = [
    SpecialRule(
        label="示範類別1",
        when=lambda s: is_missing(s["min_cpk"]) or s["min_cpk"] < 1.0,
        reason="Min Cpk = {min_cpk}（空值或 < 1.0）",
    ),
    SpecialRule(
        label="示範類別2",
        when=lambda s: s["spec"] == "NO_SPEC",
        reason="SPEC = {spec}",
    ),
    SpecialRule(
        label="示範類別3",
        when=lambda s: s["抽樣率"] >= 100 and s["min_cpk"] >= 2.0,
        reason="抽樣率 {抽樣率}% 且 Min Cpk {min_cpk} >= 2.0",
    ),
]
