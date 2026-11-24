# -*- coding: utf-8 -*-
"""
make_fake_data.py — 產生「假的」detail CSV，用來測試程式

所有站點名稱、欄位、數字都是隨機編出來的，跟任何公司的真實資料無關。
"""

import os
import random

import pandas as pd

random.seed(42)

MEAS_TYPES = ["CD", "THK", "REG"]
ITEMS = {
    "CD": ["DENSE_LINE", "ISO_LINE", "HOLE"],
    "THK": ["THICKNESS", "UNIFORMITY"],
    "REG": ["OVL_X", "OVL_Y"],
}

rows = []
for i in range(1, 21):
    meas_type = random.choice(MEAS_TYPES)
    oper = f"OPER_{i:03d}_{meas_type}"
    oi_rate = random.choice([0.1, 0.25, 0.5])
    actual_rate = round(oi_rate * random.uniform(0.5, 1.6), 3)
    data_count = random.randint(10, 120)
    for item in ITEMS[meas_type]:
        cpk_int = round(random.uniform(0.8, 2.5), 2)
        cpk_ext = round(cpk_int + random.uniform(0, 0.8), 2)
        rows.append({
            "OPER_NAME": oper,
            "ITEM_NAME": item,
            "MEAS_TYPE": meas_type,
            "DATA_COUNT": data_count,
            "CPK_EXT": cpk_ext,
            "CPK_INT": cpk_int,
            "OI_SAMPLING_RATE": oi_rate,
            "ACTUAL_SAMPLING_RATE": actual_rate,
        })

os.makedirs("examples", exist_ok=True)
pd.DataFrame(rows).to_csv("examples/fake_detail.csv", index=False, encoding="utf-8-sig")
print(f"已產生 examples/fake_detail.csv，共 {len(rows)} 列")
