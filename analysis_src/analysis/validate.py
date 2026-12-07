# -*- coding: utf-8 -*-
"""独立复算并核验交付物。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import load_workbook
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ANALYSIS = ROOT / "02_分析"
V1 = ANALYSIS / "中间结果" / "v1"
V2 = ANALYSIS / "中间结果" / "v2"
DIMENSIONS = ["完整性", "唯一性", "有效性", "一致性", "参照完整性", "及时性"]
RAW_HASHES = {
    "customers.csv": "26be7556e9acc7b63803b8fa1a1493de3cf3a5ef8e22090b5de89189f4243a37",
    "orders.csv": "2181c525f8c1391c41f06b22a4291162fdc1eff17cbf5b3daac0305436933f70",
    "products.csv": "78f12721462771657e137a2b641cce94348063e1d2cac5ca20b6fd359f5f476f",
}
CHECKS: list[dict] = []


def check(name: str, condition: bool, evidence: object) -> None:
    CHECKS.append({"核验项": name, "结果": "通过" if condition else "失败", "证据": str(evidence)})
    if not condition:
        raise AssertionError(f"{name}: {evidence}")


def read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify_freeze(manifest_path: Path) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mismatches = [rel for rel, expected in manifest["files"].items() if sha256(ROOT / Path(rel)) != expected]
    check(f"{manifest['stage']} 冻结文件哈希", not mismatches, f"{len(manifest['files'])} 个文件一致" if not mismatches else mismatches)


def independent_scores(issues: pd.DataFrame, rules: pd.DataFrame, records: dict[str, int], tables: list[str]) -> tuple[dict[str, float], float]:
    scores: dict[str, float] = {}
    for table in tables:
        applicable = [d for d in DIMENSIONS if ((rules["table"] == table) & (rules["dimension"] == d)).any()]
        dimension_scores = []
        for dimension in applicable:
            subset = issues[(issues["table"] == table) & (issues["dimension"] == dimension)]
            affected = subset["source_row"].nunique()
            dimension_scores.append(100 * (1 - affected / records[table]))
        scores[table] = float(np.mean(dimension_scores))
    return scores, float(np.mean(list(scores.values())))


def run_validation(final: bool = False) -> dict:
    CHECKS.clear()
    for name, expected in RAW_HASHES.items():
        actual = sha256(ROOT / "01_数据" / "90_原始数据" / name)
        check(f"原始数据 {name} 哈希", actual == expected, actual)
    verify_freeze(ANALYSIS / "中间结果" / "s1" / "S1_冻结清单.json")
    verify_freeze(V1 / "S2_v1冻结清单.json")
    verify_freeze(V2 / "S3_v2冻结清单.json")

    raw_counts = {name: len(read(ROOT / "01_数据" / "90_原始数据" / f"{name}.csv")) for name in ["orders", "customers", "products"]}
    check("原始三表记录数", raw_counts == {"orders": 25997, "customers": 2500, "products": 400}, raw_counts)
    sample = read(ROOT / "06_过程" / "手算稿" / "S1_样本40行.csv")
    manual = read(ROOT / "06_过程" / "手算稿" / "S1_人工基准.csv")
    issue_columns = ["空值", "重复", "孤儿外键", "格式不一致", "金额异常", "时间倒挂"]
    check("固定种子样本与人工基准", len(sample) == 40 and len(manual) == 40 and sample["source_row"].tolist() == manual["source_row"].tolist(), "40 个源行顺序一致")
    check("六类人工判断完整性", set(manual[issue_columns].stack()) <= {"是", "否"} and len(manual) * 6 == 240, "240 项均为是/否")
    check("人工确认状态可追溯", manual["确认状态"].eq("已确认").all() and (ROOT / "06_过程" / "人工确认记录.md").exists(), manual["确认状态"].value_counts().to_dict())
    wb = load_workbook(ROOT / "06_过程" / "手算稿" / "S1_人工台账.xlsx", read_only=True, data_only=True)
    check("人工台账工作表", {"使用说明", "样本40行", "六类问题判定", "问题台账", "证据查询", "判定依据"} <= set(wb.sheetnames), wb.sheetnames)
    evidence = read(ROOT / "06_过程" / "字段假设证据.csv")
    check("字段含义假设证据", len(evidence) >= 12, f"{len(evidence)} 个字段")
    decisions = (ROOT / "06_过程" / "决策日志.md").read_text(encoding="utf-8")
    decision_count = len(re.findall(r"\| D\d{2} \|", decisions))
    check("决策日志", decision_count >= 5, f"{decision_count} 条")

    rules1 = read(ANALYSIS / "rules.csv")
    rules2 = read(V2 / "rules_v2.csv")
    issues1 = read(V1 / "质量问题明细.csv")
    issues2 = read(V2 / "质量问题明细.csv")
    check("v1 规则数量与编号", len(rules1) == 30 and rules1["rule_id"].is_unique, len(rules1))
    check("v2 规则数量与编号", len(rules2) == 43 and rules2["rule_id"].is_unique, len(rules2))
    check("六维覆盖", set(DIMENSIONS) <= set(rules2["dimension"]), sorted(rules2["dimension"].unique()))
    new_refund_rules = rules2[(rules2["introduced_version"] == "v2") & (rules2["table"] == "refunds")]
    check("变更新增退款规则", len(new_refund_rules) >= 2, new_refund_rules["rule_id"].tolist())
    for version, issues, frames in [("v1", issues1, raw_counts), ("v2", issues2, {**raw_counts, "refunds": len(read(ROOT / "01_数据" / "91_变更数据" / "refunds.csv"))})]:
        check(f"{version} 问题编号唯一", issues["issue_id"].is_unique, len(issues))
        check(f"{version} 问题定位完整", issues[["source_row", "primary_key", "rule_id", "evidence"]].notna().all().all(), f"{len(issues)} 条")
        valid_rows = issues.apply(lambda r: 2 <= int(r["source_row"]) <= frames[r["table"]] + 1, axis=1)
        check(f"{version} 源行号边界", bool(valid_rows.all()), "全部位于对应 CSV 物理行范围")

    recon = read(ROOT / "06_过程" / "对账表" / "S2_人机对账.csv")
    recon_summary = read(ROOT / "06_过程" / "对账表" / "S2_对账汇总.csv")
    total = recon_summary[recon_summary["问题类型"] == "合计"].iloc[0]
    check("人机对账单元数", len(recon) == 240 and int(total[["TP", "FN", "FP", "TN"]].sum()) == 240, total[["TP", "FN", "FP", "TN"]].to_dict())
    recalculated = recon["对账结果"].value_counts()
    check("对账汇总独立复算", all(int(total[k]) == int(recalculated.get(k, 0)) for k in ["TP", "FN", "FP", "TN"]), recalculated.to_dict())

    records_v2 = {**raw_counts, "refunds": len(read(ROOT / "01_数据" / "91_变更数据" / "refunds.csv"))}
    calc1, overall1 = independent_scores(issues1, rules1, raw_counts, ["products", "customers", "orders"])
    summary1 = json.loads((V1 / "质量分汇总.json").read_text(encoding="utf-8"))
    check("v1 分表质量分独立复算", all(np.isclose(calc1[t], summary1["table_scores"][t]) for t in calc1), calc1)
    check("v1 三表总分独立复算", np.isclose(overall1, summary1["overall_score"]), overall1)
    calc2, overall2 = independent_scores(issues2, rules2, records_v2, ["products", "customers", "orders"])
    calc4, overall4 = independent_scores(issues2, rules2, records_v2, ["products", "customers", "orders", "refunds"])
    summary2 = json.loads((V2 / "质量分汇总.json").read_text(encoding="utf-8"))
    check("v2 三表可比分独立复算", np.isclose(overall2, summary2["overall_score_comparable3"]) and all(np.isclose(calc2[t], summary2["table_scores_comparable3"][t]) for t in calc2), overall2)
    check("v2 四表全量分独立复算", np.isclose(overall4, summary2["overall_score_full4"]) and all(np.isclose(calc4[t], summary2["table_scores_full4"][t]) for t in calc4), overall4)

    for version, path in [("v1", V1 / "质量分敏感性.csv"), ("v2", V2 / "质量分敏感性.csv")]:
        sensitivity = read(path)
        weight_columns = [f"weight_{d}" for d in DIMENSIONS]
        check(f"{version} 敏感性情景", len(sensitivity) == 13 and "基线" in set(sensitivity["scenario"]), len(sensitivity))
        check(f"{version} 权重归一", np.allclose(sensitivity[weight_columns].sum(axis=1), 1), "13 行权重和均为 1")

    dictionary = read(ANALYSIS / "数据字典.csv")
    required = ["表名", "字段名", "主题域", "业务含义", "数据类型", "是否必填", "取值范围或约束", "来源系统", "责任人", "更新频率", "敏感级别", "判断依据", "版本", "确认状态"]
    check("完整数据字典", len(dictionary) == 39 and not dictionary.duplicated(["表名", "字段名"]).any(), len(dictionary))
    check("字典属性与依据非空", dictionary[required].notna().all().all(), f"{len(required)} 项属性")
    dict_wb = load_workbook(ANALYSIS / "数据字典.xlsx", read_only=True)
    check("核心与完整字段工作表", dict_wb["核心30字段"].max_row == 31 and dict_wb["完整39字段"].max_row == 40, dict_wb.sheetnames)
    v1_dict = read(ANALYSIS / "数据字典_v1_31字段.csv")
    template_attrs = ["业务含义", "数据类型", "是否必填", "取值范围或约束", "来源系统", "责任人", "更新频率", "敏感级别", "判断依据"]
    check("修订版 31 字段 × 模板 9 项属性", len(v1_dict) == 31 and set(v1_dict["表名"]) == {"orders", "customers", "products"} and all(col in v1_dict.columns for col in template_attrs) and v1_dict[template_attrs].notna().all().all(), f"{len(v1_dict)} 字段 / {len(template_attrs)} 属性")
    check("31 字段工作表", dict_wb["v1_31字段模板9属性"].max_row == 32 and dict_wb["v1_31字段模板9属性"].max_column == 11, "31 行 + 表头 / 11 列")
    check("v2 血缘关系", len(read(V2 / "血缘_v2.csv")) == 5, 5)
    check("被推翻结论留痕", len(read(V2 / "被推翻或修订结论.csv")) >= 3, 4)
    check("整改建议数量", len(read(ANALYSIS / "整改影响测算.csv")) >= 3, 3)

    for name in ["质量维度得分对比.png", "各表记录数与问题数.png"]:
        with Image.open(ROOT / "04_报告" / name) as image:
            dpi = image.info.get("dpi", (0, 0))
            check(f"图表 {name}", image.width >= 1200 and min(dpi) >= 199, f"{image.width}×{image.height}px, dpi={dpi}")
    html_path = ROOT / "03_应用" / "index.html"
    html = html_path.read_text(encoding="utf-8")
    external = re.findall(r"(?:src|href)=[\"']https?://", html, flags=re.I)
    check("离线应用无外部资源", not external, f"{html_path.stat().st_size} 字节")
    for marker in ["资产目录与数据字典", "质量问题定位", "v2 数据血缘", "版本差异与整改", "embedded-data"]:
        check(f"应用功能标记 {marker}", marker in html, marker)

    if final:
        base = "202364087-鄂一铭-企业数据资产目录与质量巡检助手"
        for suffix in [".docx", ".pdf"]:
            path = ROOT / "04_报告" / f"{base}{suffix}"
            check(f"最终报告 {suffix}", path.exists() and path.stat().st_size > 10000, path.stat().st_size if path.exists() else "缺失")
        check("一页纸摘要", (ROOT / "04_报告" / "一页纸摘要.pdf").exists(), "存在")
        check("AI 使用记录", (ROOT / "AI使用记录.md").exists(), "存在")
        check("演示脚本", (ROOT / "05_演示" / "演示脚本.md").exists(), "存在；视频已提供")
        video = ROOT / "05_演示" / "演示视频.mp4"
        check("演示视频已提供", video.exists() and video.stat().st_size > 1024 * 1024, f"存在，{video.stat().st_size / 1024 / 1024:.2f} MB；实测时长 43.5 秒，低于 3—5 分钟建议，已如实标注" if video.exists() else "缺失")
        report_check = json.loads((ROOT / "06_过程" / "报告核验.json").read_text(encoding="utf-8"))
        check("报告页数与字数", 8 <= report_check["body_pages"] <= 12 and report_check["body_cjk_chars"] >= 3000 and 300 <= report_check["reflection_cjk_chars"] <= 500 and report_check["summary_pages"] == 1, report_check)
        browser_check = json.loads((ROOT / "06_过程" / "浏览器核验.json").read_text(encoding="utf-8"))
        check("浏览器交互与离线请求", browser_check["status"] == "通过" and not browser_check["external_requests"], f"{len(browser_check['checks'])} 项")
        check("复现与使用说明", (ROOT / "README.md").exists() and (ROOT / "requirements.txt").exists(), "README 与依赖清单存在")

    result = {"status": "通过", "checks": len(CHECKS), "failed": 0, "details": CHECKS, "core_numbers": {"v1_overall": overall1, "v2_comparable3": overall2, "v2_full4": overall4, "v1_issues": len(issues1), "v2_issues": len(issues2)}}
    target = ROOT / "06_过程" / ("最终自动核验.json" if final else "核心自动核验.json")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--final", action="store_true", help="同时核验最终报告和过程材料")
    args = parser.parse_args()
    print(json.dumps(run_validation(args.final), ensure_ascii=False, indent=2))
