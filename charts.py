# -*- coding: utf-8 -*-
"""
charts.py — 統計圖表（一般情況不需要修改）

兩種輸出，內容相同的 5 張圖：
  B. PNG 圖片（matplotlib）：適合貼進報告、簡報
  C. 互動式網頁 HTML（plotly）：滑鼠移上去可看站點名稱與數值，可縮放；不需要網路

  1. 分類數量            ：整體有多少組過高、過低、正常……，每一類再依站點類別拆分
  2. 製程類別 × 分類      ：哪一種製程類別的問題最多
  3. 目前 vs 標準抽樣率   ：對角線上方 = 過高，下方 = 過低，離線越遠偏差越大
  4. 偏差最大的組合       ：最該優先處理的清單
  5. 差距分布            ：大部分組合偏離標準多少

沒有安裝 matplotlib 或 plotly 時，該種輸出會略過，不影響分類結果。
"""

import os

import numpy as np
import pandas as pd

from engine import ERROR_LABEL, UNMATCHED_LABEL, as_column_list

# ---------------------------------------------------------------------
# 顏色：過高 / 過低 是相反的兩端（紅 / 藍），正常是中性灰；
# 特殊類別依固定順序取色（已用色盲模擬檢查過，相鄰顏色都分得開）。
# ---------------------------------------------------------------------
HIGH_COLOR = "#ec4647"
LOW_COLOR = "#257de0"
NORMAL_COLOR = "#9e9e9e"
SPECIAL_COLORS = ["#00b894", "#6a4ce2", "#ee7fac", "#f47230", "#f2a600", "#008a17"]
UNMATCHED_COLOR = "#cfcfcf"
ERROR_COLOR = "#5c5c5c"
INK = "#191919"
INK_2 = "#666666"
GRID = "#e6e6e6"

# 中文字型：依序找第一個電腦上有的
CJK_FONTS = ["Microsoft JhengHei", "微軟正黑體", "Noto Sans CJK TC", "Noto Sans TC",
             "PingFang TC", "Heiti TC", "Microsoft YaHei", "SimHei", "Arial Unicode MS"]

TOP_N = 15


# =====================================================================
# 共用：整理資料
# =====================================================================
def label_order(cfg):
    """分類的固定順序與顏色（顏色跟著分類走，不會因資料不同而改變）。"""
    order = [cfg.high_label, cfg.low_label, cfg.normal_label]
    colors = {cfg.high_label: HIGH_COLOR, cfg.low_label: LOW_COLOR, cfg.normal_label: NORMAL_COLOR}
    for i, rule in enumerate(cfg.special_rules):
        if rule.label not in colors:
            order.append(rule.label)
            colors[rule.label] = SPECIAL_COLORS[i] if i < len(SPECIAL_COLORS) else NORMAL_COLOR
    order += [UNMATCHED_LABEL, ERROR_LABEL]
    colors[UNMATCHED_LABEL] = UNMATCHED_COLOR
    colors[ERROR_LABEL] = ERROR_COLOR
    return order, colors


def prepare(result, group_columns):
    """加上「組合」名稱欄，例如 OPER_001 / KEY_A。"""
    df = result.copy()
    cols = as_column_list(group_columns)
    df["組合"] = df[cols].apply(
        lambda r: " / ".join(str(v) for v in r if not pd.isna(v) and str(v) != ""), axis=1)
    for c in ("抽樣率", "標準抽樣率", "差距"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "製程類別" not in df.columns:
        df["製程類別"] = np.nan
    df["製程類別"] = df["製程類別"].fillna("（無類別）")
    return df


# 站點類別的顏色（避開紅、藍，因為紅藍已代表過高、過低；此順序已通過色弱檢查）
TYPE_COLORS = ["#00b894", "#f47230", "#6a4ce2", "#ee7fac", "#f2a600", "#008a17"]
TYPE_FIELD = "站點類別"
OTHER_TYPE = "其他"
BLANK_TYPE = "（空白）"


def type_breakdown(df, order):
    """每個分類底下，各站點類別各有幾組。

    回傳 (表格：列 = 分類、欄 = 站點類別, 站點類別的顏色)。
    站點類別依整體數量由多到少排列，顏色固定跟著站點類別走；
    超過 6 種時，數量最少的合併成「其他」。
    """
    types = df[TYPE_FIELD].where(df[TYPE_FIELD].notna(), BLANK_TYPE).astype(str) \
        if TYPE_FIELD in df.columns else pd.Series(BLANK_TYPE, index=df.index)
    ranked = [t for t in types.value_counts().index if t != BLANK_TYPE]
    if len(ranked) > len(TYPE_COLORS):
        keep = ranked[:len(TYPE_COLORS) - 1]
        types = types.where(types.isin(keep + [BLANK_TYPE]), OTHER_TYPE)
        ranked = keep + [OTHER_TYPE]
    type_order = ranked + ([BLANK_TYPE] if (types == BLANK_TYPE).any() else [])
    colors = {t: TYPE_COLORS[i] for i, t in enumerate(ranked) if t != OTHER_TYPE}
    colors[OTHER_TYPE] = NORMAL_COLOR
    colors[BLANK_TYPE] = UNMATCHED_COLOR

    table = pd.crosstab(df["分類"], types).reindex(columns=type_order, fill_value=0)
    labels = [l for l in order if l in table.index] + [l for l in table.index if l not in order]
    return table.loc[labels], colors


def breakdown_text(row, total):
    """例如：60 組（33%）：ECD 20、REG 30、THK 10"""
    n = int(row.sum())
    parts = "、".join(f"{t} {int(v)}" for t, v in row.items() if v > 0)
    return f"{n} 組（{n / total:.0%}）：{parts}"


def scatter_group(label, cfg):
    """散佈圖只分 4 組（顏色太多會分不清）：過高、過低、正常、特殊類別。"""
    if label in (cfg.high_label, cfg.low_label, cfg.normal_label):
        return label
    return "特殊類別"


SCATTER_STYLE = {  # 顏色 + 形狀，色弱也分得出來
    "high": (HIGH_COLOR, "^"), "low": (LOW_COLOR, "v"),
    "normal": (NORMAL_COLOR, "o"), "special": (SPECIAL_COLORS[0], "D"),
}


def scatter_styles(cfg):
    return {cfg.high_label: SCATTER_STYLE["high"], cfg.low_label: SCATTER_STYLE["low"],
            cfg.normal_label: SCATTER_STYLE["normal"], "特殊類別": SCATTER_STYLE["special"]}


def gap_unit(cfg):
    return "%" if cfg.mode == "relative" else " 個百分點"


def gap_axis_title(cfg):
    if cfg.mode == "relative":
        return "差距（%，(目前 − 標準) ÷ 標準）"
    return "差距（個百分點，目前 − 標準）"


def threshold_band(std, cfg):
    """門檻範圍：標準抽樣率 → (下限, 上限)。"""
    std = np.asarray(std, dtype=float)
    if cfg.mode == "relative":
        return std * (1 - cfg.low_th / 100), std * (1 + cfg.high_th / 100)
    return std - cfg.low_th, std + cfg.high_th


def jitter(values, width, seed=0):
    """標準抽樣率常常只有幾種值，點會疊在一起；水平方向稍微錯開。"""
    rng = np.random.default_rng(seed)
    return np.asarray(values, dtype=float) + rng.uniform(-width, width, len(values))


def gap_bin_edges(g, cfg):
    """分箱邊界，並確保門檻剛好落在邊界上，每一箱只屬於一個區間。

    每一箱包含左邊界、不含右邊界，所以：
      下限 -20 直接當邊界 → 剛好 -20 落在正常那一箱
      上限 +20 往右移一點點 → 剛好 +20 也落在正常那一箱（等於門檻算正常）
    """
    bins = min(40, max(10, int(np.sqrt(len(g)) * 2)))
    edges = set(np.histogram_bin_edges(g, bins=bins).round(6))
    lo, hi = min(edges), max(edges)
    width = (hi - lo) / bins
    for th in (-cfg.low_th, cfg.high_th + 1e-6):
        if lo < th < hi:
            # 拿掉離門檻太近的原本邊界，避免出現很細的柱子
            edges = {e for e in edges if e in (lo, hi) or abs(e - th) >= width * 0.5}
            edges.add(th)
    return sorted(edges)


def split_by_threshold(g, cfg):
    """差距分成三段：低於下限 / 正常範圍 / 高於上限（共用門檻）。"""
    below = g[g < -cfg.low_th]
    above = g[g > cfg.high_th]
    mid = g[(g >= -cfg.low_th) & (g <= cfg.high_th)]
    return [below, mid, above], ["低於下限", "正常範圍內", "高於上限"], [LOW_COLOR, NORMAL_COLOR, HIGH_COLOR]


def top_gaps(df, cfg, n=TOP_N):
    d = df.dropna(subset=["差距"])
    over = d[d["分類"] == cfg.high_label].nlargest(n, "差距")
    under = d[d["分類"] == cfg.low_label].nsmallest(n, "差距")
    return pd.concat([over, under]).sort_values("差距")


# =====================================================================
# B. PNG 圖片（matplotlib）
# =====================================================================
def _setup_matplotlib():
    import matplotlib
    matplotlib.use("Agg")  # 不開視窗，直接存檔
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    available = {f.name for f in font_manager.fontManager.ttflist}
    font = next((f for f in CJK_FONTS if f in available), None)
    plt.rcParams.update({
        "font.sans-serif": ([font] if font else []) + ["DejaVu Sans"],
        "font.family": "sans-serif",
        "axes.unicode_minus": False,      # 負號正常顯示
        "axes.edgecolor": GRID, "axes.labelcolor": INK_2,
        "xtick.color": INK_2, "ytick.color": INK_2,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.titlesize": 14, "axes.titleweight": "bold", "axes.titlecolor": INK,
        "font.size": 10, "figure.dpi": 100, "savefig.dpi": 150,
    })
    return plt, font


def _title(ax, title, subtitle):
    ax.set_title(title, loc="left", pad=26)
    ax.annotate(subtitle, xy=(0, 1), xycoords="axes fraction", xytext=(0, 8),
                textcoords="offset points", color=INK_2, fontsize=9, va="bottom")


def _int_ticks(axis):
    from matplotlib.ticker import MaxNLocator
    axis.set_major_locator(MaxNLocator(integer=True))


def _bar_height(n):
    return max(2.6, 0.38 * n + 1.4)


def make_png_charts(result, cfg, group_columns, out_dir):
    """產生 PNG 圖片，回傳檔案路徑清單。沒有 matplotlib 時回傳 None。"""
    try:
        plt, font = _setup_matplotlib()
    except ImportError:
        return None
    if font is None:
        print("[提醒] 找不到中文字型，圖片中的中文可能變成方框。Windows 請確認有「微軟正黑體」。")

    os.makedirs(out_dir, exist_ok=True)
    df = prepare(result, group_columns)
    order, colors = label_order(cfg)
    files = []

    def save(fig, name):
        path = os.path.join(out_dir, name)
        fig.savefig(path, bbox_inches="tight", facecolor="white")
        plt.close(fig)
        files.append(path)

    # 1. 分類數量（依站點類別拆分） -------------------------------------------
    table, type_colors = type_breakdown(df, order)
    labels = list(table.index)[::-1]  # 橫條圖由上往下
    fig, ax = plt.subplots(figsize=(10, _bar_height(len(labels)) + 0.4))
    left = np.zeros(len(labels))
    for t in table.columns:
        vals = table.loc[labels, t].values
        ax.barh(labels, vals, left=left, color=type_colors[t], edgecolor="white",
                linewidth=1.2, height=0.6, label=t)
        left += vals
    for y, l in enumerate(labels):
        ax.text(left[y], y, "  " + breakdown_text(table.loc[l], len(df)), va="center", color=INK, fontsize=9)
    ax.set_xlim(0, left.max() * 1.9)
    _int_ticks(ax.xaxis)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("組數")
    ax.legend(title="站點類別", loc="lower right", frameon=False, fontsize=9, title_fontsize=9)
    _title(ax, "1. 分類數量（依站點類別）", f"共 {len(df)} 組；每根長條依站點類別分段")
    save(fig, "1_分類數量.png")

    # 2. 製程類別 × 分類 ---------------------------------------------------
    pivot = df.pivot_table(index="製程類別", columns="分類", values="組合", aggfunc="count", fill_value=0)
    pivot = pivot[[l for l in order if l in pivot.columns] + [l for l in pivot.columns if l not in order]]
    pivot = pivot.loc[pivot.sum(axis=1).sort_values().index]
    fig, ax = plt.subplots(figsize=(9, _bar_height(len(pivot))))
    left = np.zeros(len(pivot))
    for col in pivot.columns:
        ax.barh(pivot.index, pivot[col], left=left, color=colors.get(col, NORMAL_COLOR),
                edgecolor="white", linewidth=1.2, height=0.6, label=col)
        left += pivot[col].values
    for y, total in enumerate(left):
        ax.text(total, y, f" {int(total)}", va="center", color=INK, fontsize=9)
    _int_ticks(ax.xaxis)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlabel("組數")
    ax.legend(loc="lower right", frameon=False, fontsize=9)
    _title(ax, "2. 製程類別 × 分類", "每一列是一個製程類別，顏色是分類結果")
    save(fig, "2_製程類別x分類.png")

    # 3. 目前 vs 標準 -------------------------------------------------------
    d = df.dropna(subset=["抽樣率", "標準抽樣率"])
    if len(d):
        fig, ax = plt.subplots(figsize=(8, 7))
        top = max(d["抽樣率"].max(), d["標準抽樣率"].max()) * 1.1
        xs = np.linspace(0, top, 100)
        lo, hi = threshold_band(xs, cfg)
        ax.fill_between(xs, lo, hi, color="#f0f0f0", label="正常範圍（共用門檻）", zorder=0)
        ax.plot(xs, xs, color=INK_2, linewidth=1, linestyle="--", label="目前 = 標準", zorder=1)
        styles = scatter_styles(cfg)
        groups = d.assign(g=d["分類"].map(lambda l: scatter_group(l, cfg)))
        for g, (color, marker) in styles.items():
            sub = groups[groups["g"] == g]
            if len(sub):
                ax.scatter(jitter(sub["標準抽樣率"], top * 0.008), sub["抽樣率"], s=46,
                           color=color, marker=marker, edgecolor="white", linewidth=0.8,
                           label=f"{g}（{len(sub)}）", zorder=3)
        ax.set_xlim(0, top)
        ax.set_ylim(0, top)
        ax.set_xlabel("標準抽樣率（%）")
        ax.set_ylabel("目前抽樣率（%）")
        ax.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.09), ncol=3, frameon=False, fontsize=9)
        _title(ax, "3. 目前 vs 標準抽樣率", "虛線上方 = 過高，下方 = 過低；點在水平方向略微錯開以免重疊")
        save(fig, "3_目前vs標準.png")

    # 4. 偏差最大的組合 ------------------------------------------------------
    t = top_gaps(df, cfg)
    if len(t):
        fig, ax = plt.subplots(figsize=(9, _bar_height(len(t))))
        bar_colors = [HIGH_COLOR if v > 0 else LOW_COLOR for v in t["差距"]]
        ax.barh(t["組合"], t["差距"], color=bar_colors, height=0.6)
        ax.axvline(0, color=INK_2, linewidth=0.8)
        span = t["差距"].abs().max()
        for y, v in enumerate(t["差距"]):
            ax.text(v, y, f" {v:+g} ", va="center", fontsize=8,
                    color=INK, ha="left" if v > 0 else "right")
        ax.set_xlim(min(t["差距"].min(), 0) - span * 0.18, max(t["差距"].max(), 0) + span * 0.18)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel(gap_axis_title(cfg))
        ax.tick_params(axis="y", labelsize=8)
        _title(ax, f"4. 偏差最大的組合（過高、過低各取前 {TOP_N}）",
               f"紅 = {cfg.high_label}，藍 = {cfg.low_label}")
        save(fig, "4_偏差最大的組合.png")

    # 5. 差距分布 ------------------------------------------------------------
    g = df["差距"].dropna()
    if len(g):
        fig, ax = plt.subplots(figsize=(9, 4.8))
        edges = gap_bin_edges(g, cfg)
        parts, names, cols = split_by_threshold(g, cfg)
        ax.hist(parts, bins=edges, stacked=True, color=cols, edgecolor="white", linewidth=1,
                label=[f"{n}（{len(p)}）" for n, p in zip(names, parts)])
        ax.axvspan(-cfg.low_th, cfg.high_th, color="#f0f0f0", zorder=0)
        _int_ticks(ax.yaxis)
        ax.yaxis.grid(True, color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        ax.set_xlabel(gap_axis_title(cfg))
        ax.set_ylabel("組數")
        ax.legend(frameon=False, fontsize=9, loc="upper right")
        _title(ax, "5. 差距分布",
               f"灰底 = 正常範圍（-{cfg.low_th:g} ~ +{cfg.high_th:g}，共用門檻；個別類別若有自訂門檻以該類別為準）")
        save(fig, "5_差距分布.png")

    return files


# =====================================================================
# C. 互動式網頁（plotly）
# =====================================================================
def make_html_report(result, cfg, group_columns, path):
    """產生單一 HTML 報告（內含 plotly，不需網路）。沒有 plotly 時回傳 None。"""
    try:
        import plotly.graph_objects as go
    except ImportError:
        return None

    df = prepare(result, group_columns)
    order, colors = label_order(cfg)
    font_family = ", ".join(f'"{f}"' for f in CJK_FONTS) + ", sans-serif"
    unit = gap_unit(cfg)

    def layout(fig, title, subtitle, height):
        fig.update_layout(
            template="plotly_white", height=height,
            title=dict(text=f"<b>{title}</b><br><span style='font-size:12px;color:{INK_2}'>{subtitle}</span>",
                       x=0, xanchor="left"),
            font=dict(family=font_family, color=INK, size=12),
            margin=dict(l=10, r=30, t=80, b=40),
            legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1,
                        traceorder="normal"),
            hoverlabel=dict(font_family=font_family),
        )
        fig.update_xaxes(gridcolor=GRID, zeroline=False)
        fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True)
        return fig

    figs = []

    # 1. 分類數量（依站點類別拆分）
    table, type_colors = type_breakdown(df, order)
    labels = list(table.index)
    counts = table.sum(axis=1)
    ys = labels[::-1]
    fig = go.Figure()
    for t in table.columns:
        vals = table.loc[ys, t].values
        fig.add_trace(go.Bar(
            y=ys, x=vals, name=t, orientation="h",
            marker=dict(color=type_colors[t], line=dict(color="white", width=1.5)),
            customdata=np.stack([vals / counts.loc[ys].values * 100], axis=1),
            hovertemplate=f"%{{y}}<br>{t}：%{{x}} 組（佔此分類 %{{customdata[0]:.0f}}%）<extra></extra>",
        ))
    for l in ys:
        fig.add_annotation(x=counts[l], y=l, text="  " + breakdown_text(table.loc[l], len(df)),
                           showarrow=False, xanchor="left", font=dict(size=11, color=INK))
    fig.update_layout(barmode="stack", legend_title_text="站點類別")
    fig.update_xaxes(range=[0, counts.max() * 1.9], title="組數")
    figs.append(layout(fig, "1. 分類數量（依站點類別）", f"共 {len(df)} 組；每根長條依站點類別分段",
                       150 + 45 * len(labels)))

    # 2. 製程類別 × 分類
    pivot = df.pivot_table(index="製程類別", columns="分類", values="組合", aggfunc="count", fill_value=0)
    pivot = pivot[[l for l in order if l in pivot.columns] + [l for l in pivot.columns if l not in order]]
    pivot = pivot.loc[pivot.sum(axis=1).sort_values().index]
    fig = go.Figure()
    for col in pivot.columns:
        fig.add_trace(go.Bar(
            y=pivot.index, x=pivot[col], name=col, orientation="h",
            marker=dict(color=colors.get(col, NORMAL_COLOR), line=dict(color="white", width=1.5)),
            hovertemplate=f"%{{y}}<br>{col}：%{{x}} 組<extra></extra>",
        ))
    fig.update_layout(barmode="stack")
    figs.append(layout(fig, "2. 製程類別 × 分類", "滑鼠移到色塊上可看數量；點圖例可隱藏某個分類",
                       160 + 40 * len(pivot)))

    # 3. 目前 vs 標準
    d = df.dropna(subset=["抽樣率", "標準抽樣率"])
    if len(d):
        top = max(d["抽樣率"].max(), d["標準抽樣率"].max()) * 1.1
        xs = np.linspace(0, top, 100)
        lo, hi = threshold_band(xs, cfg)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=np.r_[xs, xs[::-1]], y=np.r_[hi, lo[::-1]], fill="toself",
                                 fillcolor="#f0f0f0", line=dict(width=0), hoverinfo="skip",
                                 name="正常範圍（共用門檻）"))
        fig.add_trace(go.Scatter(x=xs, y=xs, mode="lines", line=dict(color=INK_2, dash="dash", width=1),
                                 hoverinfo="skip", name="目前 = 標準"))
        symbols = {"^": "triangle-up", "v": "triangle-down", "o": "circle", "D": "diamond"}
        groups = d.assign(g=d["分類"].map(lambda l: scatter_group(l, cfg)))
        for g, (color, marker) in scatter_styles(cfg).items():
            sub = groups[groups["g"] == g]
            if not len(sub):
                continue
            fig.add_trace(go.Scatter(
                x=jitter(sub["標準抽樣率"], top * 0.008), y=sub["抽樣率"], mode="markers",
                name=f"{g}（{len(sub)}）",
                marker=dict(color=color, symbol=symbols[marker], size=10, line=dict(color="white", width=1)),
                customdata=np.stack([sub["組合"], sub["分類"], sub["製程類別"], sub["標準抽樣率"],
                                     sub["差距"]], axis=1),
                hovertemplate=("<b>%{customdata[0]}</b><br>分類：%{customdata[1]}<br>"
                               "製程類別：%{customdata[2]}<br>目前：%{y:g}%　標準：%{customdata[3]:g}%<br>"
                               f"差距：%{{customdata[4]:+g}}{unit}<extra></extra>"),
            ))
        fig.update_xaxes(title="標準抽樣率（%）", range=[0, top])
        fig.update_yaxes(title="目前抽樣率（%）", range=[0, top])
        layout(fig, "3. 目前 vs 標準抽樣率",
               "虛線上方 = 過高，下方 = 過低；滑鼠移到點上可看是哪一組；點在水平方向略微錯開以免重疊", 660)
        fig.update_layout(legend=dict(orientation="h", yanchor="top", y=-0.12, xanchor="center", x=0.5),
                          margin=dict(b=90))
        figs.append(fig)

    # 4. 偏差最大的組合
    t = top_gaps(df, cfg)
    if len(t):
        fig = go.Figure(go.Bar(
            y=t["組合"], x=t["差距"], orientation="h",
            marker_color=[HIGH_COLOR if v > 0 else LOW_COLOR for v in t["差距"]],
            text=[f"{v:+g}" for v in t["差距"]], textposition="outside", cliponaxis=False,
            customdata=np.stack([t["分類"], t["抽樣率"], t["標準抽樣率"], t["製程類別"]], axis=1),
            hovertemplate=("<b>%{y}</b><br>%{customdata[0]}<br>製程類別：%{customdata[3]}<br>"
                           "目前 %{customdata[1]:g}% vs 標準 %{customdata[2]:g}%<br>"
                           f"差距 %{{x:+g}}{unit}<extra></extra>"),
        ))
        fig.update_xaxes(title=gap_axis_title(cfg))
        figs.append(layout(fig, f"4. 偏差最大的組合（過高、過低各取前 {TOP_N}）",
                           f"紅 = {cfg.high_label}，藍 = {cfg.low_label}", 140 + 26 * len(t)))

    # 5. 差距分布
    g = df["差距"].dropna()
    if len(g):
        edges = np.asarray(gap_bin_edges(g, cfg))
        fig = go.Figure()
        fig.add_vrect(x0=-cfg.low_th, x1=cfg.high_th, fillcolor="#f0f0f0", line_width=0, layer="below")
        for part, name, color in zip(*split_by_threshold(g, cfg)):
            counts_, _ = np.histogram(part, bins=edges)
            keep = counts_ > 0
            fig.add_trace(go.Bar(
                x=((edges[:-1] + edges[1:]) / 2)[keep], y=counts_[keep], width=np.diff(edges)[keep],
                name=f"{name}（{len(part)}）", marker=dict(color=color, line=dict(color="white", width=1)),
                customdata=np.stack([edges[:-1][keep], edges[1:][keep]], axis=1),
                hovertemplate=f"差距 %{{customdata[0]:g}} ~ %{{customdata[1]:g}}{unit}：%{{y}} 組<extra>{name}</extra>",
            ))
        fig.update_layout(barmode="stack", bargap=0)
        fig.update_xaxes(title=gap_axis_title(cfg))
        fig.update_yaxes(title="組數")
        figs.append(layout(fig, "5. 差距分布",
                           f"灰底 = 正常範圍（-{cfg.low_th:g} ~ +{cfg.high_th:g}，共用門檻；個別類別若有自訂門檻以該類別為準）",
                           440))

    # 組成一個 HTML 檔：plotly 程式碼只內嵌一次，離線也能開
    parts = []
    for i, f in enumerate(figs):
        parts.append(f.to_html(full_html=False, include_plotlyjs=(i == 0),
                               config={"displaylogo": False, "toImageButtonOptions": {"scale": 2}}))
    summary = "　".join(f"{l}：{counts[l]}" for l in labels)
    html = f"""<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<title>Sampling Rate 分類統計</title>
<style>
  body {{ font-family: {font_family}; color: {INK}; max-width: 1100px; margin: 24px auto; padding: 0 16px; }}
  h1 {{ font-size: 22px; margin-bottom: 4px; }}
  .sub {{ color: {INK_2}; font-size: 13px; margin-bottom: 24px; }}
  .chart {{ margin-bottom: 36px; }}
</style></head><body>
<h1>Sampling Rate 分類統計</h1>
<div class="sub">共 {len(df)} 組（{" + ".join(as_column_list(group_columns))}）｜{summary}<br>
滑鼠移到圖上可看詳細數值；可拖曳放大、雙擊還原；右上角相機圖示可存成圖片。</div>
{"".join(f'<div class="chart">{p}</div>' for p in parts)}
</body></html>"""
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path
