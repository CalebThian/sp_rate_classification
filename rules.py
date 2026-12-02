# -*- coding: utf-8 -*-
"""
rules.py — 你唯一需要修改的檔案

判斷流程（每個 OPER_NAME 都走一次）：
  步驟 1  summarize()  ：從 detail 資料算出指標（量測類別、min Cpk、目前抽樣率……）
  步驟 2  CATEGORIES   ：依指標判斷「製程類別」，例如「ECD 且 Cpk < 1.5」，並查出該類別的標準抽樣率
  步驟 3  門檻比較     ：比較「目前抽樣率」和「標準抽樣率」，判定 過高 / 過低 / 正常

⚠ 目前的欄位名稱、類別、數字全部是示範用的假資料。
  請在公司電腦上依真實欄位與 SOP 修改。
"""

from engine import Category

# =====================================================================
# 步驟 1：summarize()
#
# 輸入 group：同一個 OPER_NAME 的所有 detail 列
# 輸出 dict：一定要有 "目前抽樣率"，其他指標給 CATEGORIES 判斷用
# =====================================================================
def summarize(group):
    # 每個 item 的 Cpk = min(external, internal)；REG 只看 internal
    item_cpk = group[["CPK_EXT", "CPK_INT"]].min(axis=1)
    is_reg = group["MEAS_TYPE"] == "REG"
    item_cpk[is_reg] = group.loc[is_reg, "CPK_INT"]

    return {
        "量測類別": group["MEAS_TYPE"].iloc[0],
        "min_cpk": round(float(item_cpk.min()), 3),
        "min_cpk_item": group.loc[item_cpk.idxmin(), "ITEM_NAME"],
        "目前抽樣率": float(group["ACTUAL_SAMPLING_RATE"].iloc[0]),
    }


# =====================================================================
# 步驟 2：CATEGORIES — 製程類別與標準抽樣率
#
# 每個類別有三個部分：
#   name          ：類別名稱
#   when          ：屬於這個類別的條件（s 是 summarize() 的結果）
#   standard_rate ：這個類別的標準抽樣率（0.5 = 50%）
#
# 由上往下比對，第一個符合的類別就是答案。
# 都不符合的站點會標為「未分類」，提醒你可能漏了某個類別。
# =====================================================================
CATEGORIES = [
    Category("ECD, Cpk<1.5",  lambda s: s["量測類別"] == "ECD" and s["min_cpk"] < 1.5,  standard_rate=0.50),
    Category("ECD, Cpk>=1.5", lambda s: s["量測類別"] == "ECD" and s["min_cpk"] >= 1.5, standard_rate=0.25),
    Category("DCD, Cpk<1.5",  lambda s: s["量測類別"] == "DCD" and s["min_cpk"] < 1.5,  standard_rate=0.50),
    Category("DCD, Cpk>=1.5", lambda s: s["量測類別"] == "DCD" and s["min_cpk"] >= 1.5, standard_rate=0.25),
    Category("THK, Cpk<1.5",  lambda s: s["量測類別"] == "THK" and s["min_cpk"] < 1.5,  standard_rate=0.25),
    Category("THK, Cpk>=1.5", lambda s: s["量測類別"] == "THK" and s["min_cpk"] >= 1.5, standard_rate=0.10),
    # REG 範例：示範某個類別可以有自己的門檻（覆蓋下面的共用門檻）
    Category("REG", lambda s: s["量測類別"] == "REG", standard_rate=0.25,
             high_threshold=0.30, low_threshold=0.05),
]


# =====================================================================
# 步驟 3：門檻
#
# COMPARE_MODE 決定「差距」怎麼算：
#   "relative"（相對）：差距 = (目前 - 標準) / 標準
#                       例：標準 25%、目前 30% → 差距 +20%
#   "absolute"（絕對）：差距 = 目前 - 標準
#                       例：標準 25%、目前 30% → 差距 +5 個百分點
#
# 判定：
#   差距 >  HIGH_THRESHOLD   → 過高
#   差距 < -LOW_THRESHOLD    → 過低
#   其他（含剛好等於門檻）    → 正常
# =====================================================================
COMPARE_MODE = "relative"
HIGH_THRESHOLD = 0.20
LOW_THRESHOLD = 0.20
