---
name: pm-competitor-intel
version: 1.0.0
description: |
  PM竞品情报 | PM Competitor Intelligence
  监控指定竞品的新闻、产品更新、用户评价，通过RSS+知乎+微博多源交叉验证
  输出竞品动态时间线 + Markdown 情报简报
---

# PM 竞品情报技能

## 功能说明

本技能从 **RSS 新闻源、知乎、微博** 三个平台自动扫描竞品动态，通过多源交叉验证为每条信号标注可信度（low / medium / high），最终生成：

- `intel_latest.json` — 本次扫描结果（覆盖写）
- `intel_timeline.json` — 历史情报时间线（追加，按 URL 去重）
- `intel_brief.md` — 可读 Markdown 情报简报（高可信度信号优先）

**可信度规则**（交叉验证）：
| 来源平台数量 | 可信度 |
|---|---|
| 1 个平台 | low |
| 2 个平台 | medium |
| 3 个平台（RSS + 知乎 + 微博） | high |

---

## 竞品配置说明

竞品列表存储在 `config/competitors.json`，每个竞品的结构如下：

```json
{
  "id": "openai",
  "name": "OpenAI",
  "display_name": "OpenAI/ChatGPT",
  "keywords": ["OpenAI", "ChatGPT", "GPT-4"],
  "priority": "high"
}
```

**如何添加新竞品：**

1. 打开 `config/competitors.json`
2. 在 `competitors` 数组末尾追加新竞品对象
3. `id` 使用小写字母+连字符，全局唯一
4. `keywords` 覆盖中英文常见称呼，至少 3 个关键词
5. `priority` 可选 `"high"` 或 `"medium"`

---

## Agent 执行流程

### 前置条件

确保以下数据源技能已运行并产生数据库文件：

- `rss_fetcher` — RSS 新闻抓取
- `zhihu-fetcher` — 知乎内容抓取
- `weibo-fresh-posts-0` — 微博热搜抓取

### 执行步骤

1. **读取竞品配置**

   ```
   config/competitors.json
   ```

   了解当前监控的竞品列表与关键词。

2. **确认数据源数据库存在**
   检查以下路径是否有 `.db` 文件（graceful 处理，缺失时跳过并警告）：

   ```
   {skills_root}/rss_fetcher/data/*.db
   {skills_root}/zhihu-fetcher/data/*.db
   {skills_root}/weibo-fresh-posts-0/data/*.db
   ```

3. **运行扫描脚本**

   ```bash
   # 扫描所有竞品，默认 48 小时窗口
   python3 {skill_dir}/scripts/intel_scan.py

   # 仅扫描指定竞品
   python3 {skill_dir}/scripts/intel_scan.py --competitor openai

   # 自定义时间窗口（小时）
   python3 {skill_dir}/scripts/intel_scan.py --window 72

   # 指定 skills 根目录（可选，默认自动推断）
   python3 {skill_dir}/scripts/intel_scan.py --skills-root /path/to/skills
   ```

4. **报告输出**
   脚本执行完毕后，以下文件会更新：
   - `data/intel_latest.json` — 覆盖写，本次扫描全量结果
   - `data/intel_timeline.json` — 追加写，历史累积时间线（按 URL 去重）
   - `data/intel_brief.md` — Markdown 情报简报

5. **在对话中输出情报摘要**
   Agent 读取 `data/intel_latest.json`，按以下优先级输出摘要：
   - 优先展示 `confidence: "high"` 的信号
   - 其次展示 `confidence: "medium"` 的信号
   - `confidence: "low"` 的信号可折叠或简略展示
   - 同一竞品的信号归并在一起，按时间倒序

---

## 输出示例

```
竞品情报扫描完成
- 监控竞品：5 个
- 时间窗口：48 小时
- 发现信号：23 条（高可信度 6 条，中可信度 11 条，低可信度 6 条）

[HIGH] OpenAI 发布 GPT-5 技术报告
  来源：RSS + 知乎 + 微博
  时间：2026-05-01 10:30

[HIGH] Anthropic Claude 4 正式上线
  来源：RSS + 知乎
  时间：2026-05-01 08:15
...
```

---

## 文件结构

```
pm-competitor-intel/
├── SKILL.md
├── config/
│   └── competitors.json      # 竞品配置
├── scripts/
│   ├── intel_scan.py         # 主扫描脚本（入口）
│   ├── cross_validate.py     # 多源交叉验证模块
│   └── render_md.py          # Markdown 简报生成器
└── data/
    ├── intel_latest.json     # 最新扫描结果（运行后生成）
    ├── intel_timeline.json   # 历史时间线（运行后生成）
    └── intel_brief.md        # 情报简报（运行后生成）
```
