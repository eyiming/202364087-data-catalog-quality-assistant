# 分析源码使用说明

本目录只包含白名单 Python 源码，不包含课程原始数据或课程结果。

## 目录

```text
analysis_src/
├── run_all.py              # 复现入口
├── requirements.txt
├── data_cleaning/
│   └── clean_data.py       # S1 读取、样本抽取、人工台账生成
└── analysis/
    ├── quality.py          # S2 规则、对账、评分与敏感性
    ├── change.py           # S3 变更响应、v2 巡检、字典与差异
    ├── render.py           # 离线资产目录与图表
    ├── validate.py         # 独立复算与交付核验
    ├── browser_validate.py # 离线页面浏览器回归
    └── report.py           # DOCX/PDF 报告与一页摘要
```

课程版原始目录为 `01_数据/清洗脚本` 与 `02_分析/计算脚本`；为便于公开访问，本仓库将其改为 ASCII 目录名。如需按原结构复现，请将 `data_cleaning/` 对应到 `01_数据/清洗脚本/`、`analysis/` 对应到 `02_分析/计算脚本/`，并保持脚本中的相对路径。

## 公开演示

无需运行本目录。直接打开仓库 `docs/index.html` 即可体验独立合成数据演示。

## 课程分析复现边界

完整复现需要学生在本地将课程材料放入指定相对位置（原始三表、变更数据）。这些文件仅允许从课程材料获得，不应上传到公开仓库。完整提交 ZIP 内已按规定包含本地分析所需材料。

安装和运行：

```powershell
python -m pip install -r requirements.txt
python run_all.py
```

只核验已有结果：

```powershell
python run_all.py --check
```

没有课程数据和中间结果时，本目录不能也不应伪造这些结果。
