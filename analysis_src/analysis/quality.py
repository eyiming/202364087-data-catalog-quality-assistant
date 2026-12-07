# -*- coding: utf-8 -*-
"""S2 质量规则、对账、评分与敏感性。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "01_数据" / "清洗脚本"))
from clean_data import MANUAL_DIR, PROCESS_DIR, RAW_DIR, RESULT_DIR, numeric, parse_dates, read_raw, sha256, write_csv

ANALYSIS_DIR = ROOT / "02_分析"
V1_DIR = ANALYSIS_DIR / "中间结果" / "v1"
RECON_DIR = PROCESS_DIR / "对账表"
CLEAN_DIR = ROOT / "01_数据" / "清洗后数据" / "v1"
DIMENSIONS = ["完整性", "唯一性", "有效性", "一致性", "参照完整性", "及时性"]
BASE_WEIGHTS = {dimension: 1 / 6 for dimension in DIMENSIONS}
CATEGORY_RULES = {
    "空值": {"R001", "R002", "R003"},
    "重复": {"R005"},
    "孤儿外键": {"R023", "R024"},
    "格式不一致": {"R008", "R019", "R028"},
    "金额异常": {"R012", "R013", "R014", "R015", "R016", "R021"},
    "时间倒挂": {"R025"},
}

RULES = [
    ("R001", "完整性", "orders", "customer_id", "订单客户编号缺失", "customer_id 去除空白后为空", "高", "影响客户关联与客群统计"),
    ("R002", "完整性", "orders", "cost_amount", "订单成本金额缺失", "cost_amount 为空；不按 0 填补", "高", "影响毛利计算"),
    ("R003", "完整性", "orders", "store_id", "线下订单门店缺失", "标准或原始线下渠道且 store_id 为空", "高", "影响门店归属"),
    ("R004", "完整性", "customers", "phone", "客户手机号缺失", "phone 为空", "低", "影响客服触达；字段允许为空，单列监控"),
    ("R005", "唯一性", "orders", "order_id+line_no", "订单组合键重复", "order_id+line_no 在全表出现多次", "高", "影响行级唯一性与金额汇总"),
    ("R006", "唯一性", "customers", "customer_id", "客户主键重复", "customer_id 出现多次", "高", "客户主表应唯一"),
    ("R007", "唯一性", "products", "product_id", "商品主键重复", "product_id 出现多次", "高", "商品主表应唯一"),
    ("R008", "有效性", "orders", "order_date", "订单日期无法解析", "按显式 YYYY 或 DD/MM/YYYY 规则仍无法解析", "高", "无法进入时间分析"),
    ("R009", "有效性", "customers", "register_date", "注册日期无法解析", "按显式格式仍无法解析", "中", "影响客户生命周期"),
    ("R010", "有效性", "customers", "birthday", "生日无法解析", "非空且按显式格式无法解析", "低", "影响年龄相关分析"),
    ("R011", "有效性", "products", "created_at/updated_at", "商品日期无法解析", "创建或更新日期无法解析", "中", "影响商品时间分析"),
    ("R012", "有效性", "orders", "quantity", "订单数量非正", "quantity 无法解析或小于等于 0", "高", "影响销量与金额"),
    ("R013", "有效性", "orders", "discount_rate", "折扣率越界", "discount_rate 无法解析或不在 [0,1]", "高", "影响折扣与实付勾稽"),
    ("R014", "有效性", "orders", "unit_price", "成交单价为负", "unit_price 为负数；0 元不单独判负值", "高", "影响收入口径"),
    ("R015", "有效性", "orders", "pay_amount", "实付金额为负", "pay_amount 为负数", "高", "影响收入汇总"),
    ("R016", "有效性", "orders", "cost_amount", "成本金额为负", "非空 cost_amount 为负数", "高", "影响成本与毛利"),
    ("R017", "有效性", "customers", "phone", "手机号格式无效", "非空且不符合 1 后接 10 位数字", "中", "影响联系方式可用性"),
    ("R018", "有效性", "customers", "email", "邮箱格式无效", "非空且不符合基本邮箱格式", "低", "影响联系方式可用性"),
    ("R019", "一致性", "orders", "channel", "渠道写法非标准", "channel 不属于线上/线下/小程序/电商", "中", "影响渠道分组"),
    ("R020", "一致性", "products", "category", "品类写法非标准", "去首尾空格后仍含英文别名或家电等非标准值", "中", "影响品类汇总"),
    ("R021", "一致性", "orders", "pay_amount", "实付金额勾稽差异", "abs(pay_amount-unit_price×quantity×(1-discount_rate))>0.051", "高", "两位小数容差 0.05 元"),
    ("R022", "一致性", "orders", "store_id", "非线下订单带门店", "非线下/OFFLINE 渠道且 store_id 非空", "中", "与业务口径“线上无门店”不一致"),
    ("R023", "参照完整性", "orders", "customer_id", "客户孤儿外键", "非空 customer_id 在 customers 主表不存在", "高", "影响客户维度关联"),
    ("R024", "参照完整性", "orders", "product_id", "商品孤儿外键", "非空 product_id 在 products 主表不存在", "高", "影响商品维度关联"),
    ("R025", "及时性", "orders", "created_at/order_date", "订单时间倒挂", "created_at 日历日期早于 order_date", "高", "影响事件先后与期间归属"),
    ("R026", "及时性", "orders", "created_at", "订单创建延迟超过2天", "created_at 日历日期减 order_date 大于 2 天", "中", "用于发现迟录；阈值为项目假设"),
    ("R027", "及时性", "products", "updated_at", "商品更新时间倒挂", "updated_at 早于 created_at", "高", "影响商品版本顺序"),
    ("R028", "一致性", "orders", "order_date", "订单日期格式非ISO", "可解析但原始文本不是 YYYY-MM-DD", "中", "影响排序与系统交换"),
    ("R029", "一致性", "customers", "register_date", "注册日期格式非ISO", "可解析但原始文本不是 YYYY-MM-DD", "中", "影响排序与系统交换"),
    ("R030", "有效性", "orders", "order_status", "订单状态无效", "不属于已完成/已退款/已取消/待支付", "高", "影响有效订单筛选"),
]


def rule_frame() -> pd.DataFrame:
    return pd.DataFrame(RULES, columns=["rule_id", "dimension", "table", "field", "rule_name", "condition", "severity", "rationale"])


def inspect_v1(frames: dict[str, pd.DataFrame], rules: pd.DataFrame, version: str = "v1") -> pd.DataFrame:
    outputs: list[pd.DataFrame] = []
    metadata = rules.set_index("rule_id")

    def emit(rule_id: str, mask: pd.Series, original: pd.Series | str, expected: str, evidence: str | pd.Series) -> None:
        mask = mask.fillna(False).astype(bool)
        if not mask.any():
            return
        meta = metadata.loc[rule_id]
        frame = frames[meta["table"]]
        selected = frame.loc[mask]
        if meta["table"] == "orders":
            keys = selected["order_id"] + "-" + selected["line_no"].astype(str)
        else:
            keys = selected["customer_id" if meta["table"] == "customers" else "product_id"]
        if isinstance(original, str):
            original_values = pd.Series(original, index=selected.index)
        else:
            original_values = original.loc[selected.index].astype(str)
        if isinstance(evidence, str):
            evidence_values = pd.Series(evidence, index=selected.index)
        else:
            evidence_values = evidence.loc[selected.index].astype(str)
        outputs.append(pd.DataFrame({
            "version": version, "rule_id": rule_id, "dimension": meta["dimension"], "table": meta["table"],
            "field": meta["field"], "source_row": selected["source_row"].astype(int), "primary_key": keys.astype(str),
            "original_value": original_values, "expected": expected, "severity": meta["severity"], "evidence": evidence_values,
        }))

    orders, customers, products = frames["orders"], frames["customers"], frames["products"]
    emit("R001", orders["customer_id"].str.strip() == "", orders["customer_id"], "非空客户编号或明确未知客户", "customer_id 为空")
    emit("R002", orders["cost_amount"].str.strip() == "", orders["cost_amount"], "成本数值或待确认标记", "cost_amount 为空；不得解释为 0")
    emit("R003", orders["channel"].isin(["线下", "OFFLINE"]) & (orders["store_id"].str.strip() == ""), orders["store_id"], "S01—S06 等有效门店", "线下渠道缺少 store_id")
    emit("R004", customers["phone"].str.strip() == "", customers["phone"], "可触达手机号或待确认", "选填联系方式缺失，低严重级别")
    emit("R005", orders.duplicated(["order_id", "line_no"], keep=False), orders["order_id"] + "-" + orders["line_no"], "组合键唯一", "组合键在全表出现多次")
    emit("R006", customers.duplicated(["customer_id"], keep=False), customers["customer_id"], "customer_id 唯一", "客户主键重复")
    emit("R007", products.duplicated(["product_id"], keep=False), products["product_id"], "product_id 唯一", "商品主键重复")

    order_date = parse_dates(orders["order_date"])
    register_date = parse_dates(customers["register_date"])
    birthday = parse_dates(customers["birthday"])
    product_created = parse_dates(products["created_at"])
    product_updated = parse_dates(products["updated_at"])
    created_at = pd.to_datetime(orders["created_at"], errors="coerce")
    emit("R008", order_date.isna(), orders["order_date"], "可解析日期", "显式格式解析失败")
    emit("R009", register_date.isna(), customers["register_date"], "可解析日期", "显式格式解析失败")
    emit("R010", (customers["birthday"].str.strip() != "") & birthday.isna(), customers["birthday"], "可解析日期或空值", "非空生日解析失败")
    emit("R011", product_created.isna() | product_updated.isna(), products["created_at"] + " / " + products["updated_at"], "可解析创建与更新日期", "商品日期解析失败")

    values = numeric(orders, ["quantity", "unit_price", "discount_rate", "pay_amount", "cost_amount"])
    emit("R012", values["quantity"].isna() | (values["quantity"] <= 0), orders["quantity"], "大于 0 的整数", "数量缺失、无法解析或非正")
    emit("R013", values["discount_rate"].isna() | ~values["discount_rate"].between(0, 1), orders["discount_rate"], "[0,1] 小数", "折扣率缺失、无法解析或越界")
    emit("R014", values["unit_price"] < 0, orders["unit_price"], "大于等于 0", "成交单价为负")
    emit("R015", values["pay_amount"] < 0, orders["pay_amount"], "大于等于 0", "实付金额为负")
    emit("R016", values["cost_amount"] < 0, orders["cost_amount"], "空值待确认或大于等于 0", "成本金额为负")
    emit("R017", (customers["phone"].str.strip() != "") & ~customers["phone"].str.match(r"^1\d{10}$"), customers["phone"], "1 后接 10 位数字", "手机号长度或格式无效")
    emit("R018", (customers["email"].str.strip() != "") & ~customers["email"].str.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$"), customers["email"], "基本邮箱格式", "邮箱格式无效")

    canonical_categories = {"家用电器", "厨房用品", "个护清洁", "食品饮料", "数码配件", "家居纺织", "运动户外", "文具办公"}
    emit("R019", ~orders["channel"].isin({"线上", "线下", "小程序", "电商"}), orders["channel"], "线上/线下/小程序/电商", "渠道别名、英文或尾随空格")
    emit("R020", ~products["category"].isin(canonical_categories), products["category"], "八类标准品类", "品类别名、英文或尾随空格")
    expected_pay = (values["unit_price"] * values["quantity"] * (1 - values["discount_rate"])).round(2)
    pay_difference = (values["pay_amount"] - expected_pay).abs()
    emit("R021", pay_difference > 0.051, orders["pay_amount"], "单价×数量×(1-折扣率)，容差0.05元", "勾稽差额=" + pay_difference.round(2).astype(str) + " 元")
    emit("R022", ~orders["channel"].isin(["线下", "OFFLINE"]) & (orders["store_id"].str.strip() != ""), orders["store_id"], "非线下订单 store_id 为空", "渠道与门店取值不一致")
    emit("R023", (orders["customer_id"].str.strip() != "") & ~orders["customer_id"].isin(set(customers["customer_id"])), orders["customer_id"], "存在于 customers.customer_id", "客户主表无对应主键")
    emit("R024", (orders["product_id"].str.strip() != "") & ~orders["product_id"].isin(set(products["product_id"])), orders["product_id"], "存在于 products.product_id", "商品主表无对应主键")
    lag = (created_at.dt.normalize() - order_date.dt.normalize()).dt.days
    emit("R025", lag < 0, orders["created_at"], "创建日期不早于下单日期", "创建日期减下单日期=" + lag.astype(str) + " 天")
    emit("R026", lag > 2, orders["created_at"], "创建延迟不超过 2 天（项目阈值）", "创建日期减下单日期=" + lag.astype(str) + " 天")
    emit("R027", product_updated < product_created, products["updated_at"], "更新时间不早于创建时间", "商品时间倒挂")
    emit("R028", order_date.notna() & ~orders["order_date"].str.match(r"^\d{4}-\d{2}-\d{2}$"), orders["order_date"], "YYYY-MM-DD", "可解析但格式不统一")
    emit("R029", register_date.notna() & ~customers["register_date"].str.match(r"^\d{4}-\d{2}-\d{2}$"), customers["register_date"], "YYYY-MM-DD", "可解析但格式不统一")
    emit("R030", ~orders["order_status"].isin({"已完成", "已退款", "已取消", "待支付"}), orders["order_status"], "已完成/已退款/已取消/待支付", "订单状态枚举无效")
    if not outputs:
        return pd.DataFrame(columns=["version", "rule_id", "dimension", "table", "field", "source_row", "primary_key", "original_value", "expected", "severity", "evidence"])
    issues = pd.concat(outputs, ignore_index=True)
    issues.insert(0, "issue_id", [f"{version.upper()}-{index:06d}" for index in range(1, len(issues) + 1)])
    return issues.drop_duplicates(["rule_id", "table", "field", "source_row"]).sort_values(["table", "source_row", "rule_id"]).reset_index(drop=True)


def clean_v1(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    channel_map = {"线上": "线上", "线下": "线下", "小程序": "小程序", "电商": "电商", "线上商城": "线上", "小程序 ": "小程序", "OFFLINE": "线下"}
    category_map = {"Food & Beverage": "食品饮料", "Personal Care": "个护清洁", "Home Textile": "家居纺织", "Digital": "数码配件", "Kitchen": "厨房用品", "Sports": "运动户外", "Stationery": "文具办公", "Home Appliance": "家用电器", "家电": "家用电器"}
    for name, frame in frames.items():
        cleaned = frame.copy()
        if name == "orders":
            cleaned.insert(1, "order_date_raw", cleaned["order_date"])
            parsed = parse_dates(cleaned["order_date"])
            cleaned["order_date"] = parsed.dt.strftime("%Y-%m-%d").fillna("待确认")
            cleaned.insert(cleaned.columns.get_loc("channel") + 1, "channel_raw", cleaned["channel"])
            cleaned["channel"] = cleaned["channel"].map(channel_map).fillna("待确认")
            cleaned["cost_amount_status"] = np.where(cleaned["cost_amount"].str.strip() == "", "待确认", "有值")
            cleaned["customer_id_status"] = np.where(cleaned["customer_id"].str.strip() == "", "待确认", "有值")
            before = cleaned.copy()
            cleaned = cleaned.drop_duplicates(["order_id", "line_no"], keep="first").copy()
            removed = before.loc[before.duplicated(["order_id", "line_no"], keep="first")]
            write_csv(removed, CLEAN_DIR / "orders_removed_duplicates.csv")
            impact = pd.DataFrame([
                {"指标": "订单行数", "处理前": len(before), "处理后": len(cleaned), "变化": len(cleaned) - len(before), "口径": "组合键重复仅保留首次"},
                {"指标": "订单数", "处理前": before["order_id"].nunique(), "处理后": cleaned["order_id"].nunique(), "变化": cleaned["order_id"].nunique() - before["order_id"].nunique(), "口径": "order_id 去重"},
                {"指标": "实付金额合计（元）", "处理前": round(pd.to_numeric(before["pay_amount"], errors="coerce").sum(), 2), "处理后": round(pd.to_numeric(cleaned["pay_amount"], errors="coerce").sum(), 2), "变化": round(pd.to_numeric(cleaned["pay_amount"], errors="coerce").sum() - pd.to_numeric(before["pay_amount"], errors="coerce").sum(), 2), "口径": "含异常值，仅量化重复处理影响，不代表营业收入"},
            ])
            write_csv(impact, CLEAN_DIR / "清洗前后对比.csv")
        elif name == "customers":
            for field in ["register_date", "birthday"]:
                cleaned.insert(cleaned.columns.get_loc(field) + 1, f"{field}_raw", cleaned[field])
                parsed = parse_dates(cleaned[field])
                cleaned[field] = parsed.dt.strftime("%Y-%m-%d").fillna("待确认")
        else:
            cleaned.insert(cleaned.columns.get_loc("category") + 1, "category_raw", cleaned["category"])
            cleaned["category"] = cleaned["category"].map(lambda value: category_map.get(value, category_map.get(value.strip(), value.strip())))
            for field in ["created_at", "updated_at"]:
                cleaned[field] = parse_dates(cleaned[field]).dt.strftime("%Y-%m-%d").fillna("待确认")
        write_csv(cleaned, CLEAN_DIR / f"{name}.csv")
    return pd.read_csv(CLEAN_DIR / "清洗前后对比.csv")


def reconcile(issues: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    manual = pd.read_csv(MANUAL_DIR / "S1_人工基准.csv", encoding="utf-8-sig")
    sample_issues = issues[issues["source_row"].isin(set(manual["source_row"]))]
    records = []
    for _, row in manual.iterrows():
        for category, rule_ids in CATEGORY_RULES.items():
            matched = sample_issues[(sample_issues["source_row"] == row["source_row"]) & sample_issues["rule_id"].isin(rule_ids)]
            human = row[category] == "是"
            machine = not matched.empty
            result = "TP" if human and machine else "FN" if human and not machine else "FP" if machine and not human else "TN"
            records.append({
                "sample_no": row["sample_no"], "source_row": row["source_row"], "order_id": row["order_id"], "line_no": row["line_no"],
                "问题类型": category, "人工判定": row[category], "机器判定": "是" if machine else "否", "对账结果": result,
                "命中规则": ",".join(sorted(matched["rule_id"].unique())), "机器证据": " | ".join(matched["evidence"].astype(str)),
                "差异解释": "无差异" if result in {"TP", "TN"} else "需逐项复核人工边界与规则条件",
            })
    detail = pd.DataFrame(records)
    rows = []
    for category in list(CATEGORY_RULES) + ["合计"]:
        subset = detail if category == "合计" else detail[detail["问题类型"] == category]
        counts = subset["对账结果"].value_counts()
        tp, fn, fp, tn = (int(counts.get(value, 0)) for value in ["TP", "FN", "FP", "TN"])
        rows.append({"问题类型": category, "TP": tp, "FN": fn, "FP": fp, "TN": tn, "检出率": tp / (tp + fn) if tp + fn else None, "误报数": fp})
    return detail, pd.DataFrame(rows)


def score_quality(frames: dict[str, pd.DataFrame], issues: pd.DataFrame, rules: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    applicable = {(table, dimension) for table, dimension in rules[["table", "dimension"]].itertuples(index=False, name=None)}
    dimension_rows = []
    for table, frame in frames.items():
        for dimension in DIMENSIONS:
            if (table, dimension) not in applicable:
                continue
            subset = issues[(issues["table"] == table) & (issues["dimension"] == dimension)]
            affected = subset["source_row"].nunique()
            dimension_rows.append({"table": table, "dimension": dimension, "records": len(frame), "affected_rows": affected, "issue_count": len(subset), "score": 100 * (1 - affected / len(frame))})
    dimension_scores = pd.DataFrame(dimension_rows)

    def table_scores(weights: dict[str, float]) -> pd.DataFrame:
        rows = []
        for table in frames:
            subset = dimension_scores[dimension_scores["table"] == table].copy()
            subset["weight"] = subset["dimension"].map(weights)
            weight_sum = subset["weight"].sum()
            score = float((subset["score"] * subset["weight"]).sum() / weight_sum)
            rows.append({"table": table, "score": score, "weight_sum": weight_sum, "records": len(frames[table])})
        return pd.DataFrame(rows)

    baseline_tables = table_scores(BASE_WEIGHTS)
    baseline_overall = baseline_tables["score"].mean()
    baseline_scenario = {"scenario": "基线", "changed_dimension": "", "direction": 0, "overall_score": baseline_overall, **{f"weight_{d}": BASE_WEIGHTS[d] for d in DIMENSIONS}}
    for _, row in baseline_tables.iterrows():
        baseline_scenario[f"score_{row['table']}"] = row["score"]
    scenarios = [baseline_scenario]
    for dimension in DIMENSIONS:
        for direction in [-1, 1]:
            weights = BASE_WEIGHTS.copy()
            target = weights[dimension] + direction * 0.10
            if target < 0 or target > 1:
                continue
            remaining = 1 - target
            other_sum = sum(weights[d] for d in DIMENSIONS if d != dimension)
            for other in DIMENSIONS:
                weights[other] = target if other == dimension else weights[other] * remaining / other_sum
            scenario = {"scenario": f"{dimension}{'+' if direction > 0 else '-'}10个百分点", "changed_dimension": dimension, "direction": direction, **{f"weight_{d}": weights[d] for d in DIMENSIONS}}
            tables = table_scores(weights)
            scenario["overall_score"] = tables["score"].mean()
            for _, row in tables.iterrows():
                scenario[f"score_{row['table']}"] = row["score"]
            scenarios.append(scenario)
    sensitivity = pd.DataFrame(scenarios)
    baseline_overall = baseline_tables["score"].mean()
    sensitivity["overall_change"] = sensitivity["overall_score"] - baseline_overall
    baseline_tables["weight_sum"] = baseline_tables["weight_sum"].round(10)
    summary = {"overall_score": baseline_overall, "table_scores": dict(zip(baseline_tables["table"], baseline_tables["score"])), "weights": BASE_WEIGHTS, "sensitivity_min": sensitivity["overall_score"].min(), "sensitivity_max": sensitivity["overall_score"].max()}
    return dimension_scores, baseline_tables, sensitivity, summary


def build_catalog(frames: dict[str, pd.DataFrame]) -> pd.DataFrame:
    domains = {"orders": "交易", "customers": "客户", "products": "商品"}
    sources = {"orders": "交易系统", "customers": "CRM", "products": "商品中心"}
    meanings = {
        "order_id": "订单标识，多行订单共用", "line_no": "订单内行号", "order_date": "下单日期", "customer_id": "客户编号", "product_id": "商品编号",
        "quantity": "商品数量（件）", "unit_price": "商品单价（元）", "discount_rate": "折扣扣减比例", "pay_amount": "实付金额（元）", "cost_amount": "成本金额（元）",
        "channel": "销售渠道", "store_id": "门店编号", "order_status": "订单状态", "created_at": "记录创建时间",
        "product_name": "商品名称", "category": "商品品类", "cost_price": "标准成本价（元）", "status": "商品状态", "updated_at": "最近更新时间",
        "customer_name": "虚构客户姓名", "gender": "性别", "phone": "虚构手机号", "email": "虚构邮箱", "city": "城市", "register_date": "注册日期", "member_level": "会员等级", "birthday": "生日",
    }
    rows = []
    for table, frame in frames.items():
        for field in frame.columns:
            if field == "source_row":
                continue
            rows.append({"主题域": domains[table], "表名": table, "字段名": field, "业务含义": meanings.get(field, "待确认"), "来源系统": sources[table], "记录数": len(frame), "版本": "v1"})
    return pd.DataFrame(rows)


def run_s2() -> dict[str, object]:
    frames = {name: read_raw(name) for name in ["products", "customers", "orders"]}
    rules = rule_frame()
    issues = inspect_v1(frames, rules)
    write_csv(rules, ANALYSIS_DIR / "rules.csv")
    write_csv(issues, V1_DIR / "质量问题明细.csv")
    rule_summary = issues.groupby(["rule_id", "dimension", "table", "field"], as_index=False).agg(hit_count=("issue_id", "count"), affected_rows=("source_row", "nunique"))
    rule_summary = rules.merge(rule_summary, how="left", on=["rule_id", "dimension", "table", "field"]).fillna({"hit_count": 0, "affected_rows": 0})
    rule_summary[["hit_count", "affected_rows"]] = rule_summary[["hit_count", "affected_rows"]].astype(int)
    write_csv(rule_summary, V1_DIR / "规则命中汇总.csv")
    cleaning_impact = clean_v1(frames)
    reconciliation, reconciliation_summary = reconcile(issues)
    write_csv(reconciliation, RECON_DIR / "S2_人机对账.csv")
    write_csv(reconciliation_summary, RECON_DIR / "S2_对账汇总.csv")
    dimension_scores, table_scores, sensitivity, score_summary = score_quality(frames, issues, rules)
    write_csv(dimension_scores, V1_DIR / "质量分_维度.csv")
    write_csv(table_scores, V1_DIR / "质量分_按表.csv")
    write_csv(sensitivity, V1_DIR / "质量分敏感性.csv")
    write_csv(pd.DataFrame([{"维度": d, "基线权重": w, "来源": "S1决策日志D06：六维等权，严重级别另用于整改"} for d, w in BASE_WEIGHTS.items()]), ANALYSIS_DIR / "质量分口径卡.csv")
    catalog = build_catalog(frames)
    write_csv(catalog, V1_DIR / "资产目录_v1.csv")
    (V1_DIR / "质量分汇总.json").write_text(json.dumps(score_summary, ensure_ascii=False, indent=2), encoding="utf-8")
    total = reconciliation_summary[reconciliation_summary["问题类型"] == "合计"].iloc[0]
    freeze_files = [ANALYSIS_DIR / "rules.csv", V1_DIR / "质量问题明细.csv", V1_DIR / "规则命中汇总.csv", V1_DIR / "质量分_维度.csv", V1_DIR / "质量分_按表.csv", V1_DIR / "质量分敏感性.csv", V1_DIR / "资产目录_v1.csv", CLEAN_DIR / "清洗前后对比.csv", RECON_DIR / "S2_人机对账.csv"]
    manifest = {"stage": "S2", "version": "v1", "created_at": datetime.now().isoformat(timespec="seconds"), "files": {str(path.relative_to(ROOT)): sha256(path) for path in freeze_files}}
    (V1_DIR / "S2_v1冻结清单.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"stage": "S2", "rules": len(rules), "issues": len(issues), "recall": float(total["检出率"]), "false_positives": int(total["FP"]), "overall_score": score_summary["overall_score"], "removed_duplicate_rows": int(-cleaning_impact.loc[cleaning_impact["指标"] == "订单行数", "变化"].iloc[0])}


if __name__ == "__main__":
    print(json.dumps(run_s2(), ensure_ascii=False, indent=2))
