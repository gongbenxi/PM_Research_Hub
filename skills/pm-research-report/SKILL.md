---
name: pm-research-report
version: 1.0.0
description: |
  PM调研报告生成器 | PM Research Report Generator
  整合趋势雷达和竞品情报，生成结构化PM调研报告
  标准章节：市场背景→趋势分析→竞品对比→洞察结论→行动建议
  同时输出 HTML 可视化版本和 Markdown 文档版本
---

# PM 调研报告生成器

## 功能说明

本技能整合 `pm-trend-radar` 和 `pm-competitor-intel` 两个上游技能的输出数据，生成结构完整的 PM 市场调研报告。报告包含五大标准章节：

1. **市场背景** — 数据采集概览、行业热度分布
2. **趋势分析** — 热点趋势 Top N 列表 + AI 生成的趋势洞察文字
3. **竞品动态** — 竞品信号矩阵 + 详细情报摘要
4. **核心洞察** — 3-5 条对 PM 有价值的洞察（AI 生成）
5. **行动建议** — 3-5 条具体可执行的产品/策略建议（AI 生成）

最终同时输出 **Markdown 文档**和 **HTML 可视化版本**（含左侧导航、表格、打印样式）。

---

## 运行模式

### 完整链路模式（默认）

先调用上游技能重新采集最新数据，再生成报告。适合需要最新数据的场景。

### 快速模式（`--use-cached`）

跳过上游数据采集，直接读取已有的 `trend_latest.json` 和 `intel_latest.json`，快速生成报告。适合上游数据已是最新、只需重新生成报告的场景。

---

## Agent 执行流程

### 完整链路执行步骤

**步骤 1 — 获取趋势数据**

使用 Skill 工具调用 `pm-trend-radar` 技能，等待其完成数据采集并写入 `trend_latest.json`。

**步骤 2 — 获取竞品情报**

使用 Skill 工具调用 `pm-competitor-intel` 技能，等待其完成数据采集并写入 `intel_latest.json`。

**步骤 3 — 生成报告骨架**

运行以下命令，生成结构化数据和报告骨架：

```bash
python3 {skill_dir}/scripts/build_report.py
```

可选参数：

- `--config {skill_dir}/config/report_config.json` — 指定配置文件路径
- `--skills-root {skills_root}` — 手动指定 skills 根目录（默认自动推断）

脚本执行完成后会在 `{skill_dir}/output/` 目录生成：

- `report_data.json` — 结构化数据（供 Claude 生成分析文字使用）
- `report_skeleton.md` — 报告骨架（含待填充的文字占位符）

**步骤 4 — 读取结构化数据**

读取 `{skill_dir}/output/report_data.json`，理解当前数据概况：趋势热点 Top 10、领域分布、竞品信号分布等。

**步骤 5 — 生成分析文字**

基于 `report_data.json` 的内容，为以下三个章节生成分析文字：

- **「趋势分析」**（替换 `{TREND_ANALYSIS_CONTENT}`）：200-400 字，分析当前行业趋势的核心特征、热点聚集方向、变化趋势，语言简洁专业，面向 PM 受众
- **「核心洞察」**（替换 `{INSIGHTS_CONTENT}`）：3-5 条，每条 1-2 句，用 `- **洞察标题**：正文` 格式，点出对 PM 决策有直接价值的洞察
- **「行动建议」**（替换 `{ACTION_ITEMS_CONTENT}`）：3-5 条，用 `1. **建议标题**：正文` 格式，给出具体可执行的产品策略或优先级建议

**步骤 6 — 写入完整报告**

将步骤 5 生成的三段文字，替换 `{skill_dir}/output/report_skeleton.md` 中对应的占位符（`{TREND_ANALYSIS_CONTENT}`、`{INSIGHTS_CONTENT}`、`{ACTION_ITEMS_CONTENT}`），然后将完成后的文件保存为：

```
{skill_dir}/output/pm_report_{YYYYMMDD}.md
```

其中 `{YYYYMMDD}` 为当日日期，例如 `pm_report_20260501.md`。

**步骤 7 — 渲染 HTML**

运行以下命令，将 Markdown 转换为 HTML 可视化报告：

```bash
python3 {skill_dir}/scripts/render_html.py {skill_dir}/output/pm_report_{YYYYMMDD}.md
```

脚本会在同目录输出 `pm_report_{YYYYMMDD}.html`。

**步骤 8 — 告知用户并输出摘要**

向用户报告两个输出文件路径：

```
Markdown: {skill_dir}/output/pm_report_{YYYYMMDD}.md
HTML:     {skill_dir}/output/pm_report_{YYYYMMDD}.html
```

同时在对话中直接输出报告摘要，包含：

- **执行摘要**：2-3 句话概括本次调研的核心发现
- **核心洞察**：列出步骤 5 中生成的所有洞察条目

---

### 快速模式执行步骤

当用户指令中包含 `--use-cached` 时执行此流程：

**步骤 1 — 生成报告骨架（使用缓存数据）**

```bash
python3 {skill_dir}/scripts/build_report.py --use-cached
```

**步骤 2 及以后** — 同完整链路的步骤 4～8，流程完全相同。

---

## 输出说明

| 文件          | 路径                                           | 说明                                       |
| ------------- | ---------------------------------------------- | ------------------------------------------ |
| Markdown 报告 | `{skill_dir}/output/pm_report_{YYYYMMDD}.md`   | 结构化文档，可直接阅读或导入 Notion        |
| HTML 报告     | `{skill_dir}/output/pm_report_{YYYYMMDD}.html` | 带导航栏的可视化版本，双击即可在浏览器打开 |
| 结构化数据    | `{skill_dir}/output/report_data.json`          | 中间产物，供 Claude 生成分析文字使用       |
| 报告骨架      | `{skill_dir}/output/report_skeleton.md`        | 中间产物，填充前的模板                     |

---

## 依赖说明

本技能依赖以下两个上游技能：

- **`pm-trend-radar`** — 必须已安装，完整链路模式下将被调用采集数据；快速模式下需已存在 `data/trend_latest.json`
- **`pm-competitor-intel`** — 必须已安装，完整链路模式下将被调用采集数据；快速模式下需已存在 `data/intel_latest.json`

如果上游数据文件不存在，`build_report.py` 会给出明确的操作提示。

Python 版本要求：3.7+，仅使用标准库，无需额外安装依赖。
