# -*- coding: utf-8 -*-
"""使用真实 Edge 验证离线页面并留存截图。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import html
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
SCREENSHOTS = ROOT / "06_过程" / "截图"
RESULT = ROOT / "06_过程" / "浏览器核验.json"


def run_browser_validation() -> dict:
    SCREENSHOTS.mkdir(parents=True, exist_ok=True)
    checks: list[dict] = []
    errors: list[str] = []
    external_requests: list[str] = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.on("console", lambda msg: errors.append(f"console:{msg.text}") if msg.type == "error" else None)
        page.on("request", lambda req: external_requests.append(req.url) if req.url.startswith(("http://", "https://")) else None)
        page.goto((ROOT / "03_应用" / "index.html").as_uri(), wait_until="load")
        page.wait_for_selector("#metrics .metric")
        assert page.locator("#metrics .metric").count() == 4
        assert "9,287" in page.locator("#metrics").inner_text()
        checks.append({"项目": "离线首页与 v2 指标", "结果": "通过"})
        page.screenshot(path=str(SCREENSHOTS / "应用_总览.png"), full_page=False)

        page.locator('.nav button[data-view="dictionary"]').click()
        page.locator("#dictSearch").fill("prefer_channel")
        assert page.locator("#dictRows tr").count() == 1
        assert "prefer_channel" in page.locator("#dictRows").inner_text()
        page.locator("#dictRows tr").click()
        assert page.locator("#drawerback").evaluate("el => el.classList.contains('open')")
        assert "判断依据" in page.locator("#drawerBody").inner_text()
        page.locator("#drawerClose").click()
        checks.append({"项目": "字段检索与 14 项属性详情", "结果": "通过"})
        page.locator("#dictSearch").fill("")
        page.screenshot(path=str(SCREENSHOTS / "应用_数据字典.png"), full_page=False)

        page.locator('.nav button[data-view="rules"]').click()
        page.locator("#ruleSearch").fill("R032")
        assert page.locator("#ruleRows tr").count() == 1
        page.locator("#ruleRows tr").click()
        assert page.locator("#issueRule").input_value() == "R032"
        assert "筛选命中 15 条" in page.locator("#issueCount").inner_text()
        assert page.locator("#issueRows tr").count() == 15
        page.locator("#issueRows tr").first.click()
        assert "source_row" in page.locator("#drawerBody").inner_text()
        assert "evidence" in page.locator("#drawerBody").inner_text()
        page.locator("#drawerClose").click()
        page.screenshot(path=str(SCREENSHOTS / "应用_问题定位.png"), full_page=False)
        checks.append({"项目": "规则下钻与退款孤儿源行证据", "结果": "通过", "命中": 15})

        page.locator('button[data-version="v1"]').click()
        assert "9,928" in page.locator("#issueVersionBadge").inner_text()
        page.locator('.nav button[data-view="lineage"]').click()
        assert page.locator('button[data-version="v2"]').evaluate("el => el.classList.contains('active')")
        assert page.locator("#lineageSvg [data-node]").count() == 5
        page.locator('#lineageSvg [data-node="refunds"]').click()
        assert "退款表" in page.locator("#nodeDetail").inner_text()
        page.screenshot(path=str(SCREENSHOTS / "应用_v2血缘.png"), full_page=False)
        checks.append({"项目": "版本切换、v2 血缘与节点详情", "结果": "通过"})

        page.locator('.nav button[data-view="diff"]').click()
        assert page.locator("#diffRows tr").count() == 6
        assert page.locator("#overturnedRows tr").count() == 4
        assert page.locator("#recommendations .rec").count() == 3
        page.screenshot(path=str(SCREENSHOTS / "应用_版本差异.png"), full_page=False)
        checks.append({"项目": "版本差异、被推翻结论与整改建议", "结果": "通过"})

        page.set_viewport_size({"width": 390, "height": 844})
        page.locator("#mobiletoggle").click()
        assert page.locator("#side").evaluate("el => el.classList.contains('open')")
        page.locator('.nav button[data-view="overview"]').click()
        assert not page.locator("#side").evaluate("el => el.classList.contains('open')")
        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow
        page.screenshot(path=str(SCREENSHOTS / "应用_移动端.png"), full_page=False)
        checks.append({"项目": "390px 响应式导航与页面宽度", "结果": "通过"})

        code_text = (ROOT / "02_分析" / "计算脚本" / "quality.py").read_text(encoding="utf-8").splitlines()[:85]
        code_html = "<!doctype html><meta charset='utf-8'><style>body{margin:0;background:#102522;color:#d9e8e2;font:15px/1.55 Consolas,monospace}header{padding:20px 28px;background:#173a33;color:white;font:16px 'Microsoft YaHei'}pre{margin:0;padding:22px 28px;white-space:pre-wrap}.ln{color:#6f968b;display:inline-block;width:44px;user-select:none}</style><header>202364087 鄂一铭 · quality.py · S2 质量规则（真实源码前 85 行）</header><pre>"
        code_html += "\n".join(f"<span class='ln'>{i:03d}</span>{html.escape(line)}" for i, line in enumerate(code_text, 1)) + "</pre>"
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.set_content(code_html)
        page.screenshot(path=str(SCREENSHOTS / "代码_质量规则.png"), full_page=False)
        browser.close()
    checks.append({"项目": "JavaScript 运行错误", "结果": "通过" if not errors else "失败", "详情": errors})
    checks.append({"项目": "外部网络请求", "结果": "通过" if not external_requests else "失败", "详情": external_requests})
    result = {"status": "通过" if not errors and not external_requests else "失败", "browser": "Microsoft Edge / Playwright", "mode": "file:// 离线", "checks": checks, "errors": errors, "external_requests": external_requests}
    RESULT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if result["status"] != "通过":
        raise RuntimeError(result)
    return result


if __name__ == "__main__":
    print(json.dumps(run_browser_validation(), ensure_ascii=False, indent=2))
