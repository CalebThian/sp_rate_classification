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
| 4 | 另外三種類別；符合時取代初步分類（**優先於「無法判斷」與「未分類」**） | `SPECIAL_RULES` |

## 檔案說明

| 檔案 | 用途 | 需要改嗎 |
|---|---|---|
| `rules.py` | 欄位對照、製程類別、門檻、特殊規則 | **要**，依 SOP 改寫 |
| `config.py` | 檔案路徑、**分組欄位 `GROUP_COLUMNS`** | **要**，填入 key 欄位名稱 |
| `engine.py` | 分類引擎 | 不用 |
| `main.py` | 執行入口 | 不用 |
| `excel_output.py` | 輸出 Excel | 不用 |
| `charts.py` | 統計圖表（PNG、互動式網頁） | 不用 |
| `mcp_server.py` | 包成 MCP server，給 Hermes Agent 呼叫 | 不用 |
| `make_fake_data.py` | 產生假資料 | 不用 |
| `test_engine.py` | 自動測試 | 不用 |

## 安裝與執行

```bash
pip install -r requirements.txt      # pandas；openpyxl、matplotlib、plotly 為選用

python make_fake_data.py              # 產生假資料（第一次測試用）
python main.py                        # 用假資料跑一次

python main.py --input 你的檔案.csv --output output/result.xlsx  # 用真實資料
python -m unittest -v                 # 確認引擎正常
```

## 統計圖表

每次執行後會在輸出資料夾的 `charts/` 產生（不想要圖表可加 `--no-charts`）：

| 檔案 | 需要的套件 | 用途 |
|---|---|---|
| `1_分類數量.png` ～ `5_差距分布.png` | matplotlib | 貼進報告、簡報 |
| `統計圖表.html` | plotly | 用瀏覽器開啟，滑鼠移上去可看站點名稱與數值、可縮放；**已內嵌 plotly，不需網路** |

5 張圖：

1. **分類數量（依站點類別）**：每個分類有幾組，並依站點類別（ECD、THK、REG……）分段，例如「60 組（33%）：ECD 20、THK 10、REG 30」
2. **製程類別 × 分類**：哪一種製程類別的問題最多
3. **目前 vs 標準抽樣率**：虛線上方 = 過高、下方 = 過低，灰底是正常範圍
4. **偏差最大的組合**：過高、過低各取前 15 名，可當作優先處理清單
5. **差距分布**：依區間上色（低於下限 / 正常範圍 / 高於上限）

顏色固定：紅 = 過高、藍 = 過低、灰 = 正常，特殊類別依序取色。圖 3、圖 5 的灰底用共用門檻；個別類別有自訂門檻時，分類以該類別為準。

沒有安裝 matplotlib 或 plotly 時，該種圖表會略過，不影響分類結果。PNG 的中文字型會依序尋找「微軟正黑體」等常見字型；若圖中中文變成方框，表示電腦上找不到中文字型。

## 中文支援

- **CSV 編碼自動判斷**：依序嘗試 `utf-8-sig` → `cp950` → `big5hkscs` → `gb18030`；Excel「Unicode 文字」（UTF-16、Tab 分隔）也會自動辨識。
- **欄位名稱、內容、檔名都可以是中文**，`rules.py` 的 `COLUMNS` 右邊直接填中文欄位名稱即可。
- **全形自動轉半形**：`ＥＣＤ` → `ECD`、`５０％` → `50%`，前後空白（含全形空白）會去掉。
- **輸出用 `utf-8-sig`**，Excel 直接打開不會亂碼。
- 每次執行會先印出**欄位名稱和第一列**，請確認中文正常。若是亂碼（常見於簡體中文檔被誤判為 Big5），加上 `--encoding`：

```bash
python main.py --input 檔案.csv --encoding gb18030   # 簡體中文
python main.py --input 檔案.csv --encoding cp950     # 繁體中文 Big5
```

- 編輯 `rules.py` 後請**存成 UTF-8**（VS Code 預設即是）。若存成 Big5，執行時會出現 `SyntaxError: Non-UTF-8 code`。

## 在公司電腦上要做的事

1. `config.py` 的 `GROUP_COLUMNS`：第一個放站點欄位，後面放 key 欄位，例如 `["OPER_NAME", "你的key欄位"]`。同一站點、不同 key 會各自判斷。
1. `COLUMNS`：右邊換成真實 CSV 的欄位名稱。
2. `CATEGORIES`：列出每個製程類別的條件與標準抽樣率（由上往下，第一個符合的採用）。
3. 門檻：`COMPARE_MODE`（`relative` 相對 / `absolute` 絕對）、`HIGH_THRESHOLD`、`LOW_THRESHOLD`。
4. `SPECIAL_RULES`：把三條示範規則換成 SOP 的三種類別。
5. 執行後抽幾個站點，人工對照 SOP 核對。

## 輸出

預設輸出 `output/classification_result.xlsx`：

**工作表「分類結果」**：原 CSV 的每一列、每一欄都保持原樣，最後新增三欄（淡黃色標題）：

| 欄位 | 意思 |
|---|---|
| `分類` | 最終結果；同一組 OPER_NAME + key 的每一列都填同樣的值 |
| `製程類別` | 比對到的製程類別；未分類、無法判斷的組合為空白 |
| `原因` | 用數字說明為什麼 |

- 原檔案若已有同名欄位，新欄位會自動改名為 `分類_2` 等，不會蓋掉原資料。
- 一般數字會存成 Excel 數字；開頭是 0 的代碼（如 `007`）和超過 15 位數的編號保持文字。
- `OPER_NAME` 空白的列，分類為 `無法判斷`；key 空白的列視為獨立的一組，照常判斷。
- 同一組內 4 個欄位若仍有不同值，表示可能還需要加入其他 key 欄位到 `GROUP_COLUMNS`。

**工作表「站點彙總」**：每組 OPER_NAME + key 一列，含 `初步分類`、`製程類別`、`標準抽樣率`、`差距`、`資料問題`，方便核對。

**沒有 openpyxl 也可以用**：電腦上沒有安裝 openpyxl 時，程式會自動改為輸出 CSV。也可以自己用 `--output xxx.csv` 指定 CSV。CSV 模式會產生兩個檔案：

- `xxx.csv`：原檔案格式 + 「分類」「製程類別」「原因」三欄（等同 Excel 的「分類結果」工作表）
- `xxx_站點彙總.csv`：等同 Excel 的「站點彙總」工作表
執行時 Excel 檔若正開著會無法寫入，請先關閉。

特殊分類：`未分類`（不屬於任何製程類別）、`無法判斷`（欄位不存在、有空值、同一站點出現不同數值、計算出錯、特殊規則寫錯）。

只要符合任一條特殊規則，就不會被判成 `無法判斷` 或 `未分類`；若當時資料有缺漏，會寫在 `資料問題` 欄供核對。

## 串接 Hermes Agent（MCP）

`mcp_server.py` 把分類工具包成 MCP server，Hermes 會用 stdio 啟動它。

```bash
pip install mcp
python mcp_server.py --selftest     # 不經過 Hermes，先確認能跑
```

在 `~/.hermes/config.yaml` 加上（換成你的完整路徑；Windows 路徑請用 `/`）：

```yaml
mcp_servers:
  sp_rate:
    command: "/完整路徑/python"
    args: ["/完整路徑/sp_rate_classification/mcp_server.py"]
    timeout: 300
    connect_timeout: 60
```

然後 `hermes mcp test sp_rate`，或在 Hermes 對話中輸入 `/reload mcp`。

| Hermes 裡的工具 | 用途 |
|---|---|
| `mcp_sp_rate_classify_sampling_rate` | 跑分類，回傳各類別數量與輸出檔路徑 |
| `mcp_sp_rate_get_group_detail` | 查某個 OPER_NAME 的分類與原因 |
| `mcp_sp_rate_list_top_deviations` | 偏差最大的組合（優先處理清單） |

⚠ MCP 透過 stdout 溝通，修改 `mcp_server.py` 時不要直接 `print`。

### Hermes 在另一台電腦（HTTP 模式）

Hermes 裝在公司伺服器、你用網址開 dashboard 時，有兩種做法：

**A. 程式放在 Hermes 那台伺服器**：在伺服器上 `git clone`、`pip install -r requirements.txt`，再到 dashboard 的 **MCP** 頁面新增 stdio server（command 填 python 完整路徑，args 填 `mcp_server.py` 完整路徑）。CSV 也要放在伺服器上。

**B. 程式留在資料所在的電腦，用 HTTP 提供給 Hermes**：

```bash
# Windows PowerShell： $env:SP_RATE_TOKEN="自己想一串長密碼"
export SP_RATE_TOKEN="自己想一串長密碼"
python mcp_server.py --http --port 8765
```

然後到 dashboard 的 **MCP** 頁面新增 HTTP server，URL 填 `http://<這台電腦的IP>:8765/mcp`。
dashboard 若無法填 header，改在 Hermes 伺服器的 `~/.hermes/config.yaml` 寫：

```yaml
mcp_servers:
  sp_rate:
    url: "http://<這台電腦的IP>:8765/mcp"
    headers:
      Authorization: "Bearer 自己想一串長密碼"
    timeout: 300
```

注意：B 模式下 `input_csv` 指的是**跑 mcp_server.py 那台電腦**上的路徑；這個視窗關掉，Hermes 就呼叫不到工具。

