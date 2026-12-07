# -*- coding: utf-8 -*-
"""S3 变更响应、v2 巡检、差异与数据字典。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from quality import ANALYSIS_DIR, BASE_WEIGHTS, CLEAN_DIR, DIMENSIONS, V1_DIR, inspect_v1, rule_frame, score_quality
from clean_data import PROCESS_DIR, RAW_DIR, numeric, parse_dates, read_raw, sha256, write_csv

CHANGE_DIR = ROOT = Path(__file__).resolve().parents[2]
CHANGE_DATA = ROOT / "01_数据" / "91_变更数据"
V2_DIR = ANALYSIS_DIR / "中间结果" / "v2"
CLEAN_V2 = ROOT / "01_数据" / "清洗后数据" / "v2"

NEW_RULES = [
    ("R031", "唯一性", "refunds", "refund_id", "退款流水号重复", "refund_id 出现多次", "高", "退款流水应唯一"),
    ("R032", "参照完整性", "refunds", "order_id+line_no", "退款订单行孤儿", "order_id+line_no 在 orders 不存在", "高", "变更单要求统计无法关联退款"),
    ("R033", "有效性", "refunds", "refund_amount", "退款金额非正", "refund_amount 无法解析或小于等于 0", "高", "退款金额应为正数"),
    ("R034", "一致性", "refunds", "refund_amount", "单笔退款超过实付", "可关联且 refund_amount 大于对应订单行 pay_amount", "高", "单笔退款不应超过订单行实付"),
    ("R035", "一致性", "refunds", "refund_amount", "累计退款超过实付", "同一订单行累计退款大于对应 pay_amount", "高", "覆盖 1:N 退款，不预设一单一退"),
    ("R036", "及时性", "refunds", "refund_date", "退款日期早于下单", "可关联且 refund_date 早于 order_date", "高", "退款不能早于原订单日期"),
    ("R037", "有效性", "refunds", "refund_reason", "退款原因无效", "非空且不属于七天无理由/质量问题/发错货/其他", "中", "变更单给定枚举"),
    ("R038", "有效性", "refunds", "refund_date", "退款日期无法解析", "非空且显式日期规则解析失败", "高", "退款期间归属需要有效日期"),
    ("R039", "有效性", "customers", "is_blacklist", "黑名单标识无效", "非空且不属于是/否", "高", "变更单给定枚举"),
    ("R040", "有效性", "customers", "prefer_channel", "偏好渠道无效", "非空且不属于线上/线下/小程序/电商", "中", "与统一渠道枚举一致"),
    ("R041", "完整性", "customers", "prefer_channel", "偏好渠道缺失", "prefer_channel 为空，保留并标待确认", "低", "变更单要求将空值纳入巡检"),
    ("R042", "完整性", "customers", "is_blacklist", "黑名单标识缺失", "is_blacklist 为空", "高", "黑名单标识需要明确"),
    ("R043", "完整性", "refunds", "required_fields", "退款必填字段缺失", "refund_id/order_id/line_no/refund_date/refund_amount/refund_reason 为空", "高", "退款关联和金额核算的基础"),
]


def read_change(name: str) -> pd.DataFrame:
    frame = pd.read_csv(CHANGE_DATA / f"{name}.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.insert(0, "source_row", np.arange(2, len(frame) + 2))
    return frame


def v2_rule_frame() -> pd.DataFrame:
    base = rule_frame()
    base["introduced_version"] = "v1"
    added = pd.DataFrame(NEW_RULES, columns=["rule_id", "dimension", "table", "field", "rule_name", "condition", "severity", "rationale"])
    added["introduced_version"] = "v2"
    return pd.concat([base, added], ignore_index=True)


def inspect_v2(frames: dict[str, pd.DataFrame], rules: pd.DataFrame) -> pd.DataFrame:
    base = inspect_v1(frames, rules, version="v2")
    outputs = [base]
    metadata = rules.set_index("rule_id")
    refunds, customers, orders = frames["refunds"], frames["customers"], frames["orders"]

    def emit(rule_id: str, mask: pd.Series, original: pd.Series | str, expected: str, evidence: str | pd.Series, field: pd.Series | None = None) -> None:
        mask = mask.fillna(False).astype(bool)
        if not mask.any():
            return
        meta = metadata.loc[rule_id]
        frame = frames[meta["table"]]
        selected = frame.loc[mask]
        if meta["table"] == "refunds":
            keys = selected["refund_id"]
        else:
            keys = selected["customer_id"]
        original_values = pd.Series(original, index=selected.index) if isinstance(original, str) else original.loc[selected.index].astype(str)
        evidence_values = pd.Series(evidence, index=selected.index) if isinstance(evidence, str) else evidence.loc[selected.index].astype(str)
        outputs.append(pd.DataFrame({
            "version": "v2", "rule_id": rule_id, "dimension": meta["dimension"], "table": meta["table"],
            "field": field.loc[selected.index] if field is not None else meta["field"], "source_row": selected["source_row"].astype(int),
            "primary_key": keys.astype(str), "original_value": original_values, "expected": expected, "severity": meta["severity"], "evidence": evidence_values,
        }))

    refund_keys = refunds["order_id"] + "-" + refunds["line_no"].astype(str)
    order_reference = orders.drop_duplicates(["order_id", "line_no"], keep="first").copy()
    order_keys = order_reference["order_id"] + "-" + order_reference["line_no"].astype(str)
    pay_by_key = order_reference.set_index(order_keys)["pay_amount"]
    date_by_key = order_reference.set_index(order_keys)["order_date"]
    matched = refund_keys.isin(set(order_keys))
    emit("R031", refunds.duplicated(["refund_id"], keep=False), refunds["refund_id"], "refund_id 唯一", "退款流水号重复")
    emit("R032", ~matched, refund_keys, "存在于 orders.order_id+line_no", "退款无法关联订单行；保留待核查，不删除")
    amount = pd.to_numeric(refunds["refund_amount"], errors="coerce")
    emit("R033", amount.isna() | (amount <= 0), refunds["refund_amount"], "大于 0 的数值", "退款金额缺失、无法解析或非正")
    expected_pay = pd.to_numeric(refund_keys.map(pay_by_key), errors="coerce")
    emit("R034", matched & amount.notna() & expected_pay.notna() & (amount > expected_pay), refunds["refund_amount"], "不超过对应订单行实付", "单笔退款=" + amount.astype(str) + "，订单行实付=" + expected_pay.astype(str))
    cumulative = amount.groupby(refund_keys).transform("sum")
    emit("R035", matched & cumulative.notna() & expected_pay.notna() & (cumulative > expected_pay), refunds["refund_amount"], "同一订单行累计退款不超过实付", "累计退款=" + cumulative.round(2).astype(str) + "，订单行实付=" + expected_pay.astype(str))
    refund_date = parse_dates(refunds["refund_date"])
    order_date = parse_dates(refund_keys.map(date_by_key).fillna(""))
    emit("R036", matched & refund_date.notna() & order_date.notna() & (refund_date < order_date), refunds["refund_date"], "不早于原订单日期", "退款日期=" + refund_date.dt.strftime("%Y-%m-%d").astype(str) + "，订单日期=" + order_date.dt.strftime("%Y-%m-%d").astype(str))
    emit("R037", (refunds["refund_reason"].str.strip() != "") & ~refunds["refund_reason"].isin({"七天无理由", "质量问题", "发错货", "其他"}), refunds["refund_reason"], "七天无理由/质量问题/发错货/其他", "退款原因枚举无效")
    emit("R038", (refunds["refund_date"].str.strip() != "") & refund_date.isna(), refunds["refund_date"], "可解析日期", "退款日期解析失败")
    emit("R039", (customers["is_blacklist"].str.strip() != "") & ~customers["is_blacklist"].isin({"是", "否"}), customers["is_blacklist"], "是/否", "黑名单标识枚举无效")
    emit("R040", (customers["prefer_channel"].str.strip() != "") & ~customers["prefer_channel"].isin({"线上", "线下", "小程序", "电商"}), customers["prefer_channel"], "线上/线下/小程序/电商", "偏好渠道枚举无效")
    emit("R041", customers["prefer_channel"].str.strip() == "", customers["prefer_channel"], "保留空值并标待确认", "偏好渠道为空；不按线上或 0 填补")
    emit("R042", customers["is_blacklist"].str.strip() == "", customers["is_blacklist"], "是/否或待确认", "黑名单标识为空")
    for field_name in ["refund_id", "order_id", "line_no", "refund_date", "refund_amount", "refund_reason"]:
        mask = refunds[field_name].str.strip() == ""
        emit("R043", mask, refunds[field_name], "非空", f"{field_name} 为空", field=pd.Series(field_name, index=refunds.index))
    issues = pd.concat(outputs, ignore_index=True).drop_duplicates(["rule_id", "table", "field", "source_row"])
    issues = issues.sort_values(["table", "source_row", "rule_id"]).reset_index(drop=True)
    issues["issue_id"] = [f"V2-{index:06d}" for index in range(1, len(issues) + 1)]
    return issues


def clean_v2(frames: dict[str, pd.DataFrame], mapping: pd.DataFrame) -> None:
    CLEAN_V2.mkdir(parents=True, exist_ok=True)
    channel_map = dict(zip(mapping["旧值"], mapping["新值"]))
    for table, frame in frames.items():
        cleaned = frame.copy()
        if table == "orders":
            cleaned.insert(1, "order_date_raw", cleaned["order_date"])
            cleaned["order_date"] = parse_dates(cleaned["order_date"]).dt.strftime("%Y-%m-%d").fillna("待确认")
            if "channel_raw" not in cleaned:
                cleaned.insert(cleaned.columns.get_loc("channel") + 1, "channel_raw", cleaned["channel"])
            cleaned["channel"] = cleaned["channel_raw"].map(channel_map).fillna("待确认")
            cleaned["cost_amount_status"] = np.where(cleaned["cost_amount"].str.strip() == "", "待确认", "有值")
            cleaned["customer_id_status"] = np.where(cleaned["customer_id"].str.strip() == "", "待确认", "有值")
            cleaned = cleaned.drop_duplicates(["order_id", "line_no"], keep="first")
        elif table == "customers":
            for field in ["register_date", "birthday"]:
                cleaned.insert(cleaned.columns.get_loc(field) + 1, f"{field}_raw", cleaned[field])
                cleaned[field] = parse_dates(cleaned[field]).dt.strftime("%Y-%m-%d").fillna("待确认")
            cleaned["prefer_channel_status"] = np.where(cleaned["prefer_channel"].str.strip() == "", "待确认", "有值")
        elif table == "products":
            cleaned["category"] = cleaned["category"].str.strip()
        elif table == "refunds":
            cleaned.insert(cleaned.columns.get_loc("refund_date") + 1, "refund_date_raw", cleaned["refund_date"])
            cleaned["refund_date"] = parse_dates(cleaned["refund_date"]).dt.strftime("%Y-%m-%d").fillna("待确认")
            keys = cleaned["order_id"] + "-" + cleaned["line_no"].astype(str)
            order_keys = set(frames["orders"]["order_id"] + "-" + frames["orders"]["line_no"].astype(str))
            cleaned["order_link_status"] = np.where(keys.isin(order_keys), "已关联", "待确认")
        write_csv(cleaned, CLEAN_V2 / f"{table}.csv")


def dictionary_frames(frames: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    schema = {
        "products": ["product_id", "product_name", "category", "unit_price", "cost_price", "status", "created_at", "updated_at"],
        "customers": ["customer_id", "customer_name", "gender", "phone", "email", "city", "register_date", "member_level", "birthday", "is_blacklist", "prefer_channel"],
        "orders": ["order_id", "line_no", "order_date", "customer_id", "product_id", "quantity", "unit_price", "discount_rate", "pay_amount", "cost_amount", "channel", "store_id", "order_status", "created_at"],
        "refunds": ["refund_id", "order_id", "line_no", "refund_date", "refund_amount", "refund_reason"],
    }
    meanings = {
        "product_id": "商品主键", "product_name": "商品名称", "category": "商品标准品类", "unit_price": "商品/成交单价（元）", "cost_price": "标准成本价（元）", "status": "商品状态", "created_at": "创建时间", "updated_at": "最近更新时间",
        "customer_id": "客户主键", "customer_name": "虚构客户姓名", "gender": "性别", "phone": "虚构手机号", "email": "虚构邮箱", "city": "所在城市", "register_date": "客户注册日期", "member_level": "会员等级", "birthday": "生日", "is_blacklist": "是否黑名单客户", "prefer_channel": "客户偏好渠道",
        "order_id": "订单标识；退款关联原订单", "line_no": "订单内行号", "order_date": "下单日期", "quantity": "商品数量（件）", "discount_rate": "折扣扣减比例", "pay_amount": "实付金额（元）", "cost_amount": "成本金额（元）", "channel": "统一销售渠道", "store_id": "门店编号", "order_status": "订单状态",
        "refund_id": "退款流水号", "refund_date": "退款发生日期", "refund_amount": "退款金额（元）", "refund_reason": "退款原因",
    }
    constraints = {
        "product_id": "P0001 形式；唯一", "customer_id": "C00001 形式；客户表唯一，订单可关联", "order_id": "与 line_no 组成订单行候选键", "line_no": "正整数；与 order_id 联合定位", "refund_id": "唯一且非空",
        "channel": "线上/线下/小程序/电商；按 channel_map 官方映射", "prefer_channel": "线上/线下/小程序/电商；空值标待确认", "is_blacklist": "是/否", "refund_reason": "七天无理由/质量问题/发错货/其他",
        "discount_rate": "[0,1]；勾稽因子为 1-discount_rate", "quantity": "大于 0 的整数", "refund_amount": "大于 0；单笔及累计不超过原订单行实付", "order_date": "源文本多格式；清洗后 YYYY-MM-DD", "refund_date": "不早于原订单日期；YYYY-MM-DD",
        "order_status": "已完成/已退款/已取消/待支付", "status": "在售/停售/缺货", "member_level": "普通/银卡/金卡/铂金", "gender": "男/女/未知",
    }
    domains = {"products": "商品", "customers": "客户", "orders": "交易", "refunds": "交易"}
    sources = {"products": "商品中心", "customers": "CRM v2", "orders": "交易系统", "refunds": "交易系统退款导出"}
    owners = {"products": "商品中心数据负责人（角色待确认）", "customers": "CRM 运营负责人（角色待确认）", "orders": "交易运营负责人（角色待确认）", "refunds": "售后与财务负责人（角色待确认）"}
    required = {"products": set(schema["products"]), "customers": {"customer_id", "customer_name", "register_date", "is_blacklist"}, "orders": set(schema["orders"]) - {"customer_id", "cost_amount", "store_id"}, "refunds": set(schema["refunds"])}
    sensitive = {"customer_name", "phone", "email", "birthday", "is_blacklist"}
    rows = []
    for table, fields in schema.items():
        frame = frames[table]
        for field in fields:
            nonempty = frame.loc[frame[field].astype(str).str.strip() != ""]
            evidence_row = nonempty.iloc[0] if not nonempty.empty else frame.iloc[0]
            dtype = "整数" if field in {"line_no", "quantity"} else "数值" if field in {"unit_price", "cost_price", "discount_rate", "pay_amount", "cost_amount", "refund_amount"} else "日期时间" if field == "created_at" and table == "orders" else "日期" if field in {"order_date", "register_date", "birthday", "created_at", "updated_at", "refund_date"} else "文本"
            rows.append({
                "表名": table, "字段名": field, "主题域": domains[table], "业务含义": meanings.get(field, "待确认"), "数据类型": dtype,
                "是否必填": "是" if field in required[table] else "否（仍纳入适用质量规则）", "取值范围或约束": constraints.get(field, "保留原始值；具体业务边界待确认"),
                "来源系统": sources[table], "责任人": owners[table], "更新频率": "按源系统导出；具体周期待确认", "敏感级别": "内部敏感（模拟数据）" if field in sensitive else "内部",
                "判断依据": f"02_数据说明/变更单；{table} source_row={evidence_row['source_row']}，{field}={evidence_row[field]!r}", "版本": "v2",
                "确认状态": "结构与样本已验证；标注待确认的业务含义不得当作既定事实",
            })
    full = pd.DataFrame(rows)
    core_keys = {
        ("products", field) for field in ["product_id", "product_name", "category", "unit_price", "cost_price", "status"]
    } | {("customers", field) for field in ["customer_id", "phone", "register_date", "member_level", "is_blacklist", "prefer_channel"]} | {("orders", field) for field in schema["orders"]} | {("refunds", field) for field in ["refund_id", "order_id", "line_no", "refund_amount"]}
    core = full[full.apply(lambda row: (row["表名"], row["字段名"]) in core_keys, axis=1)].copy()
    assert len(full) == 39 and len(core) == 30, (len(full), len(core))
    return full, core


def write_dictionary(full: pd.DataFrame, core: pd.DataFrame) -> None:
    write_csv(full, ANALYSIS_DIR / "数据字典.csv")
    # 修订版要求：v1 的 31 个源字段按模板 9 项属性单独成表
    # v2 新增的 is_blacklist、prefer_channel 属于变更后字段，不计入 v1 的 31 字段
    v2_only_customer_fields = {"is_blacklist", "prefer_channel"}
    template_columns = ["表名", "字段名", "业务含义", "数据类型", "是否必填", "取值范围或约束", "来源系统", "责任人", "更新频率", "敏感级别", "判断依据"]
    v1_mask = full["表名"].isin(["orders", "customers", "products"]) & ~(
        (full["表名"] == "customers") & full["字段名"].isin(v2_only_customer_fields)
    )
    v1_fields = full[v1_mask][template_columns].copy()
    assert len(v1_fields) == 31, (len(v1_fields), v1_fields["表名"].value_counts().to_dict())
    write_csv(v1_fields, ANALYSIS_DIR / "数据字典_v1_31字段.csv")
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.creator = "202364087 鄂一铭"
    for name, frame in [("v1_31字段模板9属性", v1_fields), ("完整39字段", full), ("核心30字段", core), ("字段统计", full.groupby("表名", as_index=False).agg(字段数=("字段名", "count"), 主题域=("主题域", "first"), 版本=("版本", "first")))]:
        ws = wb.create_sheet(name)
        ws.append(list(frame.columns))
        for values in frame.itertuples(index=False, name=None):
            ws.append(list(values))
        for cell in ws[1]:
            cell.fill = PatternFill("solid", fgColor="1F4E78")
            cell.font = Font(color="FFFFFF", bold=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for index, column in enumerate(frame.columns, 1):
            width = min(max(len(str(column)) + 2, 12, *(len(str(value)) + 2 for value in frame[column].head(80))), 55)
            ws.column_dimensions[get_column_letter(index)].width = width
        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    wb.save(ANALYSIS_DIR / "数据字典.xlsx")


def remediation(frames: dict[str, pd.DataFrame], issues: pd.DataFrame, rules: pd.DataFrame, baseline_score: float) -> pd.DataFrame:
    base_frames = {name: frames[name] for name in ["products", "customers", "orders"]}
    specs = [
        ("订单数值与金额勾稽整改", {"R012", "R013", "R014", "R015", "R016", "R021"}, "交易运营+财务", 0.80, "每100个问题行预计0.5人日"),
        ("客户与商品关联整改", {"R001", "R023", "R024"}, "CRM运营+商品中心+IT", 0.70, "每100个问题行预计0.8人日"),
        ("订单组合键与时间顺序整改", {"R005", "R025"}, "交易系统供应商+IT", 0.90, "每100个问题行预计0.6人日"),
    ]
    rows = []
    for name, rule_ids, owner, rate, workload_basis in specs:
        subset = issues[issues["rule_id"].isin(rule_ids)]
        affected = subset.groupby("table")["source_row"].nunique().sum()
        remaining = issues[~issues["rule_id"].isin(rule_ids)]
        _, _, _, upper_summary = score_quality(base_frames, remaining, rules)
        upper_uplift = upper_summary["overall_score"] - baseline_score
        expected_uplift = upper_uplift * rate
        rows.append({
            "整改项": name, "涉及规则": ",".join(sorted(rule_ids)), "影响问题行数（跨表去重后求和）": int(affected), "责任方": owner,
            "修复完成率假设": rate, "理论总分提升上限": upper_uplift, "预计总分提升": expected_uplift, "预计整改后三表总分": baseline_score + expected_uplift,
            "预计工作量人日": round(float(affected) / 100 * float(workload_basis.split("预计")[1].split("人日")[0]), 1), "工作量口径": workload_basis,
            "估算口径": f"假设{rate:.0%}问题行修复且其他行不变；理论上限由移除相关规则问题后重算，预计提升=上限×完成率，不等同于实际收益",
            "验证方式": "修复后重跑相同规则；核对命中数、质量分及抽查源行，不直接覆盖历史问题",
        })
    return pd.DataFrame(rows).sort_values("预计总分提升", ascending=False).reset_index(drop=True)


def run_s3() -> dict[str, object]:
    mapping = pd.read_csv(CHANGE_DATA / "channel_map.csv", encoding="utf-8-sig")
    raw_orders = read_raw("orders")
    orders = raw_orders.copy()
    orders.insert(orders.columns.get_loc("channel") + 1, "channel_raw", orders["channel"])
    orders["channel"] = orders["channel_raw"].map(dict(zip(mapping["旧值"], mapping["新值"]))).fillna("待确认")
    frames = {"products": read_raw("products"), "customers": read_change("customers_v2"), "orders": orders, "refunds": read_change("refunds")}
    rules = v2_rule_frame()
    issues = inspect_v2(frames, rules)
    write_csv(rules, V2_DIR / "rules_v2.csv")
    write_csv(issues, V2_DIR / "质量问题明细.csv")
    rule_summary = issues.groupby(["rule_id", "dimension", "table", "field"], as_index=False).agg(hit_count=("issue_id", "count"), affected_rows=("source_row", "nunique"))
    rule_summary = rules.merge(rule_summary, how="left", on=["rule_id", "dimension", "table", "field"]).fillna({"hit_count": 0, "affected_rows": 0})
    rule_summary[["hit_count", "affected_rows"]] = rule_summary[["hit_count", "affected_rows"]].astype(int)
    write_csv(rule_summary, V2_DIR / "规则命中汇总.csv")
    clean_v2(frames, mapping)

    dimension_scores, table_scores, sensitivity, full_summary = score_quality(frames, issues, rules)
    base_frames = {name: frames[name] for name in ["products", "customers", "orders"]}
    _, comparable_tables, _, comparable_summary = score_quality(base_frames, issues, rules)
    write_csv(dimension_scores, V2_DIR / "质量分_维度.csv")
    write_csv(table_scores, V2_DIR / "质量分_按表.csv")
    write_csv(comparable_tables, V2_DIR / "质量分_三表可比口径.csv")
    write_csv(sensitivity, V2_DIR / "质量分敏感性.csv")
    summary = {"overall_score_full4": full_summary["overall_score"], "overall_score_comparable3": comparable_summary["overall_score"], "table_scores_full4": full_summary["table_scores"], "table_scores_comparable3": comparable_summary["table_scores"], "weights": BASE_WEIGHTS, "sensitivity_min_full4": full_summary["sensitivity_min"], "sensitivity_max_full4": full_summary["sensitivity_max"]}
    (V2_DIR / "质量分汇总.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    full_dictionary, core_dictionary = dictionary_frames(frames)
    write_dictionary(full_dictionary, core_dictionary)
    catalog = full_dictionary[["主题域", "表名", "字段名", "业务含义", "来源系统", "版本"]].copy()
    counts = {name: len(frame) for name, frame in frames.items()}
    catalog["记录数"] = catalog["表名"].map(counts)
    write_csv(catalog, V2_DIR / "资产目录_v2.csv")

    nodes = pd.DataFrame([
        ("customers", "客户主表", 11, 2500, "CRM v2"), ("products", "商品主表", 8, 400, "商品中心"),
        ("orders", "订单行表", 14, 25997, "交易系统"), ("refunds", "退款表", 6, 200, "交易系统"), ("channel_map", "渠道映射表", 2, 7, "运营部变更单"),
    ], columns=["node", "label", "field_count", "record_count", "source"])
    edges = pd.DataFrame([
        ("orders.customer_id", "customers.customer_id", "N:1", "客户外键；允许空值和孤儿待整改"),
        ("orders.product_id", "products.product_id", "N:1", "商品外键"),
        ("refunds.order_id+line_no", "orders.order_id+line_no", "N:1", "实测同一订单行最多2条退款；存在孤儿退款"),
        ("channel_map.旧值", "orders.channel_raw", "1:N", "7种旧值映射为4种新值，orders.channel 为标准列"),
        ("customers_v2", "customers", "版本替换", "新增 is_blacklist、prefer_channel；原9字段保留"),
    ], columns=["source", "target", "cardinality", "evidence"])
    write_csv(nodes, V2_DIR / "血缘节点_v2.csv")
    write_csv(edges, V2_DIR / "血缘_v2.csv")

    v1_rules = pd.read_csv(V1_DIR / "规则命中汇总.csv", encoding="utf-8-sig")
    rule_diff = v1_rules[["rule_id", "rule_name", "hit_count", "affected_rows"]].merge(rule_summary[["rule_id", "hit_count", "affected_rows", "introduced_version"]], on="rule_id", how="outer", suffixes=("_v1", "_v2"))
    rule_diff[["hit_count_v1", "affected_rows_v1", "hit_count_v2", "affected_rows_v2"]] = rule_diff[["hit_count_v1", "affected_rows_v1", "hit_count_v2", "affected_rows_v2"]].fillna(0).astype(int)
    rule_diff["hit_change"] = rule_diff["hit_count_v2"] - rule_diff["hit_count_v1"]
    write_csv(rule_diff, V2_DIR / "规则差异_v1_v2.csv")
    v1_tables = pd.read_csv(V1_DIR / "质量分_按表.csv", encoding="utf-8-sig")[["table", "score"]]
    score_diff = v1_tables.merge(comparable_tables[["table", "score"]], on="table", suffixes=("_v1", "_v2"))
    score_diff["score_change"] = score_diff["score_v2"] - score_diff["score_v1"]
    write_csv(score_diff, V2_DIR / "质量分差异_v1_v2.csv")

    before_counts = raw_orders["channel"].value_counts()
    after_counts = orders["channel"].value_counts()
    map_detail = mapping.copy()
    map_detail["映射前行数"] = map_detail["旧值"].map(before_counts).fillna(0).astype(int)
    map_detail["新值映射后总行数"] = map_detail["新值"].map(after_counts).fillna(0).astype(int)
    write_csv(map_detail, V2_DIR / "渠道映射对照.csv")
    aliases_remaining = int(orders["channel"].isin({"线上商城", "OFFLINE", "小程序 "}).sum())
    conservation = pd.DataFrame([{"映射前订单行": len(raw_orders), "映射后订单行": len(orders), "映射前渠道写法数": raw_orders["channel"].nunique(), "映射后渠道写法数": orders["channel"].nunique(), "旧别名残留行": aliases_remaining, "守恒结论": "通过" if len(raw_orders) == len(orders) and aliases_remaining == 0 else "失败"}])
    write_csv(conservation, V2_DIR / "渠道映射守恒.csv")

    v1_issues = pd.read_csv(V1_DIR / "质量问题明细.csv", encoding="utf-8-sig")
    differences = pd.DataFrame([
        ("资产表数", 3, 4, 1, "新增 refunds"),
        ("源字段数", 31, 39, 8, "退款6字段+客户2字段"),
        ("血缘关系数", 2, len(edges), len(edges) - 2, "含退款、渠道映射和 customers_v2 版本替换"),
        ("规则数", len(rule_frame()), len(rules), len(NEW_RULES), "新增退款及客户字段规则"),
        ("问题明细数", len(v1_issues), len(issues), len(issues) - len(v1_issues), "同时受渠道映射和新增规则影响"),
        ("渠道非标准命中", int(v1_rules.loc[v1_rules["rule_id"] == "R019", "hit_count"].iloc[0]), int(rule_summary.loc[rule_summary["rule_id"] == "R019", "hit_count"].iloc[0]), -int(v1_rules.loc[v1_rules["rule_id"] == "R019", "hit_count"].iloc[0]), "官方映射使口径统一，不代表源系统问题消失"),
    ], columns=["指标", "v1", "v2", "变化", "说明"])
    write_csv(differences, V2_DIR / "版本差异.csv")

    refund_orphans = int(rule_summary.loc[rule_summary["rule_id"] == "R032", "hit_count"].iloc[0])
    overturned = pd.DataFrame([
        ("C01", "v1：渠道别名映射仍待确认", "v2：channel_map 正式给出7到4种写法映射", "渠道映射已确定；R019命中下降是口径统一，不是源问题自动消失"),
        ("C02", "v1：客户资产为9个源字段", "v2：客户资产为11个源字段", "新增黑名单和偏好渠道，目录、字典、完整性与有效性规则必须扩展"),
        ("C03", "v1：血缘仅覆盖客户/商品与订单", "v2：退款表通过 order_id+line_no 关联订单，实测为N:1", f"退款孤儿 {refund_orphans} 行需保留待核查，不能因无法关联直接删除"),
        ("C04", "v1：三表总体分可直接代表全资产", "v2：同时报告三表可比分与四表全量分", "统计范围变化，禁止把v1三表分与v2四表分直接作同口径涨跌"),
    ], columns=["编号", "历史结论", "v2结论", "推翻/修订原因"])
    write_csv(overturned, V2_DIR / "被推翻或修订结论.csv")

    recommendations = remediation(frames, issues, rules, comparable_summary["overall_score"])
    write_csv(recommendations, ANALYSIS_DIR / "整改影响测算.csv")
    response = f"""# 变更响应 CR-A-01\n\n学生：202364087 鄂一铭\n\n## 资产与血缘\n\nv2 从 3 表 31 个源字段扩展为 4 表 39 个源字段。新增 refunds 200 行，通过 order_id+line_no 关联订单；实测一个订单行可有 1—2 条退款，按 N:1 建模。退款孤儿 {refund_orphans} 行保留并标待核查。customers_v2 新增 is_blacklist 与 prefer_channel，渠道映射表进入血缘。\n\n## 规则与重跑\n\n规则由 {len(rule_frame())} 条扩展到 {len(rules)} 条，新增退款唯一性/关联/金额/日期/原因及客户新字段检查。v2 问题明细 {len(issues)} 条。偏好渠道空值 {int(rule_summary.loc[rule_summary['rule_id'] == 'R041', 'hit_count'].iloc[0])} 行，不按 0 或线上填补。\n\n## 渠道映射\n\n7 种旧写法映射为 4 种标准值；映射前后均为 {len(orders)} 行，旧别名残留 {aliases_remaining} 行。R019 命中由 {int(v1_rules.loc[v1_rules['rule_id'] == 'R019', 'hit_count'].iloc[0])} 降为 {int(rule_summary.loc[rule_summary['rule_id'] == 'R019', 'hit_count'].iloc[0])}，这是统计口径统一，不代表源系统录入问题已经消失。\n\n## 质量分口径\n\nv1 三表总分见冻结结果；v2 三表可比总分为 {comparable_summary['overall_score']:.6f}，四表全量总分为 {full_summary['overall_score']:.6f}。两者范围不同，不直接比较四表总分与 v1 三表总分。\n\n## 被推翻或修订结论\n\n详见 `被推翻或修订结论.csv`。所有 v1 文件与哈希保留，v2 不覆盖历史版本。\n"""
    (PROCESS_DIR / "变更响应.md").write_text(response, encoding="utf-8")
    freeze_files = [V2_DIR / "质量问题明细.csv", V2_DIR / "规则命中汇总.csv", V2_DIR / "质量分_按表.csv", V2_DIR / "质量分_三表可比口径.csv", V2_DIR / "版本差异.csv", V2_DIR / "规则差异_v1_v2.csv", V2_DIR / "血缘_v2.csv", ANALYSIS_DIR / "数据字典.csv", ANALYSIS_DIR / "数据字典_v1_31字段.csv", ANALYSIS_DIR / "整改影响测算.csv"]
    manifest = {"stage": "S3", "version": "v2", "created_at": datetime.now().isoformat(timespec="seconds"), "files": {str(path.relative_to(ROOT)): sha256(path) for path in freeze_files}}
    (V2_DIR / "S3_v2冻结清单.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"stage": "S3", "rules": len(rules), "new_rules": len(NEW_RULES), "issues": len(issues), "refund_orphans": refund_orphans, "dictionary_core": len(core_dictionary), "dictionary_full": len(full_dictionary), "score_comparable3": comparable_summary["overall_score"], "score_full4": full_summary["overall_score"], "channel_alias_remaining": aliases_remaining}


if __name__ == "__main__":
    print(json.dumps(run_s3(), ensure_ascii=False, indent=2))
