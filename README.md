# Sampling Rate 分類工具

讀取 detail CSV，對每個 `OPER_NAME` 依照 SOP 規則分類為 **過高 / 過低 / 正常**，並寫出命中的規則和原因。

> ⚠ 本 repo 只放程式碼與**假資料**。真實的 CSV 和 SOP 規則只放在公司電腦上，不要 commit。
> `.gitignore` 預設會忽略所有 `.csv` / `.xlsx`（`examples/` 的假資料除外），降低誤傳的風險。

## 檔案說明

| 檔案 | 用途 | 需要改嗎 |
|---|---|---|
| `rules.py` | 門檻數字、指標計算、分類規則 | **要**，依 SOP 改寫 |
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
   - **第 1 部分**：把門檻數字換成 SOP 的數字。
   - **第 2 部分** `summarize()`：用真實欄位名稱算出規則需要的指標。
   - **第 3 部分** `RULES`：依 SOP 條文逐條改寫，**越優先的放越上面**。
3. 執行 `python main.py --input 真實檔案.csv`，抽幾個站點人工核對結果。

## 輸出欄位

| 欄位 | 意思 |
|---|---|
| `OPER_NAME` | 站點 |
| `分類` | 過高 / 過低 / 正常；另有 `未分類`（沒有規則符合）、`無法判斷`（計算出錯或指標有空值） |
| `命中規則` | 哪一條規則決定了這個分類 |
| `原因` | 用數字說明為什麼 |
| 其他欄位 | `summarize()` 算出的指標，方便核對 |
