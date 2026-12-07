(() => {
  "use strict";

  const DEMO_ACCOUNT = "202364087";
  const DEMO_PASSWORD_SHA256 = "6bf53e6a69bbc34d5142c641b288c639bd0916670b77ec647bad94e7a9e98d74";
  const SESSION_KEY = "dataPulse.demo.session.v1";
  const SCAN_TIME = "2026-12-07 09:30";

  const domains = [
    { id: "trade", name: "交易域", code: "TRADE", color: "#147d71", soft: "#e5f3ef", description: "订单与退款事实" },
    { id: "customer", name: "客户域", code: "CUSTOMER", color: "#477b9f", soft: "#eaf2f8", description: "客户主档与分群" },
    { id: "product", name: "商品域", code: "PRODUCT", color: "#8a6aab", soft: "#f1edf7", description: "商品与类目定义" },
    { id: "operations", name: "运营域", code: "OPERATIONS", color: "#c87942", soft: "#fff0e6", description: "渠道经营汇总" }
  ];

  const tables = [
    {
      id: "t_order", name: "订单事实表", domain: "trade", layer: "DWD", rows: 12800,
      description: "记录合成订单的核心事实与状态", version: "v1",
      fields: [
        { name: "order_id", type: "STRING", constraints: ["主键", "非空"], description: "订单唯一标识" },
        { name: "customer_id", type: "STRING", constraints: ["外键", "非空"], description: "关联客户主档标识" },
        { name: "order_date", type: "DATE", constraints: ["非空"], description: "订单业务日期" },
        { name: "order_amount", type: "DECIMAL(12,2)", constraints: ["非空"], description: "订单含税金额" },
        { name: "order_status", type: "STRING", constraints: ["非空"], description: "订单生命周期状态" }
      ]
    },
    {
      id: "t_refund", name: "退款事实表", domain: "trade", layer: "DWD", rows: 1860,
      description: "记录合成退款事实及原订单关联", version: "v2",
      fields: [
        { name: "refund_id", type: "STRING", constraints: ["主键", "非空"], description: "退款单唯一标识" },
        { name: "order_id", type: "STRING", constraints: ["外键", "非空"], description: "关联原订单标识" },
        { name: "refund_amount", type: "DECIMAL(12,2)", constraints: ["非空"], description: "实际退款金额" },
        { name: "refund_time", type: "TIMESTAMP", constraints: ["非空"], description: "退款完成时间" }
      ]
    },
    {
      id: "d_customer", name: "客户主档表", domain: "customer", layer: "DIM", rows: 3200,
      description: "沉淀合成客户统一主档与属性", version: "v1",
      fields: [
        { name: "customer_id", type: "STRING", constraints: ["主键", "非空"], description: "客户唯一标识" },
        { name: "customer_level", type: "STRING", constraints: ["非空"], description: "客户分层等级" },
        { name: "region_code", type: "STRING", constraints: ["非空"], description: "行政区域标准编码" },
        { name: "updated_at", type: "TIMESTAMP", constraints: ["非空"], description: "主档最近更新时间" }
      ]
    },
    {
      id: "d_product", name: "商品主档表", domain: "product", layer: "DIM", rows: 860,
      description: "维护合成商品类目与售价属性", version: "v1",
      fields: [
        { name: "product_id", type: "STRING", constraints: ["主键", "非空"], description: "商品唯一标识" },
        { name: "category_code", type: "STRING", constraints: ["非空"], description: "商品类目标准编码" },
        { name: "sale_price", type: "DECIMAL(12,2)", constraints: ["非空"], description: "商品标准销售价格" },
        { name: "is_active", type: "BOOLEAN", constraints: ["非空"], description: "商品是否在售" }
      ]
    },
    {
      id: "a_channel_daily", name: "渠道日汇总表", domain: "operations", layer: "ADS", rows: 365,
      description: "按日期与渠道汇总合成经营指标", version: "v1",
      fields: [
        { name: "stat_date", type: "DATE", constraints: ["联合主键"], description: "统计业务日期" },
        { name: "channel_code", type: "STRING", constraints: ["联合主键", "非空"], description: "销售渠道标准编码" },
        { name: "order_count", type: "BIGINT", constraints: ["非空"], description: "渠道订单数量" },
        { name: "gross_amount", type: "DECIMAL(16,2)", constraints: ["非空"], description: "渠道订单总金额" }
      ]
    }
  ];

  const rules = [
    { id: "R-001", name: "订单主键完整性校验", dimension: "完整性", table: "t_order", field: "order_id", description: "订单主键不允许为空", violations: 0 },
    { id: "R-002", name: "订单金额非负校验", dimension: "有效性", table: "t_order", field: "order_amount", description: "订单金额必须大于或等于 0", violations: 7 },
    { id: "R-003", name: "订单状态枚举校验", dimension: "有效性", table: "t_order", field: "order_status", description: "状态须位于预定义枚举集合", violations: 0 },
    { id: "R-004", name: "客户主键唯一性校验", dimension: "唯一性", table: "d_customer", field: "customer_id", description: "客户主档标识不允许重复", violations: 2 },
    { id: "R-005", name: "区域编码规范校验", dimension: "规范性", table: "d_customer", field: "region_code", description: "区域编码须符合六位数字格式", violations: 0 },
    { id: "R-006", name: "商品售价非负校验", dimension: "有效性", table: "d_product", field: "sale_price", description: "商品标准售价必须大于或等于 0", violations: 0 },
    { id: "R-007", name: "渠道编码完整性校验", dimension: "完整性", table: "a_channel_daily", field: "channel_code", description: "渠道汇总编码不允许为空", violations: 4 },
    { id: "R-008", name: "订单数量非负校验", dimension: "准确性", table: "a_channel_daily", field: "order_count", description: "渠道订单数量必须大于或等于 0", violations: 0 },
    { id: "R-009", name: "退款金额一致性校验", dimension: "一致性", table: "t_refund", field: "refund_amount", description: "退款金额不得超过原订单金额", violations: 2, version: "v2" },
    { id: "R-010", name: "退款时间及时性校验", dimension: "及时性", table: "t_refund", field: "refund_time", description: "退款完成后 30 分钟内更新", violations: 0, version: "v2" }
  ];

  const issues = [
    {
      id: "DQ-001", ruleId: "R-002", title: "订单金额出现负值", severity: "高", status: "待处理",
      description: "检测到订单含税金额小于 0，可能影响经营汇总口径。", count: 7,
      sample: "OD-S-1042、OD-S-1088 等合成标识", suggestion: "核查金额符号与冲销标记"
    },
    {
      id: "DQ-002", ruleId: "R-004", title: "客户主档标识重复", severity: "高", status: "处理中",
      description: "同一客户标识在主档中出现多次，破坏唯一性约束。", count: 2,
      sample: "CU-S-0318，合成重复记录 2 条", suggestion: "按主档合并策略保留最新记录"
    },
    {
      id: "DQ-003", ruleId: "R-007", title: "渠道汇总编码为空", severity: "中", status: "待处理",
      description: "部分渠道日汇总记录缺少渠道编码，无法归入标准渠道。", count: 4,
      sample: "2026-12-03 / 合成批次 S-04", suggestion: "回查渠道映射并补录编码"
    },
    {
      id: "DQ-004", ruleId: "R-009", title: "退款金额超过原订单", severity: "高", status: "待处理",
      description: "退款事实金额大于对应订单金额，跨表一致性校验未通过。", count: 2,
      sample: "RF-S-0162、RF-S-0197", suggestion: "核对原订单关联与退款币种"
    }
  ];

  const lineageNodes = {
    src_order: { title: "订单接入 · 输入源", role: "V1 既有合成订单输入源", upstream: "无", downstream: "t_order（订单事实表）" },
    src_customer: { title: "客户主数据 · 输入源", role: "V1 既有合成客户主档输入源", upstream: "无", downstream: "d_customer（客户主档表）" },
    src_product: { title: "商品资料 · 输入源", role: "V1 既有合成商品资料输入源", upstream: "无", downstream: "d_product（商品主档表）" },
    src_refund: { title: "退款接入 · V2 新增", role: "V2 新增的合成退款输入源", upstream: "无", downstream: "t_refund（退款事实表）" },
    t_order: { title: "t_order · 订单事实表", role: "整合订单、客户与退款关联，形成订单事实", upstream: "src_order_stream、d_customer、t_refund", downstream: "a_channel_daily（渠道日汇总表）" },
    t_refund: { title: "t_refund · V2 新增", role: "沉淀退款事实，并关联原订单进行一致性校验", upstream: "src_refund_stream", downstream: "t_order（订单事实表）" },
    d_customer: { title: "d_customer · 客户主档表", role: "向订单事实提供统一的客户标识", upstream: "src_customer_master", downstream: "t_order（订单事实表）" },
    d_product: { title: "d_product · 商品主档表", role: "向渠道经营汇总提供商品维度", upstream: "src_product_master", downstream: "a_channel_daily（渠道日汇总表）" },
    a_channel_daily: { title: "a_channel_daily · 渠道日汇总表", role: "汇总订单与商品维度，形成日粒度经营指标", upstream: "t_order、d_product", downstream: "经营分析看板" },
    app_dashboard: { title: "经营分析看板 · 数据应用", role: "消费渠道日汇总数据的应用端示意", upstream: "a_channel_daily", downstream: "无" }
  };

  const routes = {
    overview: "质量概览",
    catalog: "资产目录",
    dictionary: "数据字典",
    quality: "质量巡检",
    lineage: "血缘视图",
    changes: "版本差异"
  };

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
  const byId = (id) => document.getElementById(id);
  const tableById = (id) => tables.find((table) => table.id === id);
  const domainById = (id) => domains.find((domain) => domain.id === id);
  const fieldKey = (table, field) => `${table}.${field}`;
  const rulesForField = (table, field) => rules.filter((rule) => rule.table === table && rule.field === field);
  const issueForRule = (ruleId) => issues.find((issue) => issue.ruleId === ruleId);
  const failedRules = rules.filter((rule) => rule.violations > 0);
  const passedRules = rules.filter((rule) => rule.violations === 0);
  const totalFields = tables.reduce((sum, table) => sum + table.fields.length, 0);
  const totalRows = tables.reduce((sum, table) => sum + table.rows, 0);
  const totalViolations = rules.reduce((sum, rule) => sum + rule.violations, 0);
  const affectedFieldKeys = new Set(failedRules.map((rule) => fieldKey(rule.table, rule.field)));
  const passRate = Math.round((passedRules.length / rules.length) * 1000) / 10;
  let issueStatusFilter = "all";
  let toastTimer;

  function escapeHTML(value) {
    return String(value).replace(/[&<>'"]/g, (character) => ({
      "&": "&amp;", "<": "&lt;", ">": "&gt;", "'": "&#39;", '"': "&quot;"
    })[character]);
  }

  function formatNumber(value) {
    return Number(value).toLocaleString("zh-CN");
  }

  function metricCard(label, value, note, icon, color, soft) {
    return `<article class="metric-card" style="--metric-color:${color};--metric-soft:${soft}">
      <span class="metric-icon"><svg class="icon"><use href="#${icon}"/></svg></span>
      <div class="metric-copy"><p>${escapeHTML(label)}</p><b>${escapeHTML(value)}</b><small>${escapeHTML(note)}</small></div>
    </article>`;
  }

  function renderOverview() {
    byId("overview-metrics").innerHTML = [
      metricCard("数据表资产", tables.length, `${domains.length} 个主题域`, "i-catalog", "#147d71", "#e5f3ef"),
      metricCard("字段资产", totalFields, `${totalFields - affectedFieldKeys.size} 个字段无异常`, "i-book", "#477b9f", "#eaf2f8"),
      metricCard("质量规则", rules.length, `${passedRules.length} 条巡检通过`, "i-shield", "#8a6aab", "#f1edf7"),
      metricCard("异常记录", totalViolations, `分布于 ${affectedFieldKeys.size} 个字段`, "i-filter", "#c46b3d", "#fff0e6")
    ].join("");

    byId("rule-score").innerHTML = `${passRate}<small>%</small>`;
    byId("rule-score-ring").style.setProperty("--score-angle", `${passRate * 3.6}deg`);
    byId("inspection-donut").style.setProperty("--pass-angle", `${passRate * 3.6}deg`);
    byId("donut-total").textContent = rules.length;
    byId("inspection-legend").innerHTML = `
      <div><i style="background:#147d71"></i><span>巡检通过</span><b>${passedRules.length}</b><small>占比 ${passRate}%</small></div>
      <div><i style="background:#e69a6e"></i><span>发现异常</span><b>${failedRules.length}</b><small>合计 ${totalViolations} 条异常记录</small></div>`;

    byId("domain-bars").innerHTML = domains.map((domain) => {
      const domainRules = rules.filter((rule) => tableById(rule.table).domain === domain.id);
      const domainPassed = domainRules.filter((rule) => rule.violations === 0).length;
      const rate = Math.round((domainPassed / domainRules.length) * 100);
      return `<div class="domain-bar">
        <div class="domain-bar-label"><b>${domain.name}</b><small>${domainPassed}/${domainRules.length} 条通过</small></div>
        <div class="bar-track" aria-label="${domain.name}规则通过率 ${rate}%"><div class="bar-fill" style="--bar-width:${rate}%;--bar-color:${domain.color}"></div></div>
        <div class="domain-bar-value"><b>${rate}</b><small>%</small></div>
      </div>`;
    }).join("");

    byId("overview-issue-list").innerHTML = issues.map((issue) => {
      const rule = rules.find((item) => item.id === issue.ruleId);
      return `<div class="compact-issue">
        <span class="issue-severity ${issue.severity === "中" ? "issue-severity--medium" : ""}">${issue.severity}</span>
        <div><h3>${issue.title}</h3><p>${issue.id} · ${rule.dimension} · ${issue.status}</p></div>
        <code>${rule.table}.${rule.field}</code>
        <span class="issue-count">${issue.count} 条异常</span>
        <a class="section-link" href="#quality?issue=${issue.id}">问题详情<svg class="icon"><use href="#i-arrow"/></svg></a>
      </div>`;
    }).join("");
  }

  function populateFilters() {
    byId("catalog-domain").insertAdjacentHTML("beforeend", domains.map((domain) => `<option value="${domain.id}">${domain.name}</option>`).join(""));
    byId("dictionary-table").innerHTML = tables.map((table) => `<option value="${table.id}">${table.name} · ${table.id}</option>`).join("");
    const dimensions = [...new Set(rules.map((rule) => rule.dimension))];
    byId("rule-dimension").insertAdjacentHTML("beforeend", dimensions.map((dimension) => `<option value="${dimension}">${dimension}</option>`).join(""));
  }

  function renderDomainCards() {
    const selected = byId("catalog-domain").value;
    byId("domain-cards").innerHTML = domains.map((domain) => {
      const domainTables = tables.filter((table) => table.domain === domain.id);
      const fieldCount = domainTables.reduce((sum, table) => sum + table.fields.length, 0);
      return `<button class="domain-card ${selected === domain.id ? "active" : ""}" type="button" data-domain="${domain.id}" aria-pressed="${selected === domain.id}" style="--domain-color:${domain.color};--domain-soft:${domain.soft}">
        <div class="domain-card-top"><i></i><b>${domain.name}</b><small>${domain.code}</small></div>
        <div class="domain-card-stats"><b>${domainTables.length}</b><span>张表 / ${fieldCount} 个字段</span><em>${domain.description}</em></div>
      </button>`;
    }).join("");
  }

  function renderCatalog() {
    const query = byId("catalog-search").value.trim().toLowerCase();
    const domain = byId("catalog-domain").value;
    const layer = byId("catalog-layer").value;
    const filtered = tables.filter((table) => {
      const tableDomain = domainById(table.domain);
      const searchText = [table.id, table.name, table.description, table.layer, tableDomain.name, tableDomain.code,
        ...table.fields.flatMap((field) => [field.name, field.description, field.type])].join(" ").toLowerCase();
      return (!query || searchText.includes(query)) && (domain === "all" || table.domain === domain) && (layer === "all" || table.layer === layer);
    });

    const fieldCount = filtered.reduce((sum, table) => sum + table.fields.length, 0);
    byId("catalog-result-count").textContent = `匹配 ${filtered.length} 张表 / ${fieldCount} 个字段`;
    byId("catalog-empty").hidden = filtered.length !== 0;
    byId("catalog-list").hidden = filtered.length === 0;
    byId("catalog-list").innerHTML = filtered.map((table) => {
      const domainInfo = domainById(table.domain);
      const fieldChips = table.fields.map((field) => {
        const hasIssue = affectedFieldKeys.has(fieldKey(table.id, field.name));
        return `<span class="field-chip ${hasIssue ? "has-issue" : ""}">${hasIssue ? "<i></i>" : ""}${field.name}</span>`;
      }).join("");
      return `<article class="asset-card">
        <div><div class="asset-card-heading"><span class="table-symbol"><svg class="icon"><use href="#i-table"/></svg></span><div><h2>${table.name}<code>${table.id}</code></h2><p>${table.description}</p></div></div>
          <div class="asset-tags"><span class="badge badge--domain">${domainInfo.name}</span><span class="badge badge--layer">${table.layer}</span>${table.version === "v2" ? '<span class="badge badge--new">V2 新增</span>' : ""}</div></div>
        <div class="asset-fields"><p>包含 ${table.fields.length} 个字段</p><div class="field-chips">${fieldChips}</div></div>
        <div class="asset-card-side"><b>${formatNumber(table.rows)}</b><span>合成数据行</span><a class="section-link" href="#dictionary?table=${table.id}">查看字典<svg class="icon"><use href="#i-arrow"/></svg></a></div>
      </article>`;
    }).join("");
    renderDomainCards();
  }

  function renderDictionary(highlightField = "") {
    const table = tableById(byId("dictionary-table").value) || tables[0];
    const query = byId("dictionary-search").value.trim().toLowerCase();
    const filteredFields = table.fields.filter((field) => [field.name, field.type, field.description].join(" ").toLowerCase().includes(query));
    const primaryKeyCount = table.fields.filter((field) => field.constraints.some((constraint) => constraint.includes("主键"))).length;
    const tableRuleCount = rules.filter((rule) => rule.table === table.id).length;
    byId("dictionary-result-count").textContent = `显示 ${filteredFields.length} / ${table.fields.length} 个字段`;
    byId("dictionary-table-meta").innerHTML = `<div><h2>${table.name}<code>${table.id}</code></h2><p>${domainById(table.domain).name} / ${table.layer} · ${table.description} · ${formatNumber(table.rows)} 行合成数据</p></div>
      <div class="dictionary-stats"><div><b>${table.fields.length}</b><span>字段</span></div><div><b>${primaryKeyCount}</b><span>主键字段</span></div><div><b>${tableRuleCount}</b><span>关联规则</span></div></div>`;
    byId("dictionary-empty").hidden = filteredFields.length !== 0;
    byId("dictionary-body").innerHTML = filteredFields.map((field) => {
      const fieldRules = rulesForField(table.id, field.name);
      const hasIssue = fieldRules.some((rule) => rule.violations > 0);
      const qualityText = hasIssue ? `${fieldRules.filter((rule) => rule.violations > 0).length} 条异常` : fieldRules.length ? "巡检通过" : "未配置规则";
      return `<tr id="field-${table.id}-${field.name}" class="${highlightField === field.name ? "highlight-row" : ""}">
        <td><span class="field-name">${hasIssue ? '<i class="issue-pin"></i>' : ""}<code>${field.name}</code></span></td>
        <td><span class="type-tag">${field.type}</span></td>
        <td><div class="constraint-tags">${field.constraints.map((constraint) => `<span>${constraint}</span>`).join("")}</div></td>
        <td>${field.description}</td>
        <td><span class="quality-field-state ${hasIssue ? "has-issue" : ""} ${!fieldRules.length ? "unassessed" : ""}"><i></i>${qualityText}</span></td>
      </tr>`;
    }).join("");
  }

  function renderQualityMetrics() {
    byId("quality-metrics").innerHTML = [
      metricCard("规则总数", rules.length, "覆盖 7 个质量维度", "i-shield", "#147d71", "#e5f3ef"),
      metricCard("通过规则", passedRules.length, `通过率 ${passRate}%`, "i-check", "#39846d", "#e8f5ef"),
      metricCard("异常规则", failedRules.length, `${issues.length} 组问题明细`, "i-filter", "#c46b3d", "#fff0e6"),
      metricCard("异常记录", totalViolations, `扫描 ${formatNumber(totalRows)} 行资产`, "i-table", "#bd504c", "#fcecea")
    ].join("");
    byId("nav-issue-count").textContent = issues.length;
  }

  function renderRules() {
    const query = byId("rule-search").value.trim().toLowerCase();
    const status = byId("rule-status").value;
    const dimension = byId("rule-dimension").value;
    const filtered = rules.filter((rule) => {
      const result = rule.violations === 0 ? "passed" : "failed";
      const table = tableById(rule.table);
      const searchText = [rule.id, rule.name, rule.description, rule.dimension, rule.table, rule.field, table.name].join(" ").toLowerCase();
      return (!query || searchText.includes(query)) && (status === "all" || result === status) && (dimension === "all" || rule.dimension === dimension);
    });
    byId("rule-result-count").textContent = `${filtered.length} / ${rules.length} 条规则`;
    byId("rules-empty").hidden = filtered.length !== 0;
    byId("rules-body").innerHTML = filtered.map((rule) => {
      const table = tableById(rule.table);
      const passed = rule.violations === 0;
      return `<tr>
        <td><div class="rule-cell"><span class="rule-number">${rule.id}</span><div><h3>${rule.name}${rule.version === "v2" ? ' <span class="badge badge--new">V2</span>' : ""}</h3><p>${rule.description}</p></div></div></td>
        <td><span class="dimension-tag">${rule.dimension}</span></td>
        <td class="target-cell"><code>${rule.table}.${rule.field}</code><small>${table.name}</small></td>
        <td class="number-cell">${formatNumber(table.rows)}</td>
        <td class="number-cell ${passed ? "" : "has-errors"}">${rule.violations}</td>
        <td><span class="status-badge status-badge--${passed ? "passed" : "failed"}">${passed ? "通过" : "异常"}</span></td>
      </tr>`;
    }).join("");
  }

  function renderIssues(highlightIssue = "") {
    const filtered = issues.filter((issue) => issueStatusFilter === "all" || issue.status === issueStatusFilter);
    byId("issues-empty").hidden = filtered.length !== 0;
    byId("issue-list").innerHTML = filtered.map((issue) => {
      const rule = rules.find((item) => item.id === issue.ruleId);
      return `<article id="issue-${issue.id}" class="issue-card ${highlightIssue === issue.id ? "highlight-card" : ""}">
        <div class="issue-card-top"><span class="issue-id">${issue.id}</span><span class="badge badge--layer">${issue.severity}风险</span><span class="issue-status">${issue.status}</span></div>
        <h3>${issue.title}</h3><p>${issue.description}</p>
        <div class="issue-location"><svg class="icon"><use href="#i-book"/></svg>${rule.table}.${rule.field}<span>·</span>${rule.id}</div>
        <dl><div><dt>合成样本标识</dt><dd title="${issue.sample}">${issue.sample}</dd></div><div><dt>治理建议</dt><dd title="${issue.suggestion}">${issue.suggestion}</dd></div><div><dt>检测时间</dt><dd>${SCAN_TIME}</dd></div><div><dt>质量维度</dt><dd>${rule.dimension} / ${rule.name}</dd></div></dl>
        <div class="issue-card-footer"><span>${issue.count} 条异常记录</span><button class="button button--ghost" type="button" data-locate-table="${rule.table}" data-locate-field="${rule.field}">定位到字段<svg class="icon"><use href="#i-arrow"/></svg></button></div>
      </article>`;
    }).join("");
  }

  function selectLineageNode(nodeId) {
    $$(".lineage-node").forEach((node) => {
      const selected = node.dataset.node === nodeId;
      node.classList.toggle("selected", selected);
      node.setAttribute("aria-pressed", String(selected));
    });
    const detail = byId("lineage-detail");
    const node = lineageNodes[nodeId];
    if (!node) {
      detail.innerHTML = '<span class="lineage-detail-icon"><svg class="icon"><use href="#i-lineage"/></svg></span><div><b>选择一个血缘节点</b><p>点击或聚焦后按 Enter，可查看该节点的角色与上下游关系。</p></div>';
      return;
    }
    detail.innerHTML = `<span class="lineage-detail-icon"><svg class="icon"><use href="#i-lineage"/></svg></span><div><b>${node.title}</b><p>${node.role}<br>上游：${node.upstream}　·　下游：${node.downstream}</p></div>`;
  }

  function parseLocation() {
    const rawHash = window.location.hash.replace(/^#\/?/, "");
    const queryIndex = rawHash.indexOf("?");
    const hashRoute = queryIndex >= 0 ? rawHash.slice(0, queryIndex) : rawHash;
    const hashQuery = queryIndex >= 0 ? rawHash.slice(queryIndex + 1) : "";
    const search = new URLSearchParams(window.location.search);
    const queryRoute = search.get("view") || "";
    const route = routes[hashRoute] ? hashRoute : routes[queryRoute] ? queryRoute : "overview";
    const params = hashQuery ? new URLSearchParams(hashQuery) : routes[queryRoute] ? search : new URLSearchParams();
    return { route, params };
  }

  function renderRoute() {
    if (byId("app-view").hidden) return;
    const { route, params } = parseLocation();
    $$(".page").forEach((page) => { page.hidden = page.dataset.page !== route; });
    $$("[data-route]").forEach((link) => {
      const active = link.dataset.route === route;
      link.classList.toggle("active", active);
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
    byId("breadcrumb").textContent = `${["overview", "quality"].includes(route) ? "工作台" : ["lineage", "changes"].includes(route) ? "演进追踪" : "资产管理"} / ${routes[route]}`;
    document.title = `${routes[route]} · 数脉数据资产演示`;

    if (route === "catalog") {
      const requestedDomain = params.get("domain");
      if (domainById(requestedDomain)) byId("catalog-domain").value = requestedDomain;
      const requestedQuery = params.get("q");
      if (requestedQuery !== null) byId("catalog-search").value = requestedQuery;
      renderCatalog();
    }
    if (route === "dictionary") {
      const requestedTable = params.get("table");
      if (tableById(requestedTable)) byId("dictionary-table").value = requestedTable;
      const requestedQuery = params.get("q");
      if (requestedQuery !== null) byId("dictionary-search").value = requestedQuery;
      const field = params.get("field") || "";
      renderDictionary(field);
      if (field) requestAnimationFrame(() => {
        const row = byId(`field-${byId("dictionary-table").value}-${field}`);
        if (row) row.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
    if (route === "quality") {
      const issue = params.get("issue") || "";
      if (issue) {
        issueStatusFilter = "all";
        $$("[data-issue-status]").forEach((button) => button.classList.toggle("active", button.dataset.issueStatus === "all"));
      }
      renderRules();
      renderIssues(issue);
      if (issue) requestAnimationFrame(() => {
        const card = byId(`issue-${issue}`);
        if (card) card.scrollIntoView({ behavior: "smooth", block: "center" });
      });
    }
    if (route === "lineage") selectLineageNode(params.get("node") || "");
    closeMenu();
    if (!params.get("field") && !params.get("issue")) window.scrollTo({ top: 0, behavior: "auto" });
  }

  function navigate(hash) {
    if (window.location.hash === hash) renderRoute();
    else window.location.hash = hash;
  }

  function showToast(message) {
    clearTimeout(toastTimer);
    byId("toast").textContent = message;
    byId("toast").classList.add("show");
    toastTimer = setTimeout(() => byId("toast").classList.remove("show"), 2400);
  }

  function openMenu() {
    byId("sidebar").classList.add("open");
    byId("menu-overlay").hidden = false;
    byId("open-menu").setAttribute("aria-expanded", "true");
  }

  function closeMenu() {
    byId("sidebar").classList.remove("open");
    byId("menu-overlay").hidden = true;
    byId("open-menu").setAttribute("aria-expanded", "false");
  }

  function utf8Bytes(text) {
    if (window.TextEncoder) return new TextEncoder().encode(text);
    const encoded = encodeURIComponent(text);
    const bytes = [];
    for (let index = 0; index < encoded.length; index += 1) {
      if (encoded[index] === "%") {
        bytes.push(parseInt(encoded.slice(index + 1, index + 3), 16));
        index += 2;
      } else bytes.push(encoded.charCodeAt(index));
    }
    return new Uint8Array(bytes);
  }

  function sha256Fallback(text) {
    const constants = [
      0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
      0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
      0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
      0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
      0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
      0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
      0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
      0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2
    ];
    const hash = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
    const bytes = utf8Bytes(text);
    const bitLength = bytes.length * 8;
    const paddedLength = Math.ceil((bytes.length + 9) / 64) * 64;
    const padded = new Uint8Array(paddedLength);
    padded.set(bytes);
    padded[bytes.length] = 0x80;
    const highBits = Math.floor(bitLength / 4294967296);
    const lowBits = bitLength >>> 0;
    for (let offset = 0; offset < 4; offset += 1) {
      padded[paddedLength - 8 + offset] = (highBits >>> ((3 - offset) * 8)) & 0xff;
      padded[paddedLength - 4 + offset] = (lowBits >>> ((3 - offset) * 8)) & 0xff;
    }
    const rotateRight = (value, amount) => (value >>> amount) | (value << (32 - amount));
    const words = new Uint32Array(64);

    for (let block = 0; block < paddedLength; block += 64) {
      for (let index = 0; index < 16; index += 1) {
        const offset = block + index * 4;
        words[index] = ((padded[offset] << 24) | (padded[offset + 1] << 16) | (padded[offset + 2] << 8) | padded[offset + 3]) >>> 0;
      }
      for (let index = 16; index < 64; index += 1) {
        const sigma0 = rotateRight(words[index - 15], 7) ^ rotateRight(words[index - 15], 18) ^ (words[index - 15] >>> 3);
        const sigma1 = rotateRight(words[index - 2], 17) ^ rotateRight(words[index - 2], 19) ^ (words[index - 2] >>> 10);
        words[index] = (words[index - 16] + sigma0 + words[index - 7] + sigma1) >>> 0;
      }
      let [a, b, c, d, e, f, g, h] = hash;
      for (let index = 0; index < 64; index += 1) {
        const sum1 = rotateRight(e, 6) ^ rotateRight(e, 11) ^ rotateRight(e, 25);
        const choice = (e & f) ^ (~e & g);
        const temp1 = (h + sum1 + choice + constants[index] + words[index]) >>> 0;
        const sum0 = rotateRight(a, 2) ^ rotateRight(a, 13) ^ rotateRight(a, 22);
        const majority = (a & b) ^ (a & c) ^ (b & c);
        const temp2 = (sum0 + majority) >>> 0;
        h = g; g = f; f = e; e = (d + temp1) >>> 0;
        d = c; c = b; b = a; a = (temp1 + temp2) >>> 0;
      }
      hash[0] = (hash[0] + a) >>> 0;
      hash[1] = (hash[1] + b) >>> 0;
      hash[2] = (hash[2] + c) >>> 0;
      hash[3] = (hash[3] + d) >>> 0;
      hash[4] = (hash[4] + e) >>> 0;
      hash[5] = (hash[5] + f) >>> 0;
      hash[6] = (hash[6] + g) >>> 0;
      hash[7] = (hash[7] + h) >>> 0;
    }
    return hash.map((value) => value.toString(16).padStart(8, "0")).join("");
  }

  async function sha256(text) {
    if (window.crypto && window.crypto.subtle && window.TextEncoder) {
      try {
        const digest = await window.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
        return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
      } catch (_) {
        // file:// 等环境若限制 WebCrypto，继续使用完整 SHA-256 本地实现。
      }
    }
    return sha256Fallback(text);
  }

  function hasValidSession() {
    try {
      const session = JSON.parse(sessionStorage.getItem(SESSION_KEY) || "null");
      return Boolean(session && session.account === DEMO_ACCOUNT && session.demo === true);
    } catch (_) {
      return false;
    }
  }

  function showApplication() {
    byId("login-view").hidden = true;
    byId("app-view").hidden = false;
    renderRoute();
  }

  function showLogin() {
    byId("app-view").hidden = true;
    byId("login-view").hidden = false;
    document.title = "数脉 · 数据资产目录与质量巡检助手";
  }

  function bindEvents() {
    byId("login-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const username = byId("username").value.trim();
      const password = byId("password").value;
      const error = byId("login-error");
      const submit = byId("login-submit");
      error.textContent = "";
      if (!username || !password) {
        error.textContent = "请输入演示账号和演示密码。";
        return;
      }
      submit.disabled = true;
      submit.querySelector("span").textContent = "正在校验摘要";
      try {
        const passwordDigest = await sha256(password);
        if (username !== DEMO_ACCOUNT || passwordDigest !== DEMO_PASSWORD_SHA256) {
          error.textContent = "账号或演示密码不正确，请核对后重新输入。";
          byId("password").select();
          return;
        }
        try {
          sessionStorage.setItem(SESSION_KEY, JSON.stringify({ account: DEMO_ACCOUNT, demo: true, signedInAt: new Date().toISOString() }));
        } catch (_) {
          error.textContent = "浏览器无法保存 sessionStorage 会话，请调整隐私设置后重试。";
          return;
        }
        byId("password").value = "";
        showApplication();
        showToast("已进入独立合成数据演示工作区");
      } finally {
        submit.disabled = false;
        submit.querySelector("span").textContent = "进入演示";
      }
    });

    byId("toggle-password").addEventListener("click", () => {
      const input = byId("password");
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      byId("toggle-password").textContent = show ? "隐藏" : "显示";
      byId("toggle-password").setAttribute("aria-label", show ? "隐藏密码" : "显示密码");
      byId("toggle-password").setAttribute("aria-pressed", String(show));
    });

    byId("logout-button").addEventListener("click", () => {
      try { sessionStorage.removeItem(SESSION_KEY); } catch (_) { /* 页面仍会立即退出。 */ }
      closeMenu();
      showLogin();
      if (window.location.hash !== "#overview") window.location.hash = "overview";
      byId("username").focus();
    });

    byId("open-menu").addEventListener("click", openMenu);
    byId("close-menu").addEventListener("click", closeMenu);
    byId("menu-overlay").addEventListener("click", closeMenu);
    window.addEventListener("resize", () => { if (window.innerWidth > 780) closeMenu(); });
    document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeMenu(); });
    window.addEventListener("hashchange", renderRoute);

    ["catalog-search", "catalog-domain", "catalog-layer"].forEach((id) => {
      byId(id).addEventListener(id === "catalog-search" ? "input" : "change", renderCatalog);
    });
    byId("domain-cards").addEventListener("click", (event) => {
      const card = event.target.closest("[data-domain]");
      if (!card) return;
      const select = byId("catalog-domain");
      select.value = select.value === card.dataset.domain ? "all" : card.dataset.domain;
      renderCatalog();
    });
    byId("reset-catalog").addEventListener("click", () => {
      byId("catalog-search").value = "";
      byId("catalog-domain").value = "all";
      byId("catalog-layer").value = "all";
      renderCatalog();
      byId("catalog-search").focus();
    });

    byId("dictionary-table").addEventListener("change", () => renderDictionary());
    byId("dictionary-search").addEventListener("input", () => renderDictionary());
    ["rule-search", "rule-status", "rule-dimension"].forEach((id) => {
      byId(id).addEventListener(id === "rule-search" ? "input" : "change", renderRules);
    });
    $$("[data-issue-status]").forEach((button) => button.addEventListener("click", () => {
      issueStatusFilter = button.dataset.issueStatus;
      $$("[data-issue-status]").forEach((item) => item.classList.toggle("active", item === button));
      renderIssues();
    }));
    byId("issue-list").addEventListener("click", (event) => {
      const button = event.target.closest("[data-locate-table]");
      if (!button) return;
      navigate(`#dictionary?table=${encodeURIComponent(button.dataset.locateTable)}&field=${encodeURIComponent(button.dataset.locateField)}`);
    });
    $$(".lineage-node").forEach((node) => {
      node.addEventListener("click", () => selectLineageNode(node.dataset.node));
      node.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          selectLineageNode(node.dataset.node);
        }
      });
    });
  }

  function validateModel() {
    if (issues.length !== failedRules.length) throw new Error("合成模型的问题组与异常规则数量不一致");
    issues.forEach((issue) => {
      const rule = rules.find((item) => item.id === issue.ruleId);
      if (!rule || issue.count !== rule.violations) throw new Error(`问题 ${issue.id} 与规则异常数不一致`);
    });
    const v1Tables = tables.filter((table) => table.version !== "v2");
    const v1Fields = v1Tables.reduce((sum, table) => sum + table.fields.length, 0);
    const v1Rules = rules.filter((rule) => rule.version !== "v2").length;
    if (v1Tables.length !== 4 || v1Fields !== 17 || v1Rules !== 8) throw new Error("V1/V2 差异统计不一致");
  }

  function init() {
    validateModel();
    populateFilters();
    renderOverview();
    renderCatalog();
    renderDictionary();
    renderQualityMetrics();
    renderRules();
    renderIssues();
    bindEvents();
    if (hasValidSession()) showApplication();
    else showLogin();
  }

  init();
})();
