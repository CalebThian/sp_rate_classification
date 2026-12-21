# -*- coding: utf-8 -*-
"""
mcp_server.py — 把 sampling rate 分類工具包成 MCP server，讓 Hermes Agent 可以呼叫

Hermes 會用 stdio 啟動這支程式，所以：
  ⚠ 這支程式「不能 print 到 stdout」（stdout 是 Hermes 和這支程式溝通的管道）
    所有原本會 print 的地方都導到 stderr。

提供的工具（在 Hermes 裡名稱會變成 mcp_sp_rate_<工具名>）：
  classify_sampling_rate  跑一次分類，回傳統計與輸出檔路徑
  get_group_detail        查某個 OPER_NAME 的分類結果與原因
  list_top_deviations     列出偏差最大的組合（優先處理清單）

兩種啟動方式：
  python mcp_server.py                       # stdio：Hermes 和這支程式在「同一台」電腦
  python mcp_server.py --http --port 8765    # HTTP：Hermes 在「另一台」電腦，用網址連進來
      HTTP 模式建議設定環境變數 SP_RATE_TOKEN，Hermes 要帶 Authorization: Bearer <token> 才能呼叫

測試：
  python mcp_server.py --selftest     # 不經過 Hermes，直接用假資料跑一次
"""

import contextlib
import os
import sys

# 不管 Hermes 從哪個資料夾啟動，都能 import 同資料夾的 config / rules / engine
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.chdir(HERE)

import config  # noqa: E402
from engine import RuleFormatError, classify, clean_raw, read_csv_raw  # noqa: E402
from excel_output import build_output, write_excel  # noqa: E402
from main import build_settings, has_openpyxl  # noqa: E402

try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer as _Server  # noqa: E402
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server  # noqa: E402

mcp = _Server("sp_rate")

# 最近一次分類的結果（站點彙總表），給查詢工具用
_last = {"result": None, "input": None}


def _run(input_csv, output_path, encoding, make_charts):
    """實際執行分類；所有 print 都導到 stderr。"""
    with contextlib.redirect_stdout(sys.stderr):
        cfg = build_settings()
        encodings = [encoding] if encoding else config.ENCODINGS_TO_TRY
        raw, enc = read_csv_raw(input_csv, encodings)
        df = clean_raw(raw)
        result = classify(df, config.GROUP_COLUMNS, cfg)
        out, new_cols = build_output(raw, result, config.GROUP_COLUMNS)

        if not output_path.lower().endswith(".csv") and not has_openpyxl():
            output_path = os.path.splitext(output_path)[0] + ".csv"
        out_dir = os.path.dirname(output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        if output_path.lower().endswith(".csv"):
            out.to_csv(output_path, index=False, encoding=config.OUTPUT_ENCODING)
            result.to_csv(os.path.splitext(output_path)[0] + "_站點彙總.csv",
                          index=False, encoding=config.OUTPUT_ENCODING)
        else:
            write_excel(output_path, out, new_cols, result)

        chart_info = None
        if make_charts:
            from charts import make_html_report
            chart_dir = os.path.join(os.path.dirname(output_path) or ".", "charts")
            chart_info = make_html_report(result, cfg, config.GROUP_COLUMNS,
                                          os.path.join(chart_dir, "統計圖表.html"))
            chart_info = os.path.abspath(chart_info) if chart_info else None
    return result, enc, os.path.abspath(output_path), chart_info


@mcp.tool()
def classify_sampling_rate(input_csv: str = "", output_path: str = "",
                           encoding: str = "", make_charts: bool = False) -> dict:
    """依 SOP 規則分類每個 OPER_NAME（+ key）的 sampling rate（過高 / 過低 / 正常 / 特殊類別）。

    Args:
        input_csv: detail CSV 的完整路徑；空白則用 config.py 的 INPUT_CSV
        output_path: 結果檔路徑（.xlsx 或 .csv）；空白則用 config.py 的 OUTPUT_PATH
        encoding: 強制編碼（cp950、utf-8-sig、gb18030…）；空白則自動判斷
        make_charts: 是否另外產生互動式統計圖表 HTML
    """
    input_csv = input_csv or config.INPUT_CSV
    output_path = output_path or config.OUTPUT_PATH
    try:
        result, enc, out_abs, chart = _run(input_csv, output_path, encoding or None, make_charts)
    except RuleFormatError as e:
        return {"ok": False, "error": f"rules.py 格式錯誤：{e}"}
    except PermissionError:
        return {"ok": False, "error": f"無法寫入 {output_path}，檔案可能在 Excel 中開著"}
    except Exception as e:  # 讓 Agent 看得到錯誤訊息，而不是整個 server 掛掉
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}

    _last["result"], _last["input"] = result, input_csv
    return {
        "ok": True,
        "input": os.path.abspath(input_csv),
        "encoding": enc,
        "group_columns": config.GROUP_COLUMNS,
        "group_count": int(len(result)),
        "counts": {str(k): int(v) for k, v in result["分類"].value_counts().items()},
        "output_file": out_abs,
        "chart_html": chart,
    }


def _need_result():
    if _last["result"] is None:
        classify_sampling_rate()
    return _last["result"]


@mcp.tool()
def get_group_detail(oper_name: str) -> dict:
    """查詢某個 OPER_NAME 的分類、製程類別、標準抽樣率、差距與原因（使用最近一次分類結果）。

    Args:
        oper_name: 站點名稱，可只輸入部分文字（不分大小寫）
    """
    result = _need_result()
    site_col = config.GROUP_COLUMNS[0]
    hit = result[result[site_col].astype(str).str.contains(oper_name, case=False, na=False, regex=False)]
    if hit.empty:
        return {"found": 0, "message": f"找不到包含「{oper_name}」的 {site_col}"}
    hit = hit.head(50).astype(object).where(hit.head(50).notna(), None)
    return {"found": int(len(hit)), "rows": hit.to_dict(orient="records")}


@mcp.tool()
def list_top_deviations(label: str = "", top_n: int = 15) -> dict:
    """列出偏差（差距）最大的組合，可當作優先處理清單。

    Args:
        label: 只看某一種分類，例如「Sampling rate 過高」；空白則全部
        top_n: 要列出幾筆
    """
    result = _need_result()
    df = result
    if label:
        df = df[df["分類"].astype(str).str.contains(label, na=False, regex=False)]
    if "差距" in df.columns:
        df = df.assign(_abs=df["差距"].abs()).sort_values("_abs", ascending=False).drop(columns="_abs")
    df = df.head(top_n)
    df = df.astype(object).where(df.notna(), None)
    return {"count": int(len(df)), "rows": df.to_dict(orient="records")}


class _TokenGate:
    """HTTP 模式的簡單門禁：有設定 SP_RATE_TOKEN 時，要求 Authorization: Bearer <token>"""

    def __init__(self, app, token):
        self.app, self.token = app, token

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and self.token:
            headers = dict(scope.get("headers") or [])
            auth = headers.get(b"authorization", b"").decode("latin-1")
            if auth != f"Bearer {self.token}":
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"text/plain; charset=utf-8")]})
                await send({"type": "http.response.body", "body": b"Unauthorized"})
                return
        await self.app(scope, receive, send)


def run_http(host, port):
    import uvicorn
    try:   # mcp 2.x
        app = mcp.streamable_http_app(host=host)
    except TypeError:   # mcp 1.x
        mcp.settings.host = host
        if host not in ("127.0.0.1", "localhost"):
            # 1.x 建立時預設只接受 localhost 的 Host 標頭，其他電腦連進來會得到 421
            from mcp.server.transport_security import TransportSecuritySettings
            mcp.settings.transport_security = TransportSecuritySettings(
                enable_dns_rebinding_protection=False)
        app = mcp.streamable_http_app()
    token = os.environ.get("SP_RATE_TOKEN", "")
    if not token:
        print("[提醒] 沒有設定 SP_RATE_TOKEN，同網段的任何人都能呼叫這個服務", file=sys.stderr)
    print(f"MCP 服務網址：http://<這台電腦的IP>:{port}/mcp", file=sys.stderr)
    uvicorn.run(_TokenGate(app, token), host=host, port=port)


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--http", action="store_true", help="用 HTTP 提供服務（Hermes 在另一台電腦）")
    ap.add_argument("--host", default="0.0.0.0", help="HTTP 模式綁定的位址")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    if a.selftest:
        import json
        print(json.dumps(classify_sampling_rate(output_path="output/selftest.xlsx"),
                         ensure_ascii=False, indent=2, default=str))
        print(json.dumps(list_top_deviations(top_n=3), ensure_ascii=False, indent=2, default=str))
    elif a.http:
        run_http(a.host, a.port)
    else:
        mcp.run()  # stdio 模式，給 Hermes 用
