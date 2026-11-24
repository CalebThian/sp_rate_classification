# -*- coding: utf-8 -*-
"""
rules.py — 你唯一需要修改的檔案

這個檔案分成三部分：
  第 1 部分：門檻數字（把 SOP 上的數字填進來）
  第 2 部分：summarize() — 把同一個 OPER_NAME 的多列 detail 資料，整理成幾個「指標」
  第 3 部分：RULES — 依照 SOP 寫的分類規則，由上往下檢查，第一條符合的就採用

⚠ 目前檔案裡的規則和數字全部是「示範用的假規則」，
  欄位名稱也是配合 examples/fake_detail.csv 編出來的。
  請在公司電腦上依照真正的 SOP 和真正的欄位名稱改寫。
"""

from engine import Rule

# =====================================================================
# 第 1 部分：門檻數字（示範值，請換成 SOP 的數字）
# =====================================================================
MIN_DATA_COUNT = 30      # 資料筆數少於這個數字，視為「資料不足」
CPK_LOW = 1.33           # Cpk 低於這個值，視為不穩定
CPK_HIGH = 1.67          # Cpk 高於這個值，視為很穩定
OVER_OI_TOLERANCE = 0.10 # 實際抽樣率超過 OI 規定 10% 以上，視為多量


# =====================================================================
# 第 2 部分：summarize()
#
# 輸入 group：同一個 OPER_NAME 的所有 detail 列（pandas DataFrame）
# 輸出：一個 dict，key 是指標名稱，value 是數字或文字
#
# 這些指標會：
#   (1) 給下面的規則使用
#   (2) 一起寫進輸出的 CSV，方便工程師核對
# =====================================================================
def summarize(group):
    # 每個 item 先算自己的 Cpk = min(external, internal)
    # REG（overlay）只看 internal
    item_cpk = group[["CPK_EXT", "CPK_INT"]].min(axis=1)
    is_reg = group["MEAS_TYPE"] == "REG"
    item_cpk[is_reg] = group.loc[is_reg, "CPK_INT"]

    # 整個站點取最低的那個 item → min Cpk item
    worst_row = item_cpk.idxmin()

    return {
        "量測類別": group["MEAS_TYPE"].iloc[0],
        "資料筆數": int(group["DATA_COUNT"].min()),
        "min_cpk": round(float(item_cpk.min()), 3),
        "min_cpk_item": group.loc[worst_row, "ITEM_NAME"],
        "OI抽樣率": float(group["OI_SAMPLING_RATE"].iloc[0]),
        "實際抽樣率": float(group["ACTUAL_SAMPLING_RATE"].iloc[0]),
    }


# =====================================================================
# 第 3 部分：RULES
#
# 每條規則有四個部分：
#   name   ：規則名稱（建議寫 SOP 的條號，方便追溯）
#   label  ：符合時給的分類，例如 "過高"、"過低"、"正常"
#   when   ：判斷條件。s 就是上面 summarize() 回傳的 dict
#   reason ：說明文字。{大括號} 裡可以放指標名稱，會自動換成數值
#
# 規則「由上往下」檢查，第一條符合的就採用，後面的不再看。
# 所以越優先、越嚴格的規則要放越上面。
# =====================================================================
RULES = [
    Rule(
        name="示範1：資料不足且抽樣不足",
        label="過低",
        when=lambda s: s["資料筆數"] < MIN_DATA_COUNT
                       and s["實際抽樣率"] < s["OI抽樣率"],
        reason="資料只有 {資料筆數} 筆，實際抽樣率 {實際抽樣率:.0%} 低於 OI {OI抽樣率:.0%}",
    ),
    Rule(
        name="示範2：Cpk 不穩定",
        label="過低",
        when=lambda s: s["min_cpk"] < CPK_LOW,
        reason="min Cpk = {min_cpk}（item：{min_cpk_item}），低於 " + str(CPK_LOW),
    ),
    Rule(
        name="示範3：實際量得比 OI 多",
        label="過高",
        when=lambda s: s["實際抽樣率"] > s["OI抽樣率"] * (1 + OVER_OI_TOLERANCE),
        reason="實際抽樣率 {實際抽樣率:.0%} 高於 OI {OI抽樣率:.0%}",
    ),
    Rule(
        name="示範4：Cpk 很穩定",
        label="過高",
        when=lambda s: s["min_cpk"] >= CPK_HIGH,
        reason="min Cpk = {min_cpk}，已達 " + str(CPK_HIGH) + "，可評估降低抽樣",
    ),
    Rule(
        name="示範5：其他",
        label="正常",
        when=lambda s: True,
        reason="未觸發其他規則",
    ),
]
