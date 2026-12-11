# -*- coding: utf-8 -*-
"""
make_fake_data.py — 產生「假的」detail CSV，用來測試程式

所有站點名稱、欄位、數字都是隨機編出來的，跟任何公司的真實資料無關。
抽樣率用百分比數字（25 = 25%）。
"""

import os
import random

import pandas as pd

random.seed(42)

rows = []
for i in range(1, 31):
    oper_type = random.choice(["ECD", "DCD", "THK", "REG"])
    oper = f"OPER_{i:03d}_{oper_type}"
    # 同一站點有 1~2 個 key，不同 key 的抽樣率、Cpk 可能不同
    for key in random.sample(["KEY_A", "KEY_B", "KEY_C"], random.choice([1, 2])):
        rate = random.choice([5, 10, 20, 25, 30, 40, 50, 60, 100])
        min_cpk = round(random.uniform(0.8, 2.6), 2)
        spec = random.choice(["SPEC_A", "SPEC_A", "SPEC_B", "NO_SPEC"])
        # detail 檔：同一組（站點 + key）有多列（例如不同 item），這 4 個欄位的值相同
        for item in ["ITEM_1", "ITEM_2"]:
            rows.append({
                "OPER_NAME": oper,
                "KEY": key,
                "ITEM_NAME": item,
                "OPER_TYPE": oper_type,
                "SAMPLING_RATE": rate,
                "MIN_CPK": min_cpk,
                "SPEC": spec,
            })

os.makedirs("examples", exist_ok=True)
pd.DataFrame(rows).to_csv("examples/fake_detail.csv", index=False, encoding="utf-8-sig")
print(f"已產生 examples/fake_detail.csv，共 {len(rows)} 列")
