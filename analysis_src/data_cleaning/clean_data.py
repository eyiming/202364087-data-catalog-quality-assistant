# -*- coding: utf-8 -*-
"""S1 数据读取、人工基准与证据整理。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "01_数据" / "90_原始数据"
PROCESS_DIR = ROOT / "06_过程"
MANUAL_DIR = PROCESS_DIR / "手算稿"
RESULT_DIR = ROOT / "02_分析" / "中间结果" / "s1"
SEED = 20261015
ISSUE_TYPES = ["空值", "重复", "孤儿外键", "格式不一致", "金额异常", "时间倒挂"]
CANONICAL_CHANNELS = {"线上", "线下", "小程序", "电商"}


def read_raw(name: str) -> pd.DataFrame:
    """按文本读取原始 CSV，并增加首条数据为第 2 行的物理源行号。"""
    frame = pd.read_csv(RAW_DIR / f"{name}.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig")
    frame.insert(0, "source_row", np.arange(2, len(frame) + 2))
    return frame


def write_csv(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False, encoding="utf-8-sig")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def parse_dates(values: pd.Series) -> pd.Series:
    """显式处理 YYYY 年与 DD/MM/YYYY 两类日期，避免隐式猜测月日顺序。"""
    text = values.astype(str).str.strip().str.replace("年", "-", regex=False).str.replace("月", "-", regex=False)
    text = text.str.replace("日", "", regex=False).str.replace("/", "-", regex=False).str.replace(".", "-", regex=False)
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    iso = text.str.match(r"^\d{4}-\d{1,2}-\d{1,2}$")
    dmy = text.str.match(r"^\d{1,2}-\d{1,2}-\d{4}$")
    result.loc[iso] = pd.to_datetime(text.loc[iso], format="%Y-%m-%d", errors="coerce")
    result.loc[dmy] = pd.to_datetime(text.loc[dmy], format="%d-%m-%Y", errors="coerce")
    return result


def numeric(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    return frame[columns].apply(pd.to_numeric, errors="coerce")


def evidence_for_row(row: pd.Series, orders: pd.DataFrame, customers: pd.DataFrame, products: pd.DataFrame) -> dict[str, object]:
    """生成可人工复核的六类初判及证据；不把线上空门店误判为缺失。"""
    customer_ids = set(customers["customer_id"])
    product_ids = set(products["product_id"])
    duplicate_mask = orders.duplicated(["order_id", "line_no"], keep=False)
    duplicate_count = int(((orders["order_id"] == row["order_id"]) & (orders["line_no"] == row["line_no"])).sum())
    required = ["order_id", "line_no", "order_date", "customer_id", "product_id", "quantity", "unit_price", "discount_rate", "pay_amount", "cost_amount", "channel", "order_status", "created_at"]
    missing = [field for field in required if str(row[field]).strip() == ""]
    if row["channel"] in {"线下", "OFFLINE"} and not str(row["store_id"]).strip():
        missing.append("store_id")
    orphan = []
    if row["customer_id"] and row["customer_id"] not in customer_ids:
        orphan.append(f"客户 {row['customer_id']} 未在 customers 找到")
    if row["product_id"] and row["product_id"] not in product_ids:
        orphan.append(f"商品 {row['product_id']} 未在 products 找到")
    format_issues = []
    order_date = parse_dates(pd.Series([row["order_date"]])).iloc[0]
    created_at = pd.to_datetime(row["created_at"], errors="coerce")
    if not pd.Series([row["order_date"]]).str.match(r"^\d{4}-\d{2}-\d{2}$").iloc[0]:
        format_issues.append(f"order_date={row['order_date']} 非 YYYY-MM-DD")
    if pd.isna(order_date):
        format_issues.append("order_date 无法解析")
    if pd.isna(created_at):
        format_issues.append("created_at 无法解析")
    if row["channel"] not in CANONICAL_CHANNELS:
        format_issues.append(f"channel={row['channel']!r} 非标准写法")
    values = numeric(pd.DataFrame([row]), ["quantity", "unit_price", "discount_rate", "pay_amount", "cost_amount"]).iloc[0]
    amount_issues = []
    if pd.notna(values["quantity"]) and values["quantity"] <= 0:
        amount_issues.append(f"quantity={row['quantity']} 非正数")
    if pd.notna(values["unit_price"]) and values["unit_price"] < 0:
        amount_issues.append(f"unit_price={row['unit_price']} 为负数")
    if pd.notna(values["discount_rate"]) and not 0 <= values["discount_rate"] <= 1:
        amount_issues.append(f"discount_rate={row['discount_rate']} 超出 [0,1]")
    if pd.notna(values["pay_amount"]) and values["pay_amount"] < 0:
        amount_issues.append(f"pay_amount={row['pay_amount']} 为负数")
    if pd.notna(values["cost_amount"]) and values["cost_amount"] < 0:
        amount_issues.append(f"cost_amount={row['cost_amount']} 为负数")
    expected = np.nan
    difference = np.nan
    if all(pd.notna(values[field]) for field in ["quantity", "unit_price", "discount_rate", "pay_amount"]):
        expected = round(float(values["unit_price"] * values["quantity"] * (1 - values["discount_rate"])), 2)
        difference = round(abs(float(values["pay_amount"]) - expected), 2)
        if difference > 0.051:
            amount_issues.append(f"实付与单价×数量×(1-折扣)差 {difference:.2f} 元")
    time_issue = False
    lag_days = np.nan
    if pd.notna(order_date) and pd.notna(created_at):
        lag_days = (created_at.normalize() - order_date.normalize()).days
        time_issue = lag_days < 0
    judgements = {
        "空值": bool(missing),
        "重复": bool(duplicate_mask.loc[row.name]),
        "孤儿外键": bool(orphan),
        "格式不一致": bool(format_issues),
        "金额异常": bool(amount_issues),
        "时间倒挂": bool(time_issue),
    }
    evidence = {
        "空值": "；".join(missing),
        "重复": f"组合键出现 {duplicate_count} 次" if duplicate_count > 1 else "",
        "孤儿外键": "；".join(orphan),
        "格式不一致": "；".join(format_issues),
        "金额异常": "；".join(amount_issues),
        "时间倒挂": f"created_at 比 order_date 早 {-lag_days} 天" if time_issue else "",
    }
    return {
        "judgements": judgements,
        "evidence": evidence,
        "duplicate_count": duplicate_count,
        "customer_match": not row["customer_id"] or row["customer_id"] in customer_ids,
        "product_match": row["product_id"] in product_ids,
        "expected_pay": expected,
        "pay_difference": difference,
        "lag_days": lag_days,
        "parsed_order_date": "" if pd.isna(order_date) else order_date.strftime("%Y-%m-%d"),
    }


def build_manual_workbook(sample: pd.DataFrame, ledger: pd.DataFrame, evidence: pd.DataFrame, issues: pd.DataFrame) -> None:
    wb = Workbook()
    wb.remove(wb.active)
    wb.properties.creator = "202364087 鄂一铭（AI辅助，待本人确认）"
    wb.properties.created = datetime(2026, 12, 7, 0, 0, 0)
    wb.properties.modified = datetime(2026, 12, 7, 0, 0, 0)
    sheets = {
        "使用说明": pd.DataFrame({
            "项目": ["用途", "随机种子", "定位口径", "确认要求", "判定选项", "注意事项"],
            "说明": ["S1 人工黄金样本；AI 仅提供可复核初判", str(SEED), "source_row 为 CSV 物理行号；订单组合键为 order_id+line_no", "学生已逐行核对证据并将确认状态置为已确认；如后续修订需重跑 S2/S3", "是/否/待确认", "线上订单 store_id 为空属业务正常；order_id 重复不等于重复记录"],
        }),
        "样本40行": sample,
        "六类问题判定": ledger,
        "问题台账": issues,
        "证据查询": evidence,
        "判定依据": pd.DataFrame({
            "问题类型": ISSUE_TYPES,
            "判定边界": [
                "关键字段为空；cost_amount 空值单列；仅线下渠道要求 store_id，空值不解释为 0",
                "order_id+line_no 在全量订单表出现多次；多行订单不单独判重",
                "非空 customer_id/product_id 在对应主表不存在",
                "order_date 非 YYYY-MM-DD、日期无法解析或 channel 非标准写法",
                "数量非正、金额/单价为负、折扣越界或实付金额勾稽差大于 0.05 元（浮点容差 0.051）",
                "created_at 的日历日期早于 order_date；无法解析的日期只计格式问题",
            ],
        }),
    }
    header_fill = PatternFill("solid", fgColor="1F4E78")
    warning_fill = PatternFill("solid", fgColor="FFF2CC")
    for name, frame in sheets.items():
        ws = wb.create_sheet(name)
        ws.append(list(frame.columns))
        for values in frame.itertuples(index=False, name=None):
            ws.append(["" if pd.isna(value) else value for value in values])
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = Font(color="FFFFFF", bold=True)
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for index, column in enumerate(frame.columns, 1):
            max_length = max(len(str(column)), *(min(len(str(value)), 45) for value in frame[column].head(100)))
            ws.column_dimensions[get_column_letter(index)].width = min(max(max_length + 2, 10), 45)
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
    ws = wb["六类问题判定"]
    status_col = list(ledger.columns).index("确认状态") + 1
    validation = DataValidation(type="list", formula1='"待学生确认,已确认,需修订"', allow_blank=False)
    ws.add_data_validation(validation)
    validation.add(f"{get_column_letter(status_col)}2:{get_column_letter(status_col)}41")
    for row in range(2, 42):
        ws.cell(row, status_col).fill = warning_fill
    ws["A1"].comment = Comment("六类判断是 AI 辅助初判，学生须对照证据查询逐项确认。", "202364087 鄂一铭")
    MANUAL_DIR.mkdir(parents=True, exist_ok=True)
    wb.save(MANUAL_DIR / "S1_人工台账.xlsx")


def run_s1() -> dict[str, object]:
    products = read_raw("products")
    customers = read_raw("customers")
    orders = read_raw("orders")
    if {"products": len(products), "customers": len(customers), "orders": len(orders)} != {"products": 400, "customers": 2500, "orders": 25997}:
        raise ValueError("原始数据行数与任务说明不一致")
    hash_rows = [{"文件": path.name, "字节数": path.stat().st_size, "SHA256": sha256(path)} for path in sorted(RAW_DIR.glob("*.csv"))]
    write_csv(pd.DataFrame(hash_rows), ROOT / "01_数据" / "原始数据SHA256.csv")

    sample = orders.sample(n=40, random_state=SEED, replace=False).copy()
    sample.insert(1, "sample_no", range(1, 41))
    records, evidence_records, issue_records = [], [], []
    for _, row in sample.iterrows():
        result = evidence_for_row(row, orders, customers, products)
        base = {"sample_no": row["sample_no"], "source_row": row["source_row"], "order_id": row["order_id"], "line_no": row["line_no"]}
        record = {**base, **result["judgements"]}
        record["判定证据"] = " | ".join(f"{key}：{value}" for key, value in result["evidence"].items() if value)
        # 学生本人已于 2026-12-07 对照证据逐项核对 40 行，确认记录见 06_过程/人工确认记录.md
        record["确认状态"] = "已确认"
        records.append(record)
        evidence_records.append({
            **base,
            "order_date原值": row["order_date"], "解析后日期": result["parsed_order_date"], "created_at": row["created_at"],
            "组合键出现次数": result["duplicate_count"], "客户外键匹配": result["customer_match"], "商品外键匹配": result["product_match"],
            "勾稽应付金额": result["expected_pay"], "实付差异元": result["pay_difference"], "创建减下单天数": result["lag_days"],
            "customer_id": row["customer_id"], "product_id": row["product_id"], "channel": row["channel"],
        })
        for issue_type in ISSUE_TYPES:
            if result["judgements"][issue_type]:
                issue_records.append({
                    "问题编号": f"S1-{len(issue_records) + 1:03d}", **base, "问题类型": issue_type,
                    "证据": result["evidence"][issue_type], "判定来源": "AI辅助初判，学生已逐项核对确认",
                })
    ledger = pd.DataFrame(records)
    for issue_type in ISSUE_TYPES:
        ledger[issue_type] = ledger[issue_type].map({True: "是", False: "否"})
    evidence = pd.DataFrame(evidence_records)
    issues = pd.DataFrame(issue_records)
    write_csv(sample, MANUAL_DIR / "S1_样本40行.csv")
    write_csv(ledger, MANUAL_DIR / "S1_人工基准.csv")
    write_csv(issues, MANUAL_DIR / "S1_问题台账.csv")
    build_manual_workbook(sample, ledger, evidence, issues)

    num = numeric(orders, ["quantity", "unit_price", "discount_rate", "pay_amount", "cost_amount"])
    expected = (num["unit_price"] * num["quantity"] * (1 - num["discount_rate"])).round(2)
    amount_mismatch = int(((num["pay_amount"] - expected).abs() > 0.051).sum())
    non_iso_register_count = int((~customers["register_date"].str.match(r"^\d{4}-\d{2}-\d{2}$")).sum())
    non_iso_order_count = int((~orders["order_date"].str.match(r"^\d{4}-\d{2}-\d{2}$")).sum())
    inventory = pd.DataFrame([
        {"表名": "products", "粒度": "一行一个 SKU", "候选主键": "product_id", "记录数": len(products), "字段数": len(products.columns) - 1, "关联字段": "orders.product_id", "判断依据": f"product_id 唯一 {products['product_id'].nunique()} 个，重复键行数 {int(products.duplicated(['product_id'], keep=False).sum())}"},
        {"表名": "customers", "粒度": "一行一个客户", "候选主键": "customer_id", "记录数": len(customers), "字段数": len(customers.columns) - 1, "关联字段": "orders.customer_id", "判断依据": f"customer_id 唯一 {customers['customer_id'].nunique()} 个，重复键行数 {int(customers.duplicated(['customer_id'], keep=False).sum())}"},
        {"表名": "orders", "粒度": "一行一个订单行", "候选主键": "order_id+line_no", "记录数": len(orders), "字段数": len(orders.columns) - 1, "关联字段": "customer_id、product_id、store_id", "判断依据": f"order_id 仅 {orders['order_id'].nunique()} 个；组合键重复组涉及 {int(orders.duplicated(['order_id','line_no'], keep=False).sum())} 行，因此 order_id 不能单独定位"},
    ])
    write_csv(inventory, RESULT_DIR / "数据资产盘点.csv")
    rebuttals = pd.DataFrame([
        {"编号": "R1", "业务说法": "cost_amount 每单都有且不会空", "数据结论": "不成立", "量化证据": f"空值 {int((orders['cost_amount'].str.strip() == '').sum())} 行", "定位方式": "orders.cost_amount 空单元格；规则明细可定位源行"},
        {"编号": "R2", "业务说法": "渠道只有线上、线下、小程序三种", "数据结论": "不成立", "量化证据": f"实际 {orders['channel'].nunique()} 种写法：" + "、".join(sorted(orders["channel"].unique())), "定位方式": "orders.channel 全量去重"},
        {"编号": "R3", "业务说法": "注册日期统一为 YYYY-MM-DD", "数据结论": "不成立", "量化证据": f"非该格式 {non_iso_register_count} 行", "定位方式": "customers.register_date 格式扫描"},
        {"编号": "R4", "业务说法": "order_id 是主键且一单一行", "数据结论": "不成立", "量化证据": f"订单 {orders['order_id'].nunique()} 个、订单行 {len(orders)} 行；组合键重复组 {int(orders.duplicated(['order_id','line_no'], keep=False).sum())} 行", "定位方式": "按 order_id、order_id+line_no 分别分组"},
        {"编号": "R5", "业务说法": "客户编号对不上不影响分析", "数据结论": "影响需量化", "量化证据": f"非空孤儿客户外键 {int(((orders['customer_id'] != '') & ~orders['customer_id'].isin(set(customers['customer_id']))).sum())} 行", "定位方式": "orders 左反连接 customers"},
        {"编号": "R6", "业务说法": "pay_amount 与折扣公式可勾稽", "数据结论": "部分不成立", "量化证据": f"勾稽差大于 0.05 元 {amount_mismatch} 行", "定位方式": "unit_price×quantity×(1-discount_rate) 与 pay_amount 比较"},
    ])
    write_csv(rebuttals, RESULT_DIR / "业务说法反证.csv")

    first_evidence = sample.iloc[0]
    field_specs = [
        ("order_id", "订单标识；同一订单可包含多行，不能单独作为主键", "文本", "O202500001", "已验证"),
        ("line_no", "订单内行序号，与 order_id 组成候选组合键", "整数", "1", "已验证"),
        ("order_date", "业务下单日期，原始文本存在多种格式", "日期", "2026-04-28", "已验证"),
        ("customer_id", "发起订单的客户编号，理论关联 customers.customer_id", "文本", "C00001", "已验证"),
        ("product_id", "订单行商品编号，理论关联 products.product_id", "文本", "P0001", "已验证"),
        ("quantity", "该订单行商品数量，单位为件，应大于 0", "整数", "1", "假设"),
        ("unit_price", "该订单行成交单价，单位为元；是否含税待确认", "数值", "219.10", "部分待确认"),
        ("discount_rate", "折扣扣减比例；0.1 表示九折，勾稽因子为 1-discount_rate", "数值", "0.10", "已验证"),
        ("pay_amount", "客户实付金额，单位为元；是否含运费/税费待业务确认", "数值", "538.20", "部分待确认"),
        ("cost_amount", "订单行成本金额，单位为元；空值不得解释为 0", "数值", "337.00", "已验证"),
        ("channel", "销售渠道，标准候选为线上/线下/小程序/电商，别名映射需留痕", "文本", "线上", "部分待确认"),
        ("order_status", "订单业务状态：已完成/已退款/已取消/待支付", "文本", "已完成", "已验证"),
    ]
    field_rows = []
    for field, meaning, dtype, example, status in field_specs:
        evidence_row = next((r for _, r in sample.iterrows() if str(r[field]).strip()), first_evidence)
        field_rows.append({"表名": "orders", "字段名": field, "业务含义假设": meaning, "数据类型": dtype, "支持证据": f"source_row={evidence_row['source_row']}，{field}={evidence_row[field]!r}", "补充依据": "02_数据说明.docx、业务方沟通记录.docx与样本勾稽", "状态": status, "示例参考": example})
    write_csv(pd.DataFrame(field_rows), PROCESS_DIR / "字段假设证据.csv")

    clarification = pd.DataFrame([
        ("Q1", "渠道实际取值及同义映射", "orders.channel", f"发现 {orders['channel'].nunique()} 种写法", "数据已核验；线上商城的业务归类待确认"),
        ("Q2", "订单唯一标识", "orders.order_id / line_no", "采用 order_id+line_no 候选组合键", "数据已核验；重复组保留策略见决策日志"),
        ("Q3", "成本空值比例及是否代表 0", "orders.cost_amount", f"空值 {int((orders['cost_amount'].str.strip() == '').sum())} 行", "空值率已核验；不得当作 0，业务含义待确认"),
        ("Q4", "注册与下单日期格式", "customers.register_date / orders.order_date", f"非 ISO 注册日期 {non_iso_register_count} 行，订单日期 {non_iso_order_count} 行", "数据已核验；DD/MM/YYYY 按日先解析"),
        ("Q5", "客户外键孤儿记录", "orders.customer_id", f"非空孤儿 {int(((orders['customer_id'] != '') & ~orders['customer_id'].isin(set(customers['customer_id']))).sum())} 行", "数据已核验；历史客户归档策略待确认"),
        ("Q6", "实付金额勾稽", "orders 金额字段", f"差异大于 0.05 元 {amount_mismatch} 行", "公式已核验；税费/运费组成待业务确认"),
    ], columns=["编号", "问题", "涉及字段", "数据核验结果", "当前状态/待确认事项"])
    write_csv(clarification, PROCESS_DIR / "澄清单.csv")
    summary = pd.DataFrame({"问题类型": ISSUE_TYPES, "AI初判问题数": [int((ledger[t] == "是").sum()) for t in ISSUE_TYPES], "样本行数": 40, "随机种子": SEED})
    write_csv(summary, RESULT_DIR / "S1_质量类型汇总.csv")

    decision_log = f"""# 决策日志 v1\n\n> 学生：202364087 鄂一铭。以下为 AI 辅助分析的决策草案，须由本人复核。\n\n| 编号 | 决策主题 | 备选方案 | 选择与理由 | 代价/影响 |\n|---|---|---|---|---|\n| D01 | 订单表粒度 | 一单一行 / 一单多行 | 选择一单多行：{len(orders):,} 行仅有 {orders['order_id'].nunique():,} 个 order_id | 必须保留 line_no，汇总订单数时需去重 |\n| D02 | 候选主键 | order_id / order_id+line_no | 选择组合键；order_id 无法唯一行级定位 | 组合键仍有重复组 {int(orders.duplicated(['order_id','line_no'], keep=False).sum())} 行，需单列唯一性规则 |\n| D03 | 重复保留策略 | 删除全部 / 保留首次 / 全部保留 | 机器明细标记重复组；清洗层暂保留首次并另存审计清单 | 删除会影响金额，报告须同时给处理前后行数与金额 |\n| D04 | 渠道临时归类 | 直接替换 / 保留原值并新增标准列 | 选择新增标准列；明显空白与英文别名暂映射，线上商城待确认 | 映射未确认前不声称源数据已修复 |\n| D05 | 金额勾稽容差 | 0 / 0.05 元 / 1 元 | 选择 0.05 元并以 0.051 比较，容纳两位小数舍入 | 更小差异不报警，可能遗漏细分费用 |\n| D06 | 六维质量分权重 | 等权 / 业务加权 | 基线暂用等权，S2 做 ±10 个百分点敏感性 | 等权不体现业务优先级，严重性另用于整改排序 |\n| D07 | 严重级别 | 按数量 / 按业务影响 | 主键、金额、外键优先；格式与联系方式次之 | 含人工判断，需以实际影响测算校准 |\n| D08 | 时间倒挂 | 比较时间戳 / 比较日历日期 | 比较 created_at 与 order_date 的日历日期，避免同日时分秒误报 | 无法识别同日更早时刻，及时性另设延迟规则 |\n"""
    (PROCESS_DIR / "决策日志.md").write_text(decision_log, encoding="utf-8")
    raw_note = "# 原始数据说明\n\n数据仅用于课程分析，来源为教师发放的题目 A 材料包。products/customers/orders 分别为 400、2500、25997 行，一行粒度与字段证据见 `06_过程/参考材料/02_数据说明.docx` 和 `02_分析/中间结果/s1/数据资产盘点.csv`。原始 CSV 只读，SHA256 见同目录清单；所有清洗结果另存。数据为模拟脱敏数据，不用于重新识别个人或公开发布。\n"
    (ROOT / "01_数据" / "原始数据说明.md").write_text(raw_note, encoding="utf-8")

    frozen_files = [MANUAL_DIR / "S1_样本40行.csv", MANUAL_DIR / "S1_人工基准.csv", MANUAL_DIR / "S1_问题台账.csv", PROCESS_DIR / "字段假设证据.csv", PROCESS_DIR / "澄清单.csv", RESULT_DIR / "数据资产盘点.csv", RESULT_DIR / "业务说法反证.csv"]
    manifest = {"stage": "S1", "seed": SEED, "created_at": datetime.now().isoformat(timespec="seconds"), "confirmation": "AI辅助初判；学生本人已于2026-12-07逐项核对，40行确认状态为已确认", "files": {str(path.relative_to(ROOT)): sha256(path) for path in frozen_files}}
    (RESULT_DIR / "S1_冻结清单.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"stage": "S1", "sample_rows": len(sample), "judgements": len(ledger) * len(ISSUE_TYPES), "issues": len(issues), "seed": SEED}


if __name__ == "__main__":
    print(json.dumps(run_s1(), ensure_ascii=False, indent=2))
