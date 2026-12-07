# -*- coding: utf-8 -*-
"""一键复现 S1→S2→S3、离线应用与自动核验。学号：202364087，姓名：鄂一铭。"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SCRIPTS = {
    "s1": ROOT / "01_数据" / "清洗脚本" / "clean_data.py",
    "s2": ROOT / "02_分析" / "计算脚本" / "quality.py",
    "s3": ROOT / "02_分析" / "计算脚本" / "change.py",
    "app": ROOT / "02_分析" / "计算脚本" / "render.py",
    "validate": ROOT / "02_分析" / "计算脚本" / "validate.py",
}


def execute(label: str, script: Path, extra: list[str] | None = None) -> dict:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    command = [sys.executable, str(script), *(extra or [])]
    started = datetime.now().isoformat(timespec="seconds")
    result = subprocess.run(command, cwd=ROOT, env=env, text=True, encoding="utf-8", capture_output=True)
    log_dir = ROOT / "06_过程" / "运行日志"
    log_dir.mkdir(parents=True, exist_ok=True)
    log = {"stage": label, "started_at": started, "command": [Path(command[1]).relative_to(ROOT).as_posix(), *(extra or [])], "python": sys.version, "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    (log_dir / f"{label}.json").write_text(json.dumps(log, ensure_ascii=False, indent=2), encoding="utf-8")
    if result.stdout:
        print(result.stdout.strip())
    if result.returncode:
        print(result.stderr, file=sys.stderr)
        raise RuntimeError(f"{label} 执行失败，详见 06_过程/运行日志/{label}.json")
    return log


def main() -> None:
    parser = argparse.ArgumentParser(description="企业数据资产目录与质量巡检助手：完整复现入口")
    parser.add_argument("--stage", choices=["s1", "s2", "s3"], help="只运行指定阶段；后续阶段需已有前序结果")
    parser.add_argument("--check", action="store_true", help="核验现有核心结果，不重写数据")
    args = parser.parse_args()
    if args.check and args.stage:
        parser.error("--check 与 --stage 不能同时使用")
    if args.check:
        execute("check", SCRIPTS["validate"])
        return
    stages = [args.stage] if args.stage else ["s1", "s2", "s3"]
    for stage in stages:
        execute(stage, SCRIPTS[stage])
    if not args.stage:
        execute("app", SCRIPTS["app"])
        execute("check", SCRIPTS["validate"])
        print("\n复现完成。打开 03_应用/index.html 可离线浏览；视频须由学生本人配音或出镜后另行放入 05_演示。")


if __name__ == "__main__":
    main()
