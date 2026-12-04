# Sampling Rate 分類工具

讀取 detail CSV，對每個 `OPER_NAME` 分類 sampling rate。

📌 **抽樣率與門檻一律用百分比數字：100 = 100%，25 = 25%，1 = 1%**

> ⚠ 本 repo 只放程式碼與**假資料**。真實的 CSV 和 SOP 規則只放在公司電腦上，不要 commit。
> `.gitignore` 預設會忽略所有 `.csv` / `.xlsx`（`examples/` 的假資料除外），降低誤傳的風險。

## 判斷流程

| 步驟 | 做什麼 | 在 `rules.py` 的哪裡 |
|---|---|---|
| 1 | 從 CSV 取出 4 個欄位：抽樣率、Min Cpk、SPEC、站點類別 | `COLUMNS` |
| 2 | 判斷製程類別，取得標準抽樣率 | `CATEGORIES` |
| 3 | 目前抽樣率 vs 標準 → 正常 / 過高 / 過低（初步分類） | `COMPARE_MODE`、門檻 |
| 4 | 另外三種類別；符合時取代初步分類 | `SPECIAL_RULES` |

## 檔案說明

| 檔案 | 用途 | 需要改嗎 |
|---|---|---|
| `rules.py` | 欄位對照、製程類別、門檻、特殊規則 | **要**，依 SOP 改寫 |
| `config.py` | 檔案路徑、分組欄位名稱 | 視情況 |
| `engine.py` | 分類引擎 | 不用 |
| `main.py` | 執行入口 | 不用 |
| `make_fake_data.py` | 產生假資料 | 不用 |
| `test_engine.py` | 自動測試 | 不用 |

## 安裝與執行

```bash
pip install -r requirements.txt      # 只需要 pandas

python make_fake_data.py              # 產生假資料（第一次測試用）
python main.py                        # 用假資料跑一次

python main.py --input 你的檔案.csv --output output/result.csv   # 用真實資料
python -m unittest -v                 # 確認引擎正常
```

## 在公司電腦上要做的事

1. `COLUMNS`：右邊換成真實 CSV 的欄位名稱。
2. `CATEGORIES`：列出每個製程類別的條件與標準抽樣率（由上往下，第一個符合的採用）。
3. 門檻：`COMPARE_MODE`（`relative` 相對 / `absolute` 絕對）、`HIGH_THRESHOLD`、`LOW_THRESHOLD`。
4. `SPECIAL_RULES`：把三條示範規則換成 SOP 的三種類別。
5. 執行後抽幾個站點，人工對照 SOP 核對。

## 輸出欄位

| 欄位 | 意思 |
|---|---|
| `分類` | 最終結果 |
| `初步分類` | 只看門檻比較的結果（正常 / 過高 / 過低），方便看特殊規則覆蓋了什麼 |
| `製程類別` / `標準抽樣率` / `差距` | 比較用的數值 |
| `原因` | 用數字說明為什麼 |
| `抽樣率` / `min_cpk` / `spec` / `站點類別` | 從 CSV 取出的原始值 |

特殊分類：`未分類`（不屬於任何製程類別）、`無法判斷`（欄位不存在、有空值、同一站點出現不同數值、計算出錯）。
