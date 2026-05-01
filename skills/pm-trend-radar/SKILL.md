---
name: pm-trend-radar
version: 1.0.0
description: |
  PM趋势雷达 | PM Trend Radar
  聚合百度/头条/微博/知乎多源数据，过滤出PM关注的行业趋势
  支持按领域筛选（AI/电商/出行/社交等），输出趋势摘要+HTML报告
  Multi-source aggregation from Baidu/Toutiao/Weibo/Zhihu, filtered for PM insights
---

# PM 趋势雷达

## 功能说明

PM 趋势雷达聚合来自百度热榜、今日头条、微博热搜、知乎热榜的多源数据，专为产品经理（PM）的行业洞察需求设计：

- **多源聚合**：同时读取4个平台的热榜数据库，合并同类项
- **领域过滤**：按AI、电商、出行、社交、金融、医疗、教育、游戏等领域智能筛选
- **评分排序**：综合热度值 × 领域权重 × 多源加成，输出最相关的趋势 Top N
- **HTML 报告**：生成可交互的可视化报告，支持领域过滤切换

---

## 快速开始

**第一步：确保各数据源已完成采集**

各数据源技能需先运行，产生数据库文件：

- 百度热榜：`baidu-hot-cn-1`
- 头条热榜：`toutiao-news-trends-0`
- 微博热搜：`weibo-fresh-posts-0`
- 知乎热榜：`zhihu-fetcher`

**第二步：运行聚合脚本**

```bash
# 聚合全部领域
python3 {skill_dir}/scripts/aggregate.py

# 只看 AI 领域
python3 {skill_dir}/scripts/aggregate.py --domain AI

# 指定 Top N 和数据源根目录
python3 {skill_dir}/scripts/aggregate.py --domain 电商 --top-n 20
```

---

## 领域筛选说明

领域关键词配置文件位于 `config/domains.json`。每个领域包含：

- `include`：关键词列表，title 中包含任一关键词即计入该领域
- `weight`：领域权重（0.8~1.5），调高权重可让该领域条目得分更突出

修改示例（新增"元宇宙"到 AI 领域关键词）：

```json
{
  "AI": {
    "include": ["大模型", "元宇宙", ...],
    "weight": 1.5
  }
}
```

---

## 输出说明

| 文件      | 路径                                 | 说明                               |
| --------- | ------------------------------------ | ---------------------------------- |
| JSON 数据 | `{skill_dir}/data/trend_latest.json` | 结构化趋势数据，含排名、来源、分数 |
| HTML 报告 | `{skill_dir}/data/trend_report.html` | 可视化报告，支持领域过滤           |

---

## Agent 执行流程

当用户请求趋势雷达分析时，Agent 按如下步骤执行：

### 步骤 1：检查数据源数据库是否存在

检查以下目录中的 `.db` 文件是否存在（同时检查 `~/.claude/skills/` 和脚本推断的 `skills_root`）：

```
{skills_root}/baidu-hot-cn-1/data/*.db
{skills_root}/toutiao-news-trends-0/data/*.db
{skills_root}/weibo-fresh-posts-0/data/*.db
{skills_root}/zhihu-fetcher/data/*.db
```

### 步骤 2：如数据库不存在，提示用户

若某个数据源的 `data/` 目录不存在或没有 `.db` 文件，Agent 应提示用户：

> "检测到 `{source}` 数据库尚未生成，请先运行 `{source}` 技能采集数据，否则该来源将被跳过。"

至少需要1个数据源有数据才能继续；若全部缺失，终止并引导用户先采集。

### 步骤 3：运行聚合脚本

```bash
python3 {skill_dir}/scripts/aggregate.py --domain {用户指定领域，默认ALL} --top-n 50
```

- `--domain` 支持：`ALL`、`AI`、`电商`、`出行`、`社交`、`金融`、`医疗`、`教育`、`游戏`
- 脚本自动推断 `skills_root`（从脚本路径 `{skills_root}/pm-trend-radar/scripts/aggregate.py` 向上三级）
- 也会尝试 `~/.claude/skills/` 作为备用路径

### 步骤 4：报告输出路径

脚本完成后输出：

- JSON：`{skill_dir}/data/trend_latest.json`
- HTML：`{skill_dir}/data/trend_report.html`

Agent 应将这两个路径告知用户，并建议用浏览器打开 HTML 报告。

### 步骤 5：在对话中输出趋势摘要

从生成的 `trend_latest.json` 读取并展示：

- **Top 10 趋势标题**（排名 + 标题 + 来源平台）
- **领域分布统计**（各领域条目数量）
- **数据来源统计**（各平台贡献条数）

示例输出格式：

```
## PM 趋势雷达 - 2024-01-15 10:30（领域：AI）

### Top 10 趋势
1. [AI] GPT-5 发布引发行业震动 | 来源：百度+头条 | 热度：98.5
2. [AI] 国产大模型集体发布新版本 | 来源：微博 | 热度：87.2
...

### 领域分布
AI: 28条 | 电商: 12条 | 社交: 8条 | 其他: 2条

### 数据来源
百度: 15条 | 头条: 18条 | 微博: 10条 | 知乎: 7条
```
