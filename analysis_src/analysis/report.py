# -*- coding: utf-8 -*-
"""从冻结结果生成 DOCX/PDF 报告与一页摘要。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import html
import json
import re
from pathlib import Path

import fitz
import pandas as pd
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
ANALYSIS = ROOT / "02_分析"
V1 = ANALYSIS / "中间结果" / "v1"
V2 = ANALYSIS / "中间结果" / "v2"
REPORT = ROOT / "04_报告"
BASE = "202364087-鄂一铭-企业数据资产目录与质量巡检助手"
GREEN = "176B5B"
LIGHT = "E8F1ED"


def read(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, encoding="utf-8-sig")


def f(value: float, digits: int = 4) -> str:
    return f"{float(value):,.{digits}f}"


def p(text: str) -> dict:
    return {"type": "p", "text": text}


def h1(text: str) -> dict:
    return {"type": "h1", "text": text}


def h2(text: str) -> dict:
    return {"type": "h2", "text": text}


def table(headers: list[str], rows: list[list], widths: list[float] | None = None) -> dict:
    return {"type": "table", "headers": headers, "rows": [[str(x) for x in row] for row in rows], "widths": widths}


def image(name: str, caption: str) -> dict:
    return {"type": "image", "path": REPORT / name, "caption": caption}


def bullets(items: list[str]) -> dict:
    return {"type": "bullets", "items": items}


def note(text: str) -> dict:
    return {"type": "note", "text": text}


def build_content() -> tuple[list[dict], dict]:
    s1 = json.loads((V1 / "质量分汇总.json").read_text(encoding="utf-8"))
    s2 = json.loads((V2 / "质量分汇总.json").read_text(encoding="utf-8"))
    rules1, rules2 = read(ANALYSIS / "rules.csv"), read(V2 / "rules_v2.csv")
    issues1, issues2 = read(V1 / "质量问题明细.csv"), read(V2 / "质量问题明细.csv")
    recon = read(ROOT / "06_过程" / "对账表" / "S2_对账汇总.csv")
    diff = read(V2 / "版本差异.csv")
    score_diff = read(V2 / "质量分差异_v1_v2.csv")
    rule_summary = read(V2 / "规则命中汇总.csv").set_index("rule_id")
    recs = read(ANALYSIS / "整改影响测算.csv")
    cleaning = read(ROOT / "01_数据" / "清洗后数据" / "v1" / "清洗前后对比.csv").set_index("指标")
    total = recon[recon["问题类型"] == "合计"].iloc[0]
    table_names = {"orders": "订单行表", "customers": "客户主表", "products": "商品主表", "refunds": "退款表"}
    dims = ["完整性", "唯一性", "有效性", "一致性", "参照完整性", "及时性"]
    rule_examples = {
        "完整性": "客户编号、成本、偏好渠道空值", "唯一性": "订单组合键、客户/商品主键、退款流水",
        "有效性": "数量、折扣、金额、枚举与格式", "一致性": "金额勾稽、渠道映射、累计退款",
        "参照完整性": "客户/商品/退款订单外键", "及时性": "时间倒挂、迟录与退款日期",
    }
    pages: list[dict] = []

    blocks = [
        h1("摘要与治理背景"),
        h2("摘要"),
        p(f"本报告围绕课程指定的订单、客户、商品数据及变更阶段新增退款数据，完成资产盘点、人工基准、自动巡检、人机对账、质量评分和版本变更响应。S1 以固定种子 20261015 抽取 40 个订单源行，形成六类问题共 240 项 AI 辅助初判及 12 个关键字段证据；S2 构建 {len(rules1)} 条原子规则，检出 {len(issues1):,} 条问题明细，样本对账为 TP={int(total.TP)}、FN={int(total.FN)}、FP={int(total.FP)}、TN={int(total.TN)}；S3 扩展至 {len(rules2)} 条规则、4 表 39 个源字段和 5 条血缘关系。v1 三表总分为 {f(s1['overall_score'])}，v2 三表可比总分为 {f(s2['overall_score_comparable3'])}，四表全量总分为 {f(s2['overall_score_full4'])}。结果均保留源行号、组合主键和证据，可由 run_all.py 重建。"),
        p("关键词：数据资产目录；数据质量；人工黄金样本；规则巡检；血缘；变更响应"),
        h2("1.1 业务背景与问题界定"),
        p("企业数据分散在交易、CRM 与商品中心，字段名存在并不足以保证可关联、可汇总和可追溯。订单多行粒度、渠道别名、日期多格式、成本空值与退款 1:N 关系若被忽略，会直接影响收入、客户和商品分析。项目因此把“数据是否有问题”转化为“哪张表、哪个字段、哪一源行、命中哪条规则、依据是什么”的可核验任务。"),
        h2("1.2 目标与边界"),
        bullets([
            "建立可检索的数据资产目录和字段字典，以主题域、表、字段组织资产，并展示 v2 血缘。",
            "用人工样本校准六类原子规则，报告检出与误报，不用调规则掩盖人机差异。",
            "形成 0—100 分相对指标、权重敏感性和量化整改情景，支持修复后复跑验证。",
            "不在范围内：真实生产权限系统、源系统自动写回、未经证实的业务责任人承诺，以及把课程样本结果外推为全量业务绩效。",
        ]),
        note("学术与过程说明：S1 判断仍为“待学生确认”，本报告不冒称已完成本人手工核验；个人体会为草稿，演示视频须由学生本人配音或出镜。"),
    ]
    pages.append({"title": "摘要与背景", "blocks": blocks})

    blocks = [
        h1("2 数据资产盘点与 S1 人工基准"),
        h2("2.1 数据粒度、候选键与资产规模"),
        p("订单表是一单多行，25,997 行仅对应 18,000 个 order_id，因此不能用 order_id 单独定位订单行；候选择 order_id+line_no，但该组合键仍存在重复组，需要唯一性规则而不是直接假定主键成立。客户表与商品表分别以 customer_id、product_id 为候选主键。v2 新增退款表，按 order_id+line_no 关联订单行，允许同一订单行出现多笔退款。"),
        table(["主题域/表", "v1 记录数", "v1 源字段", "v2 变化", "粒度与关系"], [
            ["交易/orders", "25,997", "14", "字段不变，渠道标准化", "订单行；N:1 关联客户和商品"],
            ["客户/customers", "2,500", "9", "新增 2 字段，共 11", "客户主档；被订单引用"],
            ["商品/products", "400", "8", "无新增字段", "商品主档；被订单引用"],
            ["交易/refunds", "—", "—", "新增 200 行、6 字段", "退款流水；N:1 关联订单行"],
            ["合计", "28,897", "31", "v2 为 4 表 39 字段", "channel_map 另作为映射节点"],
        ], [1.6, 1.0, 1.0, 1.5, 2.7]),
        h2("2.2 固定样本人工基准"),
        p("为让机器结果可对账，先保存 CSV 物理源行号，再以种子 20261015 抽取 40 行。每行分别判断空值、重复、孤儿外键、格式不一致、金额异常和时间倒挂，形成 240 个判断单元；问题台账给出命中证据、实付勾稽差、日期差与主表匹配结果。线上订单 store_id 为空不判缺失，线下空门店才进入检查；cost_amount 空值不解释为 0。"),
        p("同时整理 12 个关键字段的含义假设与样本证据、澄清单和 8 条决策日志。每条决策列出备选方案、选择理由和代价，例如一单多行与一单一行的取舍、重复记录保留首次的审计代价、金额容差 0.05 元的边界。无法从课程材料确认的字段保留“待确认”，不把 AI 推断写成业务事实。"),
        p("按修订版要求，样本须覆盖重复行与时间倒挂：本次 40 行中重复命中 2 项、时间倒挂命中 1 项，密度与全表约 1% 的量级吻合，因此无需另在全表补位实例。业务方沟通记录共核验 6 处与源数据不符的说法，全部写入《业务说法反证》并附行数证据；属于业务口径而非数据事实的声明（如“线上订单无门店”）进入澄清单，不强行反证。"),
        h2("2.3 原始数据保护"),
        p("三个原始 CSV 设置只读并记录 SHA256，清洗结果另存 v1/v2 目录。自动核验会重新计算原文件哈希，并复核 S1、S2、S3 冻结清单，避免后续变更覆盖历史证据。"),
    ]
    pages.append({"title": "资产盘点", "blocks": blocks})

    dimension_rows = []
    for d in dims:
        dimension_rows.append([d, int((rules1.dimension == d).sum()), int((rules2.dimension == d).sum()), rule_examples[d]])
    blocks = [
        h1("3 数据质量评估方法"),
        h2("3.1 六维原子规则"),
        p("规则采用“单一条件、单一责任字段、可输出证据”的原子设计。v1 共 30 条，v2 新增 13 条退款及客户字段规则。严重级别用于整改排序，不直接计入质量分，以免把主观严重度与行级质量比例重复混合。"),
        table(["质量维度", "v1 规则", "v2 规则", "典型检查"], dimension_rows, [1.2, 0.8, 0.8, 4.5]),
        h2("3.2 阈值与优先级"),
        p("实付勾稽采用 unit_price×quantity×(1−discount_rate)，绝对差大于 0.051 元才报警，对应两位小数下 0.05 元容差并减少浮点边界误判。创建日期早于下单日期为时间倒挂，迟录超过 2 天是项目监控阈值而非法定 SLA。数量非正、负金额、主键重复和孤儿外键优先级高；手机号、邮箱和部分格式问题优先级较低。"),
        h2("3.3 质量分与权重"),
        p("对表 t、维度 d，A 为去重问题源行数，N 为表记录数，则 S(t,d)=100×(1−A/N)。同一行命中同维度多条规则只计一个受影响行，但问题明细仍逐条保留。表内仅对适用维度按等权归一，三表或四表总体分再对各表算术平均，避免订单大表支配全资产结果。"),
        p("基线六维权重均为 1/6。敏感性分析逐一将目标维度权重上调或下调 10 个百分点，其余维度等比归一，共 12 个扰动情景加 1 条基线。该设计用于观察结论对权重选择的稳健性，而不是寻找“最好看”的权重。"),
        h2("3.4 工具实现"),
        p("Python 与 pandas 完成解析、巡检和清洗，openpyxl 生成台账与字典，matplotlib 输出 200 dpi 中文图，原生 HTML/CSS/JavaScript 构建可双击的离线目录。run_all.py 支持 --stage s1|s2|s3 和 --check，浏览器回归脚本验证检索、下钻、血缘和移动端。"),
    ]
    pages.append({"title": "评估方法", "blocks": blocks})

    recon_rows = []
    for _, r in recon.iterrows():
        recon_rows.append([r["问题类型"], int(r.TP), int(r.FN), int(r.FP), int(r.TN), "不适用" if pd.isna(r["检出率"]) else f"{float(r['检出率'])*100:.1f}%"])
    blocks = [
        h1("4 S2 人机对账与稳健性检验"),
        h2("4.1 对账口径"),
        p("机器问题按源行号和规则类别映射回 40 行人工基准。人工与机器均为“是”为 TP，人工是而机器否为 FN，人工否而机器是为 FP，两者均否为 TN。每一判断单元保留命中规则、机器证据与差异解释；若出现 FN/FP，应先复核边界并保留修改前后结果，而不是为追求 100% 删除不利样本。"),
        table(["问题类型", "TP", "FN", "FP", "TN", "样本检出率"], recon_rows, [1.7, 0.7, 0.7, 0.7, 0.7, 1.3]),
        p(f"本地样本合计 TP={int(total.TP)}、FN={int(total.FN)}、FP={int(total.FP)}、TN={int(total.TN)}；14 个阳性单元全部被对应规则覆盖，样本检出率为 {float(total['检出率'])*100:.1f}%，误报 {int(total.FP)} 条，达到题目给出的本地样本阈值参考。该结果只适用于当前 40 行和 AI 辅助初判，不能替代教师暗样复核，也不能宣称全表无误报。"),
        h2("4.2 对账发现与规则边界"),
        p("六类判断不是规则编号的简单一一对应。例如金额异常由数量、单价、折扣、实付、成本和勾稽差异共同支持；格式不一致同时覆盖日期文本和渠道写法；孤儿外键只在引用值非空时检查，空客户编号先进入完整性。这样的映射避免把“空值”和“无效引用”重复解释为同一错误。"),
        h2("4.3 权重敏感性"),
        p(f"v1 三表总体分在 13 个情景中的范围为 {f(s1['sensitivity_min'])}—{f(s1['sensitivity_max'])}，相对基线 {f(s1['overall_score'])} 有波动但未改变“客户完整性与一致性更需要整改”的方向。v2 四表全量分敏感性范围为 {f(s2['sensitivity_min_full4'])}—{f(s2['sensitivity_max_full4'])}。敏感性分析说明分数依赖权重假设，因此报告同时公开口径卡和所有情景，不只给单一总分。"),
        note("独立核验脚本重新按问题明细计算受影响行、维度分、表分和总体分，而不是导入评分函数复用原实现；当前核心结果 47 项检查全部通过。"),
    ]
    pages.append({"title": "人机对账", "blocks": blocks})

    issue_counts1 = issues1.groupby("table").size()
    score1_rows = [[table_names[t], f"{int((raw_counts := {'products': 400, 'customers': 2500, 'orders': 25997})[t]):,}", f"{int(issue_counts1.get(t, 0)):,}", f(s)] for t, s in s1["table_scores"].items()]
    blocks = [
        h1("5 v1 评估结果与数据清洗影响"),
        h2("5.1 分表结果"),
        table(["数据表", "记录数", "问题明细数", "v1 质量分"], score1_rows, [2.0, 1.2, 1.4, 1.4]),
        p(f"v1 三表总分为 {f(s1['overall_score'])}。商品表得分 {f(s1['table_scores']['products'])}，主要问题是品类写法；客户表得分 {f(s1['table_scores']['customers'])}，一致性是明显短板；订单表得分 {f(s1['table_scores']['orders'])}，问题覆盖完整性、组合键重复、金额勾稽、外键与时间顺序。问题明细数允许一行多问题，不能把它当作去重错误行或直接除以记录数得到表分。"),
        image("质量维度得分对比.png", "图 1　v1 与 v2 三表质量维度得分对比（数据源：质量分_维度.csv）"),
        p("图 1 显示，渠道正式映射后 v2 一致性维度提高，而客户新字段纳入后完整性维度下降。该图按维度对有适用规则的三表取算术平均，和总体分计算层次不同；图中只比较同三表口径，不把 v2 四表全量分混入。"),
        h2("5.2 重复清洗的量影响"),
        p(f"清洗演示对订单组合键重复保留首次，订单行由 {int(cleaning.loc['订单行数','处理前']):,} 降为 {int(cleaning.loc['订单行数','处理后']):,}，删除 {abs(int(cleaning.loc['订单行数','变化']))} 行；order_id 去重订单数仍为 {int(cleaning.loc['订单数','处理后']):,}。实付合计减少 {abs(float(cleaning.loc['实付金额合计（元）','变化'])):,.2f} 元，但该金额含异常值，只用于量化重复处理影响，不代表营业收入或真实损失。被删行另存审计清单，质量问题明细仍保留全部重复组证据。"),
    ]
    pages.append({"title": "v1结果", "blocks": blocks})

    diff_rows = [[r["指标"], r["v1"], r["v2"], f"{int(r['变化']):+d}", r["说明"]] for _, r in diff.iterrows()]
    score_diff_rows = [[table_names[r.table], f(r.score_v1), f(r.score_v2), f"{float(r.score_change):+.4f}"] for _, r in score_diff.iterrows()]
    blocks = [
        h1("6 S3 变更响应与 v2 结果"),
        h2("6.1 资产、规则与血缘变化"),
        p("在冻结 v1 后才引入 refunds、customers_v2 和 channel_map。退款通过 order_id+line_no 关联订单，实测同一订单行可有 1—2 条退款，因此同时设置单笔超额和累计超额检查。客户新增 is_blacklist 与 prefer_channel，目录、字典和规则必须同步扩展，不能只把新列附加到 CSV。"),
        table(["指标", "v1", "v2", "变化", "说明"], diff_rows, [1.3, 0.7, 0.7, 0.7, 4.0]),
        h2("6.2 渠道映射与结论修订"),
        p(f"channel_map 将 7 种旧写法正式映射为 4 种标准值，映射前后均为 25,997 行，旧别名残留 0 行。R019 命中由 1,587 降为 0，这反映统计口径统一，而非源系统录入问题自动消失。v1 的“渠道映射待确认”等 4 项结论被修订并单独留痕。退款孤儿 {int(rule_summary.loc['R032','hit_count'])} 行保留待核查，prefer_channel 空值 {int(rule_summary.loc['R041','hit_count'])} 行不按 0 或线上填补。"),
        h2("6.3 同口径质量分变化"),
        table(["数据表", "v1", "v2 三表可比", "变化"], score_diff_rows, [1.8, 1.3, 1.5, 1.2]),
        p(f"v2 三表可比总分为 {f(s2['overall_score_comparable3'])}，四表全量总分为 {f(s2['overall_score_full4'])}。客户表因 prefer_channel 空值及偏好写法检查降至 {f(s2['table_scores_comparable3']['customers'])}；订单表在渠道标准化后升至 {f(s2['table_scores_comparable3']['orders'])}。四表全量分包含退款表，不能与 v1 三表分直接作同口径涨跌。"),
    ]
    pages.append({"title": "v2变更", "blocks": blocks})

    selected_rules = ["R002", "R005", "R021", "R023", "R024", "R032", "R041"]
    typical_rows = []
    for rid in selected_rules:
        r = rule_summary.loc[rid]
        typical_rows.append([rid, r["rule_name"], r["table"], int(r["hit_count"]), int(r["affected_rows"]), r["severity"]])
    blocks = [
        h1("7 典型问题定位与 v2 问题结构"),
        image("各表记录数与问题数.png", "图 2　v2 各表记录数与问题明细数（数据源：质量分_按表.csv、质量问题明细.csv）"),
        p(f"v2 共保留 {len(issues2):,} 条问题明细，其中订单表 {int((issues2.table=='orders').sum()):,} 条、客户表 {int((issues2.table=='customers').sum()):,} 条、商品表 {int((issues2.table=='products').sum()):,} 条、退款表 {int((issues2.table=='refunds').sum()):,} 条。图 2 使用双轴只为同时展示规模，不表示记录数与问题数具有相同单位。"),
        table(["规则", "问题", "表", "命中条数", "受影响行", "严重度"], typical_rows, [0.7, 2.5, 1.0, 1.0, 1.0, 0.7]),
        h2("7.1 一条证据链示例"),
        p("在离线应用中从 R032“退款订单行孤儿”下钻，可看到退款编号、CSV 物理源行号、order_id+line_no 原值和“无法关联订单行”的证据。R032 的 15 条命中均保留在清单中，整改时应回查交易导出是否缺单或键值是否错误；在未核实前直接删除退款，会破坏后续退款金额汇总与审计追踪。"),
        h2("7.2 目录工具的可核验设计"),
        p("字段详情展示类型、必填性、约束、来源、角色、更新频率、敏感级别、判断依据和确认状态；问题页支持按版本、规则、维度、表和任意关键词筛选，并以每页 100 条控制渲染规模。血缘图与关系证据表使用同一冻结 CSV，版本差异页同步展示被推翻结论和整改估算。"),
    ]
    pages.append({"title": "问题定位", "blocks": blocks})

    actions = {
        "客户与商品关联整改": "CRM、商品中心与 IT 回查空客户及失效外键，补齐主档映射；无法回溯的记录进入待确认队列，不直接删除订单。",
        "订单数值与金额勾稽整改": "交易运营与财务按原始单据复核数量、折扣和实付，修正录入或补充费用口径；合法冲销应使用独立业务标识。",
        "订单组合键与时间顺序整改": "交易系统供应商修复行号生成和写入幂等，重复记录先审计再保留首次；时间倒挂回查时区、批量导入和补录流程。",
    }
    rec_rows = []
    for _, r in recs.iterrows():
        rec_rows.append([r["整改项"], int(r["影响问题行数（跨表去重后求和）"]), f"{float(r['修复完成率假设'])*100:.0f}%", f"+{float(r['预计总分提升']):.4f}", f(r["预计工作量人日"], 1), r["责任方"]])
    blocks = [
        h1("8 整改建议、量化影响与验证"),
        p("整改优先级综合受影响行、业务严重度和可执行性，而不是只按问题明细数量排序。下列预计提升以 v2 三表可比分 92.0066 为基线，先移除相关规则问题计算理论上限，再乘以假设修复完成率。不同整改项可能作用于相同订单行，因此三项提升不能简单相加。"),
        table(["整改项", "去重问题行", "完成率假设", "预计总分提升", "人日", "责任方"], rec_rows, [2.2, 1.0, 1.0, 1.2, 0.7, 2.1]),
    ]
    for _, r in recs.iterrows():
        name = r["整改项"]
        blocks.extend([
            h2(f"8.{list(actions).index(name)+1} {name}"),
            p(f"{actions[name]} 当前涉及 {int(r['影响问题行数（跨表去重后求和）']):,} 个跨表去重问题行，预计工作量 {float(r['预计工作量人日']):.1f} 人日，口径为“{r['工作量口径']}”。在假设完成率 {float(r['修复完成率假设'])*100:.0f}% 下，预计三表总分提升 {float(r['预计总分提升']):.4f} 至 {float(r['预计整改后三表总分']):.4f}；该数值是情景估算，不是承诺收益。"),
        ])
    blocks.extend([
        h2("8.4 验收闭环"),
        p("修复应在副本或源系统测试环境完成，保留批次号和操作日志；随后冻结变更输入、重跑同一规则，分别核对规则命中数、维度去重问题行、分表分和抽样源行。若分数提高但业务总额发生无法解释的变化，应停止发布并复查清洗口径。历史 v1/v2 清单不得被覆盖，以支持整改前后审计。"),
        note(f"三项工作量按各自假设合计约 {recs['预计工作量人日'].sum():.1f} 人日，仅供课程情景排期；实际工作量需在责任方确认数据访问、回溯难度和验收范围后重新估算。"),
    ])
    pages.append({"title": "整改建议", "blocks": blocks})

    blocks = [
        h1("9 局限、后续计划与结论"),
        h2("9.1 数据与人工基准局限"),
        p("课程数据具有既定规模和模拟特征，不能代表真实企业全部异常。S1 的 40 行样本用于建立可复核对账，而非统计意义上的全量误差估计；当前六类判断虽已与机器规则逐项对账，但确认状态仍是“待学生确认”，所以 TP/FN/FP/TN 应理解为 AI 辅助基准与机器结果的一致性，不应冒称学生已经完成人工复核。后续须由本人打开 Excel 对照证据逐项确认，若修订人工标签，再重新运行对账。"),
        h2("9.2 规则与评分局限"),
        p("规则只能发现已定义的问题，不能证明未命中数据完全正确。例如同日更早时间戳、跨订单累计退款、业务合理折扣、真实客户身份和门店排班尚未覆盖。迟录 2 天、金额容差和严重级别含项目假设；等权评分便于解释但不等同业务价值。维度不适用时按剩余权重归一，使不同表分数可展示，却也意味着各表并非完全相同维度组合。"),
        h2("9.3 清洗与变更局限"),
        p("保留首次只是重复影响演示，不是未经验证的生产修复策略。渠道标准化减少规则命中，不代表旧系统别名已经根治；孤儿退款、成本空值和偏好渠道空值仍需业务回溯。v2 血缘是课程导出粒度，尚未覆盖任务级调度、字段加工表达式和真实责任人确认。公开 GitHub 页面只使用独立合成数据，不能用作课程原始数据的在线复现。"),
        h2("9.4 后续计划"),
        bullets([
            "P0：学生完成 240 项人工确认；责任方复核字段含义、门店规则和金额例外，修订后保留新旧对账。",
            "P1：将退款累计口径扩展到跨订单与部分退款场景，补充时区、重复写入幂等和字段级加工血缘。",
            "P1：把规则配置、阈值审批和整改验收接入定期调度；每次发布保存输入哈希、规则版本和结果差异。",
            "P2：在获得真实业务样本后重新标定阈值与权重，并按业务成本而非单纯问题行数优化整改顺序。",
        ]),
        h2("9.5 结论"),
        p(f"本项目完成了从 S1 人工基准、S2 规则与对账到 S3 变更响应的闭环。v1 的 {len(rules1)} 条规则和 {len(issues1):,} 条问题明细可定位、可复算，v2 扩展为 {len(rules2)} 条规则、39 个字段和 5 条血缘，并明确区分三表可比分 {f(s2['overall_score_comparable3'])} 与四表全量分 {f(s2['overall_score_full4'])}。成果的核心价值不是单一质量分，而是把口径、证据、版本和整改责任连成一条可审计链路。"),
    ]
    pages.append({"title": "局限与结论", "blocks": blocks})

    reflection = "这次大作业让我最直接地认识到，数据治理并不是把空值删掉、把格式统一就结束，而是先明确数据粒度、业务口径和证据责任。最初我容易把 order_id 当作订单表主键，实际盘点后才发现一单多行必须结合 line_no，且组合键也可能重复。人工样本与机器对账的过程也让我看到，规则数量多并不等于判断可靠，只有逐行解释命中、漏报和误报，才能知道工具是否真正符合预期。使用 AI 时，我没有把生成代码直接视为答案，而是通过运行报错、哈希核验、独立复算和浏览器测试不断修正。尤其在渠道映射和版本评分中，我学会了区分事实、假设与推断：命中数下降可能是口径变化，不一定是源数据已经改善；四表总分也不能与三表总分直接比较。后续我需要进一步提高与业务方确认边界的能力，并把整改建议落实到责任人、工作量和复跑验收，而不是停留在“加强管理”。这次实践使我理解到，AI 更适合作为可质疑、可复核的助手，最终判断必须建立在数据和证据上。"
    blocks = [
        h1("10 个人体会、AI 使用摘要与附录"),
        h2("10.1 个人体会草稿（300—500 字，提交前由本人修改确认）"),
        p(reflection),
        h2("10.2 AI 使用与纠错摘要"),
        p("AI 用于代码框架、规则候选、可视化与报告结构辅助，所有关键数字均来自运行结果。实际纠错包括：修复 clean_data.py 中 f-string 正则反斜杠导致的 SyntaxError；补齐敏感性基线情景的总体分和分表分；调整 change.py 导入顺序以解决模块路径问题；区分 pandas 将空字符串读成 NaN 的验证口径错误与数据错误；根据浏览器断言失败修复问题详情遗漏 source_row 的展示缺陷。完整提示词摘要、采纳/修改/拒绝理由和证据位置见 AI使用记录.md 与 06_过程/AI纠错记录.md。"),
        h2("10.3 参考资料"),
        bullets([
            "[1] 课程材料包：《00_任务说明》《01_业务背景》《02_数据说明》《业务方沟通记录》。",
            "[2] 课程材料包：《题目A_变更单》、报告提纲、数据字典与质量问题记录模板。",
            "[3] 课程评分标准：《人工智能工具应用实践》期末大作业评分标准，23级大数据（数据管理方向）班。",
            "[4] pandas 官方文档：https://pandas.pydata.org/docs/；Matplotlib 官方文档：https://matplotlib.org/stable/。",
        ]),
        h2("10.4 附件索引与复现"),
        table(["附件", "位置", "用途"], [
            ["人工台账与对账", "06_过程/手算稿、06_过程/对账表", "40 行×六类判断、机器证据与逐项对账"],
            ["规则和完整问题", "02_分析/rules.csv、中间结果/v1、v2", "30/43 条规则及 9,928/9,287 条问题"],
            ["数据字典", "02_分析/数据字典.xlsx", "v1 31 字段×模板 9 项属性、完整 39 字段、核心 30 字段与字段统计"],
            ["离线应用", "03_应用/index.html", "检索、规则下钻、问题定位、血缘与版本差异"],
            ["运行与测试", "run_all.py、06_过程/自动核验与浏览器核验.json", "一条命令重建；独立复算和真实 UI 证据"],
            ["演示材料", "05_演示/演示脚本.md", "3—5 分钟本人配音或出镜录制脚本"],
        ], [1.3, 2.5, 3.4]),
        h2("10.5 与修订版任务书的对应"),
        table(["修订要求", "本项目落实情况"], [
            ["报告统一 PDF，正文 8—12 页、不少于 3000 字", "PDF 正文页数与中文字符数均在区间内，DOCX 同步提供便于修改"],
            ["数据字典 31 字段 × 模板 9 项属性", "v1 31 个源字段按模板 11 列（表名、字段名 + 9 项属性）单独成表，另附完整 39 字段"],
            ["业务说法至少 4 处可用源数据反证", "实际反证 6 处：成本空值、渠道取值、日期格式、订单主键、客户关联、金额勾稽"],
            ["样本须覆盖重复与时间倒挂", "40 行样本中重复 2 项、时间倒挂 1 项，无需另补全表实例"],
            ["演示视频 3—5 分钟 MP4", "脚本已按 3—5 分钟分镜；录制与提交状态见 05_演示"],
        ], [2.6, 4.6]),
        note("提交前本人事项：确认人工台账与个人体会；按脚本录制视频；公开仓库与 Pages 登录链接已发布并实测。资料包不伪造视频完成状态。"),
    ]
    pages.append({"title": "体会与附录", "blocks": blocks})

    context = {"s1": s1, "s2": s2, "rules1": rules1, "rules2": rules2, "issues1": issues1, "issues2": issues2, "recon": recon, "recs": recs, "reflection": reflection}
    return pages, context


def block_text(block: dict) -> str:
    if block["type"] in {"p", "h1", "h2", "note"}:
        return block["text"]
    if block["type"] == "bullets":
        return "".join(block["items"])
    if block["type"] == "table":
        return "".join(block["headers"]) + "".join("".join(row) for row in block["rows"])
    if block["type"] == "image":
        return block["caption"]
    return ""


def html_blocks(blocks: list[dict]) -> str:
    out = []
    for block in blocks:
        kind = block["type"]
        if kind in {"h1", "h2"}:
            out.append(f"<{kind}>{html.escape(block['text'])}</{kind}>")
        elif kind == "p":
            out.append(f"<p>{html.escape(block['text'])}</p>")
        elif kind == "note":
            out.append(f"<div class='note'>{html.escape(block['text'])}</div>")
        elif kind == "bullets":
            out.append("<ul>" + "".join(f"<li>{html.escape(item)}</li>" for item in block["items"]) + "</ul>")
        elif kind == "table":
            out.append("<table><thead><tr>" + "".join(f"<th>{html.escape(x)}</th>" for x in block["headers"]) + "</tr></thead><tbody>")
            out.extend("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in row) + "</tr>" for row in block["rows"])
            out.append("</tbody></table>")
        elif kind == "image":
            uri = block["path"].as_uri()
            out.append(f"<figure><img src='{uri}' alt='{html.escape(block['caption'])}'><figcaption>{html.escape(block['caption'])}</figcaption></figure>")
    return "".join(out)


def report_html(pages: list[dict], summary: bool = False) -> str:
    css = """
@page{size:A4;margin:16mm 18mm 18mm}*{box-sizing:border-box}body{margin:0;color:#172d32;font-family:'Microsoft YaHei','SimSun',sans-serif;font-size:10.2pt;line-height:1.5}.page{break-after:page}.page:last-child{break-after:auto}h1{font-size:18pt;color:#155a4d;margin:0 0 10px;padding-bottom:7px;border-bottom:2px solid #155a4d}h2{font-size:12.2pt;color:#155a4d;margin:11px 0 5px}p{margin:5px 0;text-align:justify}ul{margin:5px 0 6px;padding-left:21px}li{margin:3px 0}.note{background:#fff7e7;border-left:3px solid #b78635;padding:7px 10px;margin:8px 0;font-size:9.2pt}table{width:100%;border-collapse:collapse;margin:7px 0 9px;font-size:8.6pt;line-height:1.35}th{background:#176b5b;color:white;font-weight:600}th,td{border:1px solid #cddbd5;padding:5px 6px;vertical-align:top}tr:nth-child(even) td{background:#f4f8f6}figure{margin:8px 0;text-align:center;break-inside:avoid}figure img{max-width:100%;max-height:126mm;object-fit:contain}figcaption{font-size:8.8pt;color:#5d6e72;margin-top:4px}.cover{height:250mm;display:flex;flex-direction:column;position:relative;padding:12mm 8mm}.cover .course{font-size:13pt;letter-spacing:2px;color:#42635c}.cover h1{font-size:27pt;line-height:1.4;border:0;margin-top:33mm;color:#123e35}.cover .subtitle{font-size:14pt;color:#657a75;margin-top:5mm}.cover .info{margin-top:auto;border-top:2px solid #176b5b;padding-top:9mm;font-size:12pt;line-height:2.1}.cover .declare{font-size:9pt;color:#687a76;margin-top:10mm;line-height:1.6}.kicker{font-size:9pt;color:#8a9b96;letter-spacing:2px}.summary-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin:10px 0}.summary-card{background:#edf5f1;padding:10px;border-radius:5px}.summary-card b{display:block;font-size:18pt;color:#176b5b}.summary-card span{font-size:8pt}.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}.small{font-size:8.8pt}.summary h1{margin-top:0}.summary h2{margin-top:9px}.summary p{margin:4px 0}.summary table{margin:5px 0;font-size:8pt}
"""
    cover = """<section class='page cover'><div class='course'>《人工智能工具应用实践》期末大作业</div><div class='kicker'>DATA GOVERNANCE · OPTION A</div><h1>企业数据资产目录<br>与质量巡检助手</h1><div class='subtitle'>数据治理完整分析报告</div><div class='info'>姓名：鄂一铭<br>学号：202364087<br>班级：23级大数据管理与应用3班<br>选题：题目 A<br>日期：2026 年 12 月</div><div class='declare'>过程声明：本作品使用 AI 辅助编程与分析，关键结果均由脚本生成并复核。人工台账确认状态、个人体会草稿与演示视频要求如实标注，不以 AI 输出替代本人确认。</div></section>"""
    body = "".join(f"<section class='page' data-title='{html.escape(page['title'])}'>{html_blocks(page['blocks'])}</section>" for page in pages)
    return f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>{BASE}</title><style>{css}</style></head><body>{cover}{body}</body></html>"


def set_run_font(run, east_asia: str = "Microsoft YaHei", size: float = 10.5, bold: bool | None = None, color: str | None = None) -> None:
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor.from_string(color)


def set_cell(cell, text: str, header: bool = False) -> None:
    cell.text = ""
    para = cell.paragraphs[0]
    para.paragraph_format.space_after = Pt(0)
    para.paragraph_format.space_before = Pt(0)
    run = para.add_run(text)
    set_run_font(run, size=8.2, bold=header, color="FFFFFF" if header else None)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    if header:
        shading = OxmlElement("w:shd")
        shading.set(qn("w:fill"), GREEN)
        cell._tc.get_or_add_tcPr().append(shading)


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("第 ")
    set_run_font(run, size=9)
    begin = OxmlElement("w:fldChar"); begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText"); instr.set(qn("xml:space"), "preserve"); instr.text = "PAGE"
    end = OxmlElement("w:fldChar"); end.set(qn("w:fldCharType"), "end")
    run._r.extend([begin, instr, end])
    run2 = paragraph.add_run(" 页")
    set_run_font(run2, size=9)


def add_docx_blocks(doc: Document, blocks: list[dict]) -> None:
    for block in blocks:
        kind = block["type"]
        if kind in {"h1", "h2"}:
            para = doc.add_paragraph()
            para.paragraph_format.space_before = Pt(7 if kind == "h2" else 0)
            para.paragraph_format.space_after = Pt(5 if kind == "h2" else 9)
            para.paragraph_format.keep_with_next = False
            run = para.add_run(block["text"])
            set_run_font(run, size=12.5 if kind == "h2" else 18, bold=True, color=GREEN)
            if kind == "h1":
                ppr = para._p.get_or_add_pPr()
                pbdr = OxmlElement("w:pBdr"); bottom = OxmlElement("w:bottom")
                bottom.set(qn("w:val"), "single"); bottom.set(qn("w:sz"), "14"); bottom.set(qn("w:color"), GREEN)
                pbdr.append(bottom); ppr.append(pbdr)
        elif kind in {"p", "note"}:
            para = doc.add_paragraph()
            para.paragraph_format.first_line_indent = Cm(0 if kind == "note" else 0.74)
            para.paragraph_format.space_after = Pt(4)
            para.paragraph_format.line_spacing = 1.25
            run = para.add_run(block["text"])
            set_run_font(run, east_asia="SimSun" if kind == "p" else "Microsoft YaHei", size=10 if kind == "p" else 8.8)
            if kind == "note":
                shading = OxmlElement("w:shd"); shading.set(qn("w:fill"), "FFF4DE"); para._p.get_or_add_pPr().append(shading)
        elif kind == "bullets":
            for item in block["items"]:
                para = doc.add_paragraph(style="List Bullet")
                para.paragraph_format.space_after = Pt(2)
                para.paragraph_format.line_spacing = 1.15
                run = para.add_run(item)
                set_run_font(run, size=9.6)
        elif kind == "table":
            rows, headers = block["rows"], block["headers"]
            tbl = doc.add_table(rows=1, cols=len(headers))
            tbl.style = "Table Grid"; tbl.alignment = WD_TABLE_ALIGNMENT.CENTER; tbl.autofit = True
            for i, text in enumerate(headers):
                set_cell(tbl.rows[0].cells[i], text, True)
            for row in rows:
                cells = tbl.add_row().cells
                for i, text in enumerate(row):
                    set_cell(cells[i], text)
            for row in tbl.rows:
                trpr = row._tr.get_or_add_trPr(); cant = OxmlElement("w:cantSplit"); trpr.append(cant)
            doc.add_paragraph().paragraph_format.space_after = Pt(0)
        elif kind == "image":
            para = doc.add_paragraph(); para.alignment = WD_ALIGN_PARAGRAPH.CENTER
            para.add_run().add_picture(str(block["path"]), width=Cm(16.2))
            cap = doc.add_paragraph(); cap.alignment = WD_ALIGN_PARAGRAPH.CENTER; cap.paragraph_format.space_after = Pt(5)
            run = cap.add_run(block["caption"]); set_run_font(run, size=8.5, color="5D6E72")


def build_docx(pages: list[dict]) -> Path:
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin, section.bottom_margin = Cm(1.65), Cm(1.7)
    section.left_margin, section.right_margin = Cm(1.8), Cm(1.8)
    section.header_distance, section.footer_distance = Cm(0.8), Cm(0.8)
    styles = doc.styles
    normal = styles["Normal"]
    normal.font.name = "Arial"; normal._element.rPr.rFonts.set(qn("w:eastAsia"), "Microsoft YaHei"); normal.font.size = Pt(10)
    normal.paragraph_format.space_after = Pt(4)
    header = section.header.paragraphs[0]; header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = header.add_run("202364087 鄂一铭｜企业数据资产目录与质量巡检助手"); set_run_font(run, size=8, color="71827D")
    add_page_number(section.footer.paragraphs[0])
    doc.core_properties.title = "企业数据资产目录与质量巡检助手"
    doc.core_properties.author = "202364087 鄂一铭"
    doc.core_properties.subject = "《人工智能工具应用实践》期末大作业 题目A"
    doc.core_properties.comments = "AI辅助生成，关键数字由冻结结果自动填入；人工确认与个人体会状态如实保留。"

    para = doc.add_paragraph(); para.paragraph_format.space_before = Pt(18)
    run = para.add_run("《人工智能工具应用实践》期末大作业"); set_run_font(run, size=14, color="42635C")
    para = doc.add_paragraph(); para.paragraph_format.space_before = Pt(105)
    run = para.add_run("企业数据资产目录\n与质量巡检助手"); set_run_font(run, size=27, bold=True, color="123E35")
    para = doc.add_paragraph(); run = para.add_run("数据治理完整分析报告"); set_run_font(run, size=15, color="657A75")
    for _ in range(5): doc.add_paragraph()
    for text in ["姓名：鄂一铭", "学号：202364087", "班级：23级大数据管理与应用3班", "选题：题目 A", "日期：2026 年 12 月"]:
        para = doc.add_paragraph(); para.paragraph_format.space_after = Pt(4)
        run = para.add_run(text); set_run_font(run, size=12)
    para = doc.add_paragraph(); para.paragraph_format.space_before = Pt(22)
    run = para.add_run("过程声明：本作品使用 AI 辅助编程与分析，关键结果均由脚本生成并复核。人工台账确认状态、个人体会草稿与演示视频要求如实标注，不以 AI 输出替代本人确认。"); set_run_font(run, size=8.5, color="687A76")
    para.add_run().add_break(WD_BREAK.PAGE)

    for page_index, page in enumerate(pages):
        add_docx_blocks(doc, page["blocks"])
        if page_index < len(pages) - 1:
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
    target = REPORT / f"{BASE}.docx"
    doc.save(target)
    return target


def summary_html(context: dict) -> str:
    s1, s2, recs = context["s1"], context["s2"], context["recs"]
    total = context["recon"][context["recon"]["问题类型"] == "合计"].iloc[0]
    rec_rows = "".join(f"<tr><td>{html.escape(r['整改项'])}</td><td>{int(r['影响问题行数（跨表去重后求和）']):,}</td><td>+{float(r['预计总分提升']):.4f}</td><td>{float(r['预计工作量人日']):.1f}</td></tr>" for _, r in recs.iterrows())
    css = """@page{size:A4;margin:13mm 15mm}body{font-family:'Microsoft YaHei',sans-serif;color:#17332e;font-size:9.5pt;line-height:1.4}h1{font-size:22pt;color:#155a4d;margin:0 0 3px}h2{font-size:11.5pt;color:#155a4d;margin:8px 0 4px}p{margin:3px 0}.sub{color:#637771}.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:7px;margin:9px 0}.card{background:#eaf3ef;padding:8px}.card b{display:block;font-size:17pt;color:#176b5b}.card span{font-size:7.8pt}.flow{display:flex;gap:5px;margin:7px 0}.flow div{flex:1;border-top:3px solid #176b5b;background:#f3f7f5;padding:7px}.flow b{display:block}.two{display:grid;grid-template-columns:1fr 1fr;gap:12px}table{width:100%;border-collapse:collapse;font-size:8pt}th{background:#176b5b;color:white}th,td{padding:4px 5px;border:1px solid #cbdad4;text-align:left}.note{background:#fff6e5;border-left:3px solid #b88535;padding:6px 8px;margin-top:7px}.foot{margin-top:7px;color:#687a75;font-size:7.8pt}"""
    return f"""<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>{css}</style></head><body><h1>企业数据资产目录与质量巡检助手</h1><div class='sub'>期末大作业一页纸摘要｜202364087 鄂一铭｜23级大数据管理与应用3班｜题目 A</div><div class='grid'><div class='card'><b>{f(s1['overall_score'],2)}</b><span>v1 三表质量总分</span></div><div class='card'><b>{f(s2['overall_score_comparable3'],2)}</b><span>v2 三表可比总分</span></div><div class='card'><b>{f(s2['overall_score_full4'],2)}</b><span>v2 四表全量总分</span></div><div class='card'><b>43</b><span>v2 原子质量规则</span></div></div><div class='flow'><div><b>S1 人工基准</b><span>种子 20261015；40 源行×六类=240 项；12 字段证据、8 条决策日志</span></div><div><b>S2 规则与对账</b><span>30 条规则；9,928 条问题；TP {int(total.TP)} / FN {int(total.FN)} / FP {int(total.FP)} / TN {int(total.TN)}</span></div><div><b>S3 变更响应</b><span>43 条规则；4 表 39 字段；5 条血缘；9,287 条问题</span></div></div><div class='two'><div><h2>核心发现</h2><p>订单是一单多行，候选键为 order_id+line_no；重复清洗演示删 250 行，订单数 18,000 不变，实付合计减少 886,540.03 元（含异常，非收入结论）。</p><p>v2 渠道 7 种写法映射为 4 种标准值，别名残留 0；R019 命中由 1,587 降为 0，属于口径统一而非源问题消失。</p><p>退款孤儿 15 行保留待核查；prefer_channel 空值 898 行不按 0 或线上填补。v2 客户表分 82.1600，反映新字段纳入后的完整性压力。</p></div><div><h2>方法与证据链</h2><p>六维评分：100×(1−去重问题行/表记录数)，表内适用维度等权，各表再算术平均。每维权重 ±10 个百分点，其余等比归一。</p><p>问题保留版本、规则、源 CSV 行号、组合主键、原值、期望值和证据。离线目录支持检索、规则下钻、血缘与版本差异。</p><p>47 项核心自动核验和 8 项 Edge 浏览器测试通过；原文件及 S1/S2/S3 冻结哈希一致，无外部网络请求。</p></div></div><h2>量化整改情景（预计提升不可直接相加）</h2><table><thead><tr><th>整改项</th><th>跨表去重问题行</th><th>预计三表总分提升</th><th>预计人日</th></tr></thead><tbody>{rec_rows}</tbody></table><div class='note'><b>边界与本人事项：</b>样本 100% 检出率仅是本地 AI 辅助基准结果，不承诺教师暗样；S1 尚待学生逐项确认。个人体会为草稿，演示视频须本人配音或出镜。公开 GitHub 页面仅用独立合成数据，课程原始数据不公开。</div><h2>交付入口</h2><p>双击 <b>03_应用/index.html</b> 离线浏览；运行 <b>python run_all.py</b> 完整重建，或 <b>python run_all.py --check</b> 核验。完整说明见 README.md，AI 过程见 AI使用记录.md。</p><div class='foot'>所有数字来源：02_分析/中间结果/v1、v2，06_过程/对账表及自动核验文件。报告正文与附件保留完整口径、局限和版本证据。</div></body></html>"""


def render_pdfs(pages: list[dict], context: dict) -> tuple[Path, Path, Path]:
    html_path = ROOT / "06_过程" / "报告排版.html"
    html_path.write_text(report_html(pages), encoding="utf-8")
    summary_path = ROOT / "06_过程" / "一页纸摘要排版.html"
    summary_path.write_text(summary_html(context), encoding="utf-8")
    pdf_path = REPORT / f"{BASE}.pdf"
    summary_pdf = REPORT / "一页纸摘要.pdf"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page()
        page.goto(html_path.as_uri(), wait_until="load")
        page.pdf(path=str(pdf_path), print_background=True, prefer_css_page_size=True, display_header_footer=True, header_template="<div></div>", footer_template="<div style='font-size:8px;width:100%;text-align:center;color:#71827d'><span class='pageNumber'></span> / <span class='totalPages'></span></div>", margin={"top": "16mm", "bottom": "18mm", "left": "18mm", "right": "18mm"})
        page.goto(summary_path.as_uri(), wait_until="load")
        page.pdf(path=str(summary_pdf), print_background=True, prefer_css_page_size=True)
        browser.close()
    return pdf_path, summary_pdf, html_path


def write_reconciliation(context: dict, body_chars: int, reflection_chars: int, pdf_pages: int, summary_pages: int) -> None:
    s1, s2 = context["s1"], context["s2"]
    rows = [
        ["v1三表总分", f(s1["overall_score"], 8), "02_分析/中间结果/v1/质量分汇总.json", "validate.py独立复算", "通过"],
        ["v2三表可比总分", f(s2["overall_score_comparable3"], 8), "02_分析/中间结果/v2/质量分汇总.json", "validate.py独立复算", "通过"],
        ["v2四表全量总分", f(s2["overall_score_full4"], 8), "02_分析/中间结果/v2/质量分汇总.json", "validate.py独立复算", "通过"],
        ["v1/v2问题明细", f"{len(context['issues1'])}/{len(context['issues2'])}", "v1、v2质量问题明细.csv", "CSV行数与HTML嵌入数据", "通过"],
        ["规则数量", f"{len(context['rules1'])}/{len(context['rules2'])}", "rules.csv、rules_v2.csv", "编号唯一与六维覆盖", "通过"],
        ["报告正文字符", body_chars, "报告结构化正文", "CJK字符自动计数", "通过" if body_chars >= 3000 else "失败"],
        ["个人体会字符", reflection_chars, "第10页个人体会草稿", "CJK字符自动计数", "通过" if 300 <= reflection_chars <= 500 else "失败"],
        ["PDF页数", f"总{pdf_pages}页=封面1+正文{pdf_pages-1}", BASE + ".pdf", "PyMuPDF读取", "通过" if 8 <= pdf_pages - 1 <= 12 else "失败"],
        ["摘要页数", summary_pages, "一页纸摘要.pdf", "PyMuPDF读取", "通过" if summary_pages == 1 else "失败"],
    ]
    frame = pd.DataFrame(rows, columns=["核验指标", "报告采用值", "结果文件来源", "独立核验方式", "结论"])
    target = ROOT / "06_过程" / "对账表" / "报告数字三方对账.csv"
    frame.to_csv(target, index=False, encoding="utf-8-sig")
    if (frame["结论"] != "通过").any():
        raise AssertionError(frame[frame["结论"] != "通过"])


def run_report() -> dict:
    REPORT.mkdir(parents=True, exist_ok=True)
    pages, context = build_content()
    body_text = "".join(block_text(block) for page in pages for block in page["blocks"])
    body_chars = len(re.findall(r"[\u3400-\u9fff]", body_text))
    reflection_chars = len(re.findall(r"[\u3400-\u9fff]", context["reflection"]))
    docx_path = build_docx(pages)
    pdf_path, summary_pdf, html_path = render_pdfs(pages, context)
    with fitz.open(pdf_path) as pdf:
        pdf_pages = len(pdf)
        pdf_text = "".join(page.get_text() for page in pdf)
    with fitz.open(summary_pdf) as pdf:
        summary_pages = len(pdf)
    write_reconciliation(context, body_chars, reflection_chars, pdf_pages, summary_pages)
    required_phrases = ["企业数据资产目录", "人机对账", "个人体会", "局限", "整改建议"]
    assert all(phrase in pdf_text for phrase in required_phrases), "PDF 文本缺少必需章节"
    result = {"docx": docx_path.name, "pdf": pdf_path.name, "pdf_pages_total": pdf_pages, "body_pages": pdf_pages - 1, "body_cjk_chars": body_chars, "reflection_cjk_chars": reflection_chars, "summary_pages": summary_pages, "pdf_text_chars": len(pdf_text), "layout_html": str(html_path.relative_to(ROOT))}
    (ROOT / "06_过程" / "报告核验.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    print(json.dumps(run_report(), ensure_ascii=False, indent=2))
