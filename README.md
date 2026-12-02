# Sampling Rate 分類工具

讀取 detail CSV，對每個 `OPER_NAME`：

1. 依指標（量測類別、min Cpk……）判斷**製程類別**，例如「ECD 且 Cpk < 1.5」
2. 查出該類別的**標準抽樣率**
3. 比較 CSV 中的**目前抽樣率**與標準值，超過門檻判為 **過高 / 過低**，否則為 **正常**

> ⚠ 本 repo 只放程式碼與**假資料**。真實的 CSV 和 SOP 規則只放在公司電腦上，不要 commit。
> `.gitignore` 預設會忽略所有 `.csv` / `.xlsx`（`examples/` 的假資料除外），降低誤傳的風險。

## 檔案說明

| 檔案 | 用途 | 需要改嗎 |
|---|---|---|
| `rules.py` | 指標計算、製程類別與標準抽樣率、門檻 | **要**，依 SOP 改寫 |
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

1. 打開真實 CSV，記下需要用到的欄位名稱。
2. 修改 `rules.py`：
   - **步驟 1** `summarize()`：用真實欄位名稱算出指標，**一定要回傳 `目前抽樣率`**。
   - **步驟 2** `CATEGORIES`：列出每個製程類別的條件與標準抽樣率，**由上往下比對，第一個符合的就採用**。
   - **步驟 3** 門檻：`COMPARE_MODE`（相對 / 絕對）、`HIGH_THRESHOLD`、`LOW_THRESHOLD`。個別類別可以用 `high_threshold=`、`low_threshold=` 覆蓋。
3. 執行 `python main.py --input 真實檔案.csv`，抽幾個站點人工核對結果。

## 輸出欄位

| 欄位 | 意思 |
|---|---|
| `OPER_NAME` | 站點 |
| `分類` | 過高 / 過低 / 正常；另有 `未分類`（不屬於任何製程類別）、`無法判斷`（計算出錯或指標有空值） |
| `製程類別` | 比對到的類別 |
| `目前抽樣率` / `標準抽樣率` | 兩者比較的數值 |
| `差距` | relative：(目前−標準)/標準；absolute：目前−標準 |
| `原因` | 用數字說明為什麼 |
| 其他欄位 | `summarize()` 算出的指標，方便核對 |
