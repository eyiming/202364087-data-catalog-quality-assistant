# -*- coding: utf-8 -*-
"""生成离线资产目录与规范图表。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import base64
import json
from io import BytesIO
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ANALYSIS = ROOT / "02_分析"
V1 = ANALYSIS / "中间结果" / "v1"
V2 = ANALYSIS / "中间结果" / "v2"
APP = ROOT / "03_应用"
REPORT = ROOT / "04_报告"
DIMENSIONS = ["完整性", "唯一性", "有效性", "一致性", "参照完整性", "及时性"]
TABLE_NAMES = {"orders": "订单行表", "customers": "客户主表", "products": "商品主表", "refunds": "退款表"}


def read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def records(frame: pd.DataFrame) -> list[dict]:
    clean = frame.astype(object).where(pd.notna(frame), None)
    return clean.to_dict(orient="records")


def configure_chinese() -> None:
    plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Arial Unicode MS", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["figure.facecolor"] = "white"
    plt.rcParams["axes.facecolor"] = "white"


def save_figure(fig: plt.Figure, path: Path) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    buffer = BytesIO()
    fig.savefig(buffer, format="png", dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def build_charts() -> dict[str, str]:
    configure_chinese()
    v1_dimensions = read_csv(V1 / "质量分_维度.csv")
    v2_dimensions = read_csv(V2 / "质量分_维度.csv")
    v2_dimensions = v2_dimensions[v2_dimensions["table"] != "refunds"]
    v1_means = v1_dimensions.groupby("dimension")["score"].mean()
    v2_means = v2_dimensions.groupby("dimension")["score"].mean()
    x = np.arange(len(DIMENSIONS))
    fig, ax = plt.subplots(figsize=(10, 6))
    bars1 = ax.bar(x - 0.18, [v1_means.get(d, np.nan) for d in DIMENSIONS], 0.36, label="v1 三表", color="#7895b2")
    bars2 = ax.bar(x + 0.18, [v2_means.get(d, np.nan) for d in DIMENSIONS], 0.36, label="v2 三表可比", color="#176b5b")
    ax.set_title("质量维度得分对比（各表算术平均）", fontsize=18, fontweight="bold", pad=38)
    ax.set_ylabel("得分（0—100）")
    ax.set_xticks(x, DIMENSIONS)
    ax.set_ylim(0, 114)
    ax.grid(axis="y", alpha=0.2)
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(frameon=False, loc="upper center", ncol=2)
    ax.bar_label(bars1, fmt="%.1f", padding=3, fontsize=9)
    ax.bar_label(bars2, fmt="%.1f", padding=3, fontsize=9)
    fig.text(0.5, 0.01, "注：仅汇总该维度有适用规则的表；v1 与 v2 均限定订单、客户、商品三表。", ha="center", color="#5d6a73")
    fig.tight_layout(rect=[0, 0.04, 1, 1])
    dimension_uri = save_figure(fig, REPORT / "质量维度得分对比.png")

    v2_issues = read_csv(V2 / "质量问题明细.csv")
    v2_tables = read_csv(V2 / "质量分_按表.csv")
    order = ["orders", "customers", "products", "refunds"]
    counts = v2_issues.groupby("table").size()
    records_by_table = v2_tables.set_index("table")["records"]
    labels = [TABLE_NAMES[t] for t in order]
    x = np.arange(len(order))
    fig, ax1 = plt.subplots(figsize=(10, 6))
    bars = ax1.bar(x, [records_by_table[t] for t in order], width=0.54, color=["#176b5b", "#467c70", "#7895b2", "#c49a52"], label="记录数")
    ax1.set_title("v2 各表记录数与质量问题明细数", fontsize=18, fontweight="bold", pad=20)
    ax1.set_ylabel("记录数（行）")
    ax1.set_xticks(x, [f"{TABLE_NAMES[t]}\n{int(records_by_table[t]):,} 行" for t in order])
    ax1.grid(axis="y", alpha=0.2)
    ax1.spines[["top"]].set_visible(False)
    ax2 = ax1.twinx()
    line = ax2.plot(x, [int(counts.get(t, 0)) for t in order], color="#b3483d", marker="o", linewidth=2.5, markersize=8, label="问题明细数")[0]
    ax2.set_ylabel("问题明细数（条，可一行多问题）", color="#b3483d")
    ax2.tick_params(axis="y", labelcolor="#b3483d")
    ax2.spines[["top"]].set_visible(False)
    for index, table in enumerate(order):
        ax2.annotate(f"{int(counts.get(table, 0)):,}", (index, int(counts.get(table, 0))), xytext=(0, 11), textcoords="offset points", ha="center", color="#9d382f", fontweight="bold")
    ax1.legend([bars, line], ["记录数", "问题明细数"], frameon=False, loc="upper right")
    fig.text(0.5, 0.01, "注：问题数不是去重问题行数；一行可同时命中多条规则。", ha="center", color="#5d6a73")
    fig.tight_layout(rect=[0, 0.04, 1, 1])
    table_uri = save_figure(fig, REPORT / "各表记录数与问题数.png")
    return {"dimensionChart": dimension_uri, "tableChart": table_uri}


def load_data() -> dict:
    summaries = {
        "v1": json.loads((V1 / "质量分汇总.json").read_text(encoding="utf-8")),
        "v2": json.loads((V2 / "质量分汇总.json").read_text(encoding="utf-8")),
    }
    return {
        "student": {"name": "鄂一铭", "id": "202364087", "className": "23级大数据管理与应用3班"},
        "summaries": summaries,
        "dictionary": records(read_csv(ANALYSIS / "数据字典.csv")),
        "rules": {"v1": records(read_csv(ANALYSIS / "rules.csv")), "v2": records(read_csv(V2 / "rules_v2.csv"))},
        "issues": {"v1": records(read_csv(V1 / "质量问题明细.csv")), "v2": records(read_csv(V2 / "质量问题明细.csv"))},
        "scores": {
            "v1": records(read_csv(V1 / "质量分_按表.csv")),
            "v2": records(read_csv(V2 / "质量分_按表.csv")),
            "v2comparable": records(read_csv(V2 / "质量分_三表可比口径.csv")),
        },
        "dimensions": {"v1": records(read_csv(V1 / "质量分_维度.csv")), "v2": records(read_csv(V2 / "质量分_维度.csv"))},
        "lineage": records(read_csv(V2 / "血缘_v2.csv")),
        "nodes": records(read_csv(V2 / "血缘节点_v2.csv")),
        "differences": records(read_csv(V2 / "版本差异.csv")),
        "ruleDiff": records(read_csv(V2 / "规则差异_v1_v2.csv")),
        "scoreDiff": records(read_csv(V2 / "质量分差异_v1_v2.csv")),
        "overturned": records(read_csv(V2 / "被推翻或修订结论.csv")),
        "recommendations": records(read_csv(ANALYSIS / "整改影响测算.csv")),
        "reconciliation": records(read_csv(ROOT / "06_过程" / "对账表" / "S2_对账汇总.csv")),
        "channelMap": records(read_csv(V2 / "渠道映射对照.csv")),
    }


HTML = r'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>企业数据资产目录与质量巡检助手｜202364087 鄂一铭</title>
<style>
:root{--ink:#142a32;--muted:#66777d;--green:#176b5b;--green2:#e6f2ee;--paper:#f3f5f2;--card:#fff;--line:#dce4df;--red:#a54038;--amber:#9a6a24;--blue:#496f8c;--shadow:0 12px 34px rgba(22,48,43,.07)}
*{box-sizing:border-box}body{margin:0;background:var(--paper);color:var(--ink);font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;font-size:14px}button,input,select{font:inherit}button{cursor:pointer}.shell{display:grid;grid-template-columns:236px 1fr;min-height:100vh}.side{position:sticky;top:0;height:100vh;background:#102f2b;color:#e9f3ef;padding:30px 20px;display:flex;flex-direction:column}.brand{display:flex;gap:12px;align-items:center;padding:0 8px 28px;border-bottom:1px solid #31504b}.mark{width:42px;height:42px;border:1px solid #72a396;border-radius:12px;display:grid;place-items:center;font-family:Georgia,serif;font-size:23px}.brand strong{display:block;font-size:16px}.brand small{color:#a9c1b9}.nav{padding-top:24px;display:grid;gap:7px}.nav button{border:0;background:transparent;color:#bad0c9;text-align:left;padding:13px 15px;border-radius:9px;display:flex;align-items:center;gap:12px}.nav button:hover,.nav button.active{background:#245248;color:white}.nav button.active{box-shadow:inset 3px 0 #8ec4ae}.nav svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7}.sidefoot{margin-top:auto;border-top:1px solid #31504b;padding:20px 8px 0;color:#a9c1b9;line-height:1.8;font-size:12px}.main{min-width:0}.top{height:78px;background:rgba(255,255,255,.9);border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;padding:0 34px;position:sticky;top:0;z-index:20;backdrop-filter:blur(12px)}.crumb{color:var(--muted)}.crumb b{color:var(--ink)}.topactions{display:flex;align-items:center;gap:12px}.version{display:flex;background:#e9eeeb;padding:3px;border-radius:8px}.version button{border:0;background:transparent;padding:7px 15px;border-radius:6px;color:var(--muted)}.version button.active{background:white;color:var(--green);box-shadow:0 1px 5px #ccd5d0;font-weight:700}.badge{padding:7px 11px;border:1px solid var(--line);border-radius:7px;color:var(--muted);font-size:12px}.content{padding:32px 34px 54px;max-width:1500px;margin:auto}.view{display:none}.view.active{display:block;animation:fade .2s ease}@keyframes fade{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}.hero{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:24px}.eyebrow{font-size:12px;color:var(--green);font-weight:700;letter-spacing:2px;text-transform:uppercase;margin-bottom:8px}.hero h1{font-size:28px;margin:0 0 9px;letter-spacing:-.5px}.hero p{margin:0;color:var(--muted);line-height:1.7}.note{background:#fff8e9;border:1px solid #ead6ad;color:#76531e;border-radius:10px;padding:12px 16px;line-height:1.65;margin-bottom:20px}.grid4{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}.metric{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:21px;box-shadow:var(--shadow)}.metric .label{color:var(--muted);font-size:13px}.metric .value{font-family:Georgia,"Microsoft YaHei",serif;font-size:32px;font-weight:700;margin:10px 0 5px;color:var(--green)}.metric .sub{font-size:12px;color:var(--muted);line-height:1.5}.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;margin-top:20px;box-shadow:var(--shadow);overflow:hidden}.panelhead{padding:19px 22px;border-bottom:1px solid var(--line);display:flex;align-items:center;justify-content:space-between;gap:14px}.panelhead h2{font-size:16px;margin:0}.panelhead p{margin:5px 0 0;color:var(--muted);font-size:12px}.panelbody{padding:22px}.twocol{display:grid;grid-template-columns:1.25fr .75fr;gap:20px}.chart{width:100%;display:block}.filters{display:flex;gap:10px;flex-wrap:wrap;padding:16px 20px;background:#fafbf9;border-bottom:1px solid var(--line)}.filters input,.filters select,.search{border:1px solid #ccd8d2;background:white;border-radius:8px;padding:10px 12px;color:var(--ink);outline:none;min-width:150px}.filters input{flex:1;min-width:220px}.filters input:focus,.filters select:focus{border-color:var(--green);box-shadow:0 0 0 3px var(--green2)}.btn{border:1px solid var(--line);background:white;padding:9px 14px;border-radius:8px;color:var(--ink)}.btn.primary{background:var(--green);color:white;border-color:var(--green)}.btn:hover{filter:brightness(.97)}.tablewrap{overflow:auto}table{width:100%;border-collapse:collapse;font-size:13px}th{text-align:left;background:#f5f8f5;color:#596b70;font-weight:600;padding:12px 15px;border-bottom:1px solid var(--line);white-space:nowrap}td{padding:12px 15px;border-bottom:1px solid #edf1ee;vertical-align:top;line-height:1.55}tbody tr:hover{background:#f7faf8}.clickable{cursor:pointer}.tag{display:inline-block;border-radius:5px;padding:3px 8px;background:#edf3f0;color:#3f655b;font-size:12px;white-space:nowrap}.tag.high{background:#fbeae7;color:var(--red)}.tag.medium{background:#fff3dd;color:var(--amber)}.tag.v2{background:#e9eef7;color:#496785}.score{font-weight:700;color:var(--green)}.muted{color:var(--muted)}.small{font-size:12px}.tablefoot{padding:12px 18px;color:var(--muted);font-size:12px;display:flex;justify-content:space-between;align-items:center}.pager{display:flex;gap:7px}.empty{text-align:center;padding:44px;color:var(--muted)}.drawerback{position:fixed;inset:0;background:rgba(8,30,26,.35);z-index:40;display:none}.drawerback.open{display:block}.drawer{position:absolute;right:0;top:0;height:100%;width:min(520px,92vw);background:white;padding:28px;overflow:auto;box-shadow:-20px 0 50px rgba(0,0,0,.15)}.drawer h2{margin:6px 0 20px}.close{float:right;border:0;background:#eef2ef;border-radius:50%;width:34px;height:34px}.details{display:grid;grid-template-columns:110px 1fr;gap:0;border-top:1px solid var(--line)}.details dt,.details dd{padding:12px 4px;border-bottom:1px solid var(--line);margin:0;line-height:1.6;word-break:break-word}.details dt{color:var(--muted)}.lineagesvg{width:100%;min-height:420px;background:#f7faf7;border-radius:10px}.lineagesvg .edge{stroke:#87a298;stroke-width:2;fill:none;marker-end:url(#arrow)}.lineagesvg .node{fill:white;stroke:#79a395;stroke-width:1.5;cursor:pointer}.lineagesvg .node:hover{fill:#e6f2ee}.lineagesvg text{pointer-events:none}.edgecard{border-left:3px solid var(--green);background:#f5f8f5;padding:12px 14px;margin:9px 0;line-height:1.65}.recs{display:grid;gap:12px}.rec{border:1px solid var(--line);border-radius:9px;padding:16px}.rec h3{margin:0 0 8px;font-size:15px}.recgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin-top:12px}.recgrid div{background:#f5f8f5;padding:10px;border-radius:6px}.recgrid b{display:block;color:var(--green);font-size:17px;margin-top:4px}.foot{text-align:center;color:var(--muted);font-size:12px;margin-top:28px}.mobiletoggle{display:none}
@media(max-width:1050px){.grid4{grid-template-columns:repeat(2,1fr)}.twocol{grid-template-columns:1fr}.shell{grid-template-columns:200px 1fr}.content{padding:24px}.top{padding:0 24px}.recgrid{grid-template-columns:repeat(2,1fr)}}
@media(max-width:720px){.shell{display:block}.side{position:fixed;z-index:50;width:236px;transform:translateX(-100%);transition:.2s}.side.open{transform:none}.mobiletoggle{display:block;border:0;background:transparent;font-size:21px}.top{height:66px;padding:0 15px}.badge{display:none}.content{padding:20px 14px}.hero{align-items:flex-start;flex-direction:column}.hero h1{font-size:23px}.grid4{grid-template-columns:1fr 1fr;gap:10px}.metric{padding:15px}.metric .value{font-size:25px}.panelbody{padding:14px}.filters{padding:12px}.filters select,.filters input{min-width:100%;width:100%}.recgrid{grid-template-columns:1fr 1fr}}
@media print{.side,.top,.filters,.tablefoot,.drawerback{display:none!important}.shell{display:block}.content{padding:0}.view{display:block!important}.panel{break-inside:avoid;box-shadow:none}.hero{margin-top:20px}}
</style>
</head>
<body>
<div class="shell">
<aside class="side" id="side"><div class="brand"><div class="mark">D</div><div><strong>数据资产工作台</strong><small>QUALITY ATLAS · v2</small></div></div>
<nav class="nav" aria-label="主导航">
<button class="active" data-view="overview"><svg viewBox="0 0 24 24"><path d="M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z"/></svg>总览</button>
<button data-view="dictionary"><svg viewBox="0 0 24 24"><path d="M5 3h12a2 2 0 0 1 2 2v16H7a2 2 0 0 1-2-2zM5 17h14M9 7h6M9 11h6"/></svg>资产目录与字典</button>
<button data-view="rules"><svg viewBox="0 0 24 24"><path d="M9 5l-6 7 6 7M15 5l6 7-6 7M13 3l-2 18"/></svg>质量规则</button>
<button data-view="issues"><svg viewBox="0 0 24 24"><path d="M12 3L2 21h20zM12 9v5M12 17v1"/></svg>问题定位</button>
<button data-view="lineage"><svg viewBox="0 0 24 24"><circle cx="5" cy="6" r="2"/><circle cx="19" cy="6" r="2"/><circle cx="12" cy="18" r="2"/><path d="M7 6h10M6 8l5 8M18 8l-5 8"/></svg>v2 数据血缘</button>
<button data-view="diff"><svg viewBox="0 0 24 24"><path d="M4 7h13M14 4l3 3-3 3M20 17H7M10 14l-3 3 3 3"/></svg>版本差异与整改</button>
</nav><div class="sidefoot">期末大作业 · 题目 A<br>202364087　鄂一铭<br>23级大数据管理与应用3班<br><br>本地离线运行 · 无外部接口</div></aside>
<main class="main"><header class="top"><div style="display:flex;align-items:center;gap:12px"><button class="mobiletoggle" id="mobiletoggle" aria-label="打开导航">☰</button><div class="crumb">数据资产 / <b id="crumb">总览</b></div></div><div class="topactions"><div class="version" aria-label="版本切换"><button class="active" data-version="v2">v2 变更后</button><button data-version="v1">v1 基线</button></div><span class="badge">结果冻结 · 可复现</span></div></header>
<div class="content">
<section class="view active" id="overview"><div class="hero"><div><div class="eyebrow">Enterprise Data Quality</div><h1>企业数据资产目录与质量巡检助手</h1><p>从人工黄金样本到自动规则，再到业务变更响应的完整证据链。</p></div><button class="btn" onclick="window.print()">打印当前成果</button></div>
<div class="note">质量分是本项目“受影响行占比”口径下的相对巡检指标，不等于业务绩效。S1 的 240 项判定为 AI 辅助初判，仍待学生逐项确认；样本结果不可外推为教师复核承诺。</div>
<div class="grid4" id="metrics"></div>
<div class="twocol"><div class="panel"><div class="panelhead"><div><h2>六维质量得分</h2><p>切换右上角版本可比较基线与变更后结果</p></div><span class="tag">200 dpi</span></div><div class="panelbody"><img class="chart" id="dimensionChart" alt="质量维度得分对比图"></div></div>
<div class="panel"><div class="panelhead"><div><h2>本次巡检边界</h2><p>每个数字均可追溯到结果文件</p></div></div><div class="panelbody" id="boundary"></div></div></div>
<div class="panel"><div class="panelhead"><div><h2>分表质量得分</h2><p>总分采用各表算术平均，避免大表支配结果</p></div><button class="btn" data-goto="issues">查看问题明细</button></div><div class="tablewrap"><table><thead><tr><th>数据表</th><th>记录数</th><th>质量分</th><th>适用维度权重和</th><th>版本口径</th></tr></thead><tbody id="scoreRows"></tbody></table></div></div>
<div class="panel"><div class="panelhead"><div><h2>人工—机器对账</h2><p>40 个订单源行 × 六类问题，共 240 个判断单元</p></div><span class="tag high">学生已确认人工基准</span></div><div class="tablewrap"><table><thead><tr><th>问题类型</th><th>TP</th><th>FN</th><th>FP</th><th>TN</th><th>样本检出率</th></tr></thead><tbody id="reconRows"></tbody></table></div></div>
</section>
<section class="view" id="dictionary"><div class="hero"><div><div class="eyebrow">Asset Catalog</div><h1>资产目录与数据字典</h1><p>按主题域、数据表或任意字段关键词检索；点击一行查看 14 项字段属性。</p></div><span class="badge">v1 模板 31 字段 · 完整 39 字段</span></div>
<div class="panel"><div class="filters"><input id="dictSearch" type="search" placeholder="搜索表名、字段名、业务含义、来源系统…" aria-label="搜索数据字典"><select id="dictDomain"><option value="">全部主题域</option></select><select id="dictTable"><option value="">全部数据表</option></select><button class="btn" id="dictReset">重置</button></div><div class="tablewrap"><table><thead><tr><th>主题域</th><th>数据表</th><th>字段名</th><th>业务含义</th><th>类型</th><th>必填</th><th>来源系统</th><th>敏感级别</th></tr></thead><tbody id="dictRows"></tbody></table></div><div class="tablefoot"><span id="dictCount"></span><span>点击字段行查看判断依据与确认状态</span></div></div></section>
<section class="view" id="rules"><div class="hero"><div><div class="eyebrow">Quality Rules</div><h1>原子质量规则</h1><p>规则覆盖完整性、唯一性、有效性、一致性、参照完整性与及时性。</p></div><span class="badge" id="ruleVersionBadge"></span></div>
<div class="panel"><div class="filters"><input id="ruleSearch" type="search" placeholder="搜索规则编号、名称、字段或条件…"><select id="ruleDimension"><option value="">全部维度</option></select><select id="ruleTable"><option value="">全部数据表</option></select><button class="btn" id="ruleReset">重置</button></div><div class="tablewrap"><table><thead><tr><th>规则</th><th>质量维度</th><th>数据表 / 字段</th><th>判定条件</th><th>严重度</th><th>引入版本</th></tr></thead><tbody id="ruleRows"></tbody></table></div><div class="tablefoot"><span id="ruleCount"></span><span>点击规则可下钻至命中问题</span></div></div></section>
<section class="view" id="issues"><div class="hero"><div><div class="eyebrow">Traceable Issues</div><h1>质量问题定位</h1><p>每个问题保留源 CSV 物理行号、组合主键、原值、期望值和证据。</p></div><span class="badge" id="issueVersionBadge"></span></div>
<div class="panel"><div class="filters"><input id="issueSearch" type="search" placeholder="输入源行号、订单主键、原值或证据…"><select id="issueRule"><option value="">全部规则</option></select><select id="issueDimension"><option value="">全部维度</option></select><select id="issueTable"><option value="">全部数据表</option></select><button class="btn" id="issueReset">重置</button></div><div class="tablewrap"><table><thead><tr><th>问题编号 / 规则</th><th>数据表 / 维度</th><th>源行号 / 主键</th><th>字段与原值</th><th>判定证据</th><th>严重度</th></tr></thead><tbody id="issueRows"></tbody></table></div><div class="tablefoot"><span id="issueCount"></span><div class="pager"><button class="btn" id="prevPage">上一页</button><button class="btn" id="nextPage">下一页</button></div></div></div></section>
<section class="view" id="lineage"><div class="hero"><div><div class="eyebrow">Data Lineage · v2</div><h1>数据血缘与关联关系</h1><p>展示 v2 表级血缘；点击节点查看记录数、字段数和来源系统。</p></div><span class="tag v2">仅 v2 可用</span></div>
<div class="twocol"><div class="panel"><div class="panelhead"><div><h2>血缘关系图</h2><p>箭头从引用方指向被引用方；映射关系单独标注</p></div></div><div class="panelbody"><svg class="lineagesvg" id="lineageSvg" viewBox="0 0 1000 500" role="img" aria-label="v2 数据血缘关系图"></svg></div></div><div class="panel"><div class="panelhead"><div><h2>节点详情</h2><p id="nodeHint">点击左侧节点</p></div></div><div class="panelbody" id="nodeDetail"><div class="empty">选择一个数据表节点</div></div></div></div>
<div class="panel"><div class="panelhead"><div><h2>关系证据</h2><p>关系基数由实际数据验证，不凭字段名猜测</p></div></div><div class="panelbody" id="edgeList"></div></div>
<div class="panel"><div class="panelhead"><div><h2>渠道映射对照</h2><p>7 种旧值映射为 4 种标准值，订单行数守恒</p></div></div><div class="tablewrap"><table><thead><tr><th>旧值</th><th>标准值</th><th>映射前行数</th><th>标准值映射后总行数</th></tr></thead><tbody id="channelRows"></tbody></table></div></div></section>
<section class="view" id="diff"><div class="hero"><div><div class="eyebrow">Change Response</div><h1>v1 / v2 版本差异与整改</h1><p>冻结 v1 后引入退款、客户新字段和渠道映射，保留被推翻结论。</p></div><span class="badge">S1 → S2 → S3</span></div>
<div class="panel"><div class="panelhead"><div><h2>资产与规则变化</h2><p>变化量由 v2 减 v1 计算</p></div></div><div class="tablewrap"><table><thead><tr><th>指标</th><th>v1</th><th>v2</th><th>变化</th><th>解释</th></tr></thead><tbody id="diffRows"></tbody></table></div></div>
<div class="twocol"><div class="panel"><div class="panelhead"><div><h2>同口径质量分变化</h2><p>仅比较订单、客户、商品三表</p></div></div><div class="tablewrap"><table><thead><tr><th>数据表</th><th>v1</th><th>v2</th><th>变化</th></tr></thead><tbody id="scoreDiffRows"></tbody></table></div></div><div class="panel"><div class="panelhead"><div><h2>v2 记录与问题规模</h2><p>问题数允许一行重复命中</p></div></div><div class="panelbody"><img class="chart" id="tableChart" alt="各表记录数与问题数对比图"></div></div></div>
<div class="panel"><div class="panelhead"><div><h2>被推翻或修订的历史结论</h2><p>变更不是简单追加字段，也需修正旧认知</p></div></div><div class="tablewrap"><table><thead><tr><th>编号</th><th>历史结论</th><th>v2 结论</th><th>修订原因</th></tr></thead><tbody id="overturnedRows"></tbody></table></div></div>
<div class="panel"><div class="panelhead"><div><h2>量化整改建议</h2><p>提升值为情景估算，不代表实际收益；修复后必须重跑验证</p></div></div><div class="panelbody"><div class="recs" id="recommendations"></div></div></div></section>
<div class="foot">202364087 鄂一铭 · 企业数据资产目录与质量巡检助手 · 所有数据来自本地冻结结果</div>
</div></main></div>
<div class="drawerback" id="drawerback"><aside class="drawer" role="dialog" aria-modal="true" aria-label="详情"><button class="close" id="drawerClose" aria-label="关闭">×</button><div class="eyebrow" id="drawerEyebrow">DETAIL</div><h2 id="drawerTitle"></h2><div id="drawerBody"></div></aside></div>
<script id="embedded-data" type="application/json">__DATA__</script>
<script>
const DATA=JSON.parse(document.getElementById('embedded-data').textContent);
const CHARTS=__CHARTS__;
const NAMES={orders:'订单行表',customers:'客户主表',products:'商品主表',refunds:'退款表'};
const VIEW_NAMES={overview:'总览',dictionary:'资产目录与字典',rules:'质量规则',issues:'问题定位',lineage:'v2 数据血缘',diff:'版本差异与整改'};
let version='v2',issuePage=1,filteredIssues=[];
const $=id=>document.getElementById(id);
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=(value,digits=2)=>Number(value).toLocaleString('zh-CN',{maximumFractionDigits:digits});
const unique=(rows,key)=>[...new Set(rows.map(row=>row[key]).filter(Boolean))];
function fillSelect(id,values){const el=$(id),first=el.options[0].outerHTML;el.innerHTML=first+values.map(v=>`<option value="${esc(v)}">${esc(v)}</option>`).join('')}
function switchView(id){document.querySelectorAll('.view').forEach(el=>el.classList.toggle('active',el.id===id));document.querySelectorAll('.nav button').forEach(el=>el.classList.toggle('active',el.dataset.view===id));$('crumb').textContent=VIEW_NAMES[id];$('side').classList.remove('open');if(id==='lineage'&&version!=='v2')setVersion('v2');window.scrollTo({top:0,behavior:'smooth'})}
document.querySelectorAll('.nav button').forEach(btn=>btn.addEventListener('click',()=>switchView(btn.dataset.view)));
document.querySelectorAll('[data-goto]').forEach(btn=>btn.addEventListener('click',()=>switchView(btn.dataset.goto)));
$('mobiletoggle').onclick=()=>$('side').classList.toggle('open');
function setVersion(next,refresh=true){version=next;document.querySelectorAll('[data-version]').forEach(btn=>btn.classList.toggle('active',btn.dataset.version===next));issuePage=1;if(refresh){renderOverview();renderRules();renderIssueOptions();renderIssues()}}
document.querySelectorAll('[data-version]').forEach(btn=>btn.onclick=()=>setVersion(btn.dataset.version));
function summaryFor(v){const s=DATA.summaries[v];return v==='v1'?{overall:s.overall_score,tables:s.table_scores,min:s.sensitivity_min,max:s.sensitivity_max}:{overall:s.overall_score_comparable3,tables:s.table_scores_comparable3,min:null,max:null}}
function renderOverview(){const s=summaryFor(version),issues=DATA.issues[version],tables=version==='v1'?DATA.scores.v1:DATA.scores.v2comparable;const ruleCount=DATA.rules[version].length,fieldCount=version==='v1'?31:39,tableCount=version==='v1'?3:4;
$('metrics').innerHTML=[['三表可比质量总分',fmt(s.overall),version==='v1'?'v1 三表基线':'v2 订单/客户/商品；四表分 '+fmt(DATA.summaries.v2.overall_score_full4)],['资产规模',`${tableCount} 表 / ${fieldCount} 字段`,version==='v1'?'初始资产目录':'新增退款与客户字段'],['原子规则',`${ruleCount} 条`,version==='v1'?'覆盖六类质量维度':'新增 13 条退款及客户规则'],['问题明细',issues.length.toLocaleString('zh-CN')+' 条','一行可命中多规则；不等同去重问题行']].map(m=>`<div class="metric"><div class="label">${m[0]}</div><div class="value">${m[1]}</div><div class="sub">${m[2]}</div></div>`).join('');
$('boundary').innerHTML=`<dl class="details"><dt>当前版本</dt><dd>${version==='v1'?'S2 冻结基线':'S3 变更后结果'}</dd><dt>计分方法</dt><dd>100 × (1 − 维度去重问题行 / 表记录数)，表内适用维度等权，三表再算术平均。</dd><dt>敏感性</dt><dd>${version==='v1'?`总分区间 ${fmt(s.min)}—${fmt(s.max)}（每维权重 ±10 个百分点，其余等比归一）`:`v2 四表敏感性区间 ${fmt(DATA.summaries.v2.sensitivity_min_full4)}—${fmt(DATA.summaries.v2.sensitivity_max_full4)}`}</dd><dt>变更提醒</dt><dd>${version==='v1'?'基线不含退款表、客户新字段和正式渠道映射。':'渠道非标准命中归零是官方映射后的口径统一，不能解释为源录入问题已消失。'}</dd></dl>`;
$('scoreRows').innerHTML=tables.map(r=>`<tr><td><b>${NAMES[r.table]}</b><br><span class="muted small">${r.table}</span></td><td>${Number(r.records).toLocaleString('zh-CN')}</td><td class="score">${fmt(r.score,4)}</td><td>${fmt(r.weight_sum,4)}</td><td>${version==='v1'?'v1 三表':'v2 三表可比'}</td></tr>`).join('');
$('reconRows').innerHTML=DATA.reconciliation.map(r=>`<tr><td>${esc(r['问题类型'])}</td><td>${r.TP}</td><td>${r.FN}</td><td>${r.FP}</td><td>${r.TN}</td><td>${r['检出率']==null?'不适用':(Number(r['检出率'])*100).toFixed(1)+'%'}</td></tr>`).join('')}
function renderDictionary(){const q=$('dictSearch').value.trim().toLowerCase(),domain=$('dictDomain').value,table=$('dictTable').value;const rows=DATA.dictionary.filter(r=>(!q||Object.values(r).join(' ').toLowerCase().includes(q))&&(!domain||r['主题域']===domain)&&(!table||r['表名']===table));$('dictRows').innerHTML=rows.length?rows.map((r,i)=>`<tr class="clickable" data-dict="${DATA.dictionary.indexOf(r)}"><td><span class="tag">${esc(r['主题域'])}</span></td><td>${esc(r['表名'])}</td><td><b>${esc(r['字段名'])}</b></td><td>${esc(r['业务含义'])}</td><td>${esc(r['数据类型'])}</td><td>${esc(r['是否必填'])}</td><td>${esc(r['来源系统'])}</td><td>${esc(r['敏感级别'])}</td></tr>`).join(''):'<tr><td colspan="8" class="empty">没有匹配字段，请调整筛选条件。</td></tr>';$('dictCount').textContent=`显示 ${rows.length} / ${DATA.dictionary.length} 个字段`;document.querySelectorAll('[data-dict]').forEach(el=>el.onclick=()=>showDictionary(DATA.dictionary[Number(el.dataset.dict)]))}
function showDrawer(title,row,eyebrow='DETAIL'){$('drawerTitle').textContent=title;$('drawerEyebrow').textContent=eyebrow;$('drawerBody').innerHTML='<dl class="details">'+Object.entries(row).map(([k,v])=>`<dt>${esc(k)}</dt><dd>${esc(v??'—')}</dd>`).join('')+'</dl>';$('drawerback').classList.add('open')}
function showDictionary(row){showDrawer(`${row['表名']}.${row['字段名']}`,row,'FIELD DICTIONARY')}
$('drawerClose').onclick=()=>$('drawerback').classList.remove('open');$('drawerback').onclick=e=>{if(e.target===$('drawerback'))$('drawerback').classList.remove('open')};document.addEventListener('keydown',e=>{if(e.key==='Escape')$('drawerback').classList.remove('open')});
function renderRules(){const q=$('ruleSearch').value.trim().toLowerCase(),dim=$('ruleDimension').value,table=$('ruleTable').value,rows=DATA.rules[version].filter(r=>(!q||Object.values(r).join(' ').toLowerCase().includes(q))&&(!dim||r.dimension===dim)&&(!table||r.table===table));$('ruleRows').innerHTML=rows.length?rows.map(r=>`<tr class="clickable" data-rule="${esc(r.rule_id)}"><td><b>${esc(r.rule_id)}</b><br>${esc(r.rule_name)}</td><td><span class="tag">${esc(r.dimension)}</span></td><td>${esc(r.table)}<br><span class="muted small">${esc(r.field)}</span></td><td>${esc(r.condition)}<br><span class="muted small">${esc(r.rationale)}</span></td><td><span class="tag ${r.severity==='高'?'high':r.severity==='中'?'medium':''}">${esc(r.severity)}</span></td><td>${esc(r.introduced_version||'v1')}</td></tr>`).join(''):'<tr><td colspan="6" class="empty">没有匹配规则。</td></tr>';$('ruleCount').textContent=`显示 ${rows.length} / ${DATA.rules[version].length} 条规则`;$('ruleVersionBadge').textContent=`${version} · ${DATA.rules[version].length} 条规则`;document.querySelectorAll('[data-rule]').forEach(el=>el.onclick=()=>{setVersion(version);switchView('issues');$('issueRule').value=el.dataset.rule;renderIssues()})}
function renderIssueOptions(){const selected=$('issueRule').value;fillSelect('issueRule',DATA.rules[version].map(r=>r.rule_id));if(DATA.rules[version].some(r=>r.rule_id===selected))$('issueRule').value=selected}
function renderIssues(){const q=$('issueSearch').value.trim().toLowerCase(),rule=$('issueRule').value,dim=$('issueDimension').value,table=$('issueTable').value;filteredIssues=DATA.issues[version].filter(r=>(!q||Object.values(r).join(' ').toLowerCase().includes(q))&&(!rule||r.rule_id===rule)&&(!dim||r.dimension===dim)&&(!table||r.table===table));const pages=Math.max(1,Math.ceil(filteredIssues.length/100));issuePage=Math.min(Math.max(1,issuePage),pages);const rows=filteredIssues.slice((issuePage-1)*100,issuePage*100);$('issueRows').innerHTML=rows.length?rows.map(r=>`<tr class="clickable" data-issue="${esc(r.issue_id)}"><td><b>${esc(r.issue_id)}</b><br><span class="tag">${esc(r.rule_id)}</span></td><td>${esc(r.table)}<br><span class="muted small">${esc(r.dimension)}</span></td><td>CSV 第 <b>${esc(r.source_row)}</b> 行<br><span class="small">${esc(r.primary_key)}</span></td><td>${esc(r.field)}<br><span class="tag high">${esc(r.original_value||'(空值)')}</span></td><td>${esc(r.evidence)}<br><span class="muted small">期望：${esc(r.expected)}</span></td><td>${esc(r.severity)}</td></tr>`).join(''):'<tr><td colspan="6" class="empty">没有匹配问题。</td></tr>';$('issueCount').textContent=`筛选命中 ${filteredIssues.length.toLocaleString('zh-CN')} 条，第 ${issuePage} / ${pages} 页（每页 100 条）`;$('issueVersionBadge').textContent=`${version} · ${DATA.issues[version].length.toLocaleString('zh-CN')} 条问题`;$('prevPage').disabled=issuePage<=1;$('nextPage').disabled=issuePage>=pages;document.querySelectorAll('[data-issue]').forEach(el=>el.onclick=()=>{const r=DATA.issues[version].find(x=>String(x.issue_id)===el.dataset.issue);showDrawer(r.issue_id,r,'ISSUE EVIDENCE')})}
function renderLineage(){const pos={customers:[70,60,220,105],products:[70,335,220,105],orders:[390,198,220,105],refunds:[710,60,220,105],channel_map:[710,335,220,105]};const edges=[['orders','customers','M390 225 C340 225 340 112 290 112','客户 N:1'],['orders','products','M390 278 C340 278 340 388 290 388','商品 N:1'],['refunds','orders','M710 112 C660 112 660 225 610 225','退款 N:1'],['channel_map','orders','M710 388 C650 388 660 278 610 278','渠道 1:N']];let svg=`<defs><marker id="arrow" markerWidth="10" markerHeight="10" refX="8" refY="3" orient="auto"><path d="M0,0 L0,6 L9,3 z" fill="#87a298"/></marker></defs>`;edges.forEach(([, ,path,label],i)=>{svg+=`<path class="edge" d="${path}"/>`;const labels=[[338,160],[338,342],[663,160],[663,342]][i];svg+=`<text x="${labels[0]}" y="${labels[1]}" text-anchor="middle" fill="#647c74" font-size="13">${label}</text>`});Object.entries(pos).forEach(([id,p])=>{const n=DATA.nodes.find(x=>x.node===id);svg+=`<g data-node="${id}"><rect class="node" x="${p[0]}" y="${p[1]}" width="${p[2]}" height="${p[3]}" rx="13"/><text x="${p[0]+18}" y="${p[1]+32}" font-size="16" font-weight="700" fill="#173d35">${esc(n.label)}</text><text x="${p[0]+18}" y="${p[1]+57}" font-size="13" fill="#607a72">${id} · ${n.field_count} 字段</text><text x="${p[0]+18}" y="${p[1]+81}" font-size="12" fill="#8a9b95">${Number(n.record_count).toLocaleString('zh-CN')} 行</text></g>`});$('lineageSvg').innerHTML=svg;document.querySelectorAll('[data-node]').forEach(el=>el.onclick=()=>{const n=DATA.nodes.find(x=>x.node===el.dataset.node);$('nodeHint').textContent=`已选择 ${n.node}`;$('nodeDetail').innerHTML=`<dl class="details"><dt>节点</dt><dd><b>${esc(n.label)}</b><br>${esc(n.node)}</dd><dt>字段数</dt><dd>${n.field_count}</dd><dt>记录数</dt><dd>${Number(n.record_count).toLocaleString('zh-CN')}</dd><dt>来源系统</dt><dd>${esc(n.source)}</dd><dt>相关字段</dt><dd>${DATA.dictionary.filter(d=>d['表名']===n.node).map(d=>esc(d['字段名'])).join('、')||'映射字段：旧值、新值'}</dd></dl>`});$('edgeList').innerHTML=DATA.lineage.map(e=>`<div class="edgecard"><b>${esc(e.source)} → ${esc(e.target)}</b> <span class="tag">${esc(e.cardinality)}</span><br><span class="muted">${esc(e.evidence)}</span></div>`).join('');$('channelRows').innerHTML=DATA.channelMap.map(r=>`<tr><td><code>${esc(r['旧值'])}</code></td><td><span class="tag">${esc(r['新值'])}</span></td><td>${r['映射前行数']}</td><td>${r['新值映射后总行数']}</td></tr>`).join('')}
function renderDiff(){$('diffRows').innerHTML=DATA.differences.map(r=>`<tr><td><b>${esc(r['指标'])}</b></td><td>${fmt(r.v1,0)}</td><td>${fmt(r.v2,0)}</td><td class="score">${Number(r['变化'])>0?'+':''}${fmt(r['变化'],0)}</td><td>${esc(r['说明'])}</td></tr>`).join('');$('scoreDiffRows').innerHTML=DATA.scoreDiff.map(r=>`<tr><td>${NAMES[r.table]}</td><td>${fmt(r.score_v1,4)}</td><td>${fmt(r.score_v2,4)}</td><td class="score">${Number(r.score_change)>0?'+':''}${fmt(r.score_change,4)}</td></tr>`).join('');$('overturnedRows').innerHTML=DATA.overturned.map(r=>`<tr><td>${esc(r['编号'])}</td><td>${esc(r['历史结论'])}</td><td>${esc(r['v2结论'])}</td><td>${esc(r['推翻/修订原因'])}</td></tr>`).join('');$('recommendations').innerHTML=DATA.recommendations.map(r=>`<article class="rec"><h3>${esc(r['整改项'])}</h3><div class="muted">涉及 ${esc(r['涉及规则'])} · 责任方：${esc(r['责任方'])}</div><div class="recgrid"><div>跨表去重问题行<b>${Number(r['影响问题行数（跨表去重后求和）']).toLocaleString('zh-CN')}</b></div><div>修复完成率假设<b>${Math.round(Number(r['修复完成率假设'])*100)}%</b></div><div>预计总分提升<b>+${fmt(r['预计总分提升'],4)}</b></div><div>预计工作量<b>${fmt(r['预计工作量人日'],1)} 人日</b></div></div><p class="small muted">${esc(r['估算口径'])}<br>验证：${esc(r['验证方式'])}</p></article>`).join('')}
function init(){fillSelect('dictDomain',unique(DATA.dictionary,'主题域'));fillSelect('dictTable',unique(DATA.dictionary,'表名'));fillSelect('ruleDimension',DIMENSIONS_SAFE());fillSelect('ruleTable',unique(DATA.rules.v2,'table'));fillSelect('issueDimension',DIMENSIONS_SAFE());fillSelect('issueTable',['orders','customers','products','refunds']);renderIssueOptions();$('dimensionChart').src='data:image/png;base64,'+CHARTS.dimensionChart;$('tableChart').src='data:image/png;base64,'+CHARTS.tableChart;renderOverview();renderDictionary();renderRules();renderIssues();renderLineage();renderDiff()}
function DIMENSIONS_SAFE(){return ['完整性','唯一性','有效性','一致性','参照完整性','及时性']}
[['dictSearch','input',renderDictionary],['dictDomain','change',renderDictionary],['dictTable','change',renderDictionary],['ruleSearch','input',renderRules],['ruleDimension','change',renderRules],['ruleTable','change',renderRules],['issueSearch','input',()=>{issuePage=1;renderIssues()}],['issueRule','change',()=>{issuePage=1;renderIssues()}],['issueDimension','change',()=>{issuePage=1;renderIssues()}],['issueTable','change',()=>{issuePage=1;renderIssues()}]].forEach(([id,event,fn])=>$(id).addEventListener(event,fn));
$('dictReset').onclick=()=>{['dictSearch','dictDomain','dictTable'].forEach(id=>$(id).value='');renderDictionary()};$('ruleReset').onclick=()=>{['ruleSearch','ruleDimension','ruleTable'].forEach(id=>$(id).value='');renderRules()};$('issueReset').onclick=()=>{['issueSearch','issueRule','issueDimension','issueTable'].forEach(id=>$(id).value='');issuePage=1;renderIssues()};$('prevPage').onclick=()=>{issuePage--;renderIssues()};$('nextPage').onclick=()=>{issuePage++;renderIssues()};
init();
</script></body></html>'''


def run_render() -> dict[str, object]:
    charts = build_charts()
    data = load_data()
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    chart_payload = json.dumps(charts, separators=(",", ":"))
    html = HTML.replace("__DATA__", payload).replace("__CHARTS__", chart_payload)
    APP.mkdir(parents=True, exist_ok=True)
    target = APP / "index.html"
    target.write_text(html, encoding="utf-8")
    return {"html": str(target.relative_to(ROOT)), "html_bytes": target.stat().st_size, "fields": len(data["dictionary"]), "issues_v1": len(data["issues"]["v1"]), "issues_v2": len(data["issues"]["v2"]), "charts": ["质量维度得分对比.png", "各表记录数与问题数.png"]}


if __name__ == "__main__":
    print(json.dumps(run_render(), ensure_ascii=False, indent=2))
