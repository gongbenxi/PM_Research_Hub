#!/usr/bin/env python3
"""
build_report.py — PM 调研报告骨架生成器

读取 pm-trend-radar 和 pm-competitor-intel 的输出数据，
生成 report_data.json（结构化数据）和 report_skeleton.md（报告骨架）。

用法:
    python3 build_report.py
    python3 build_report.py --use-cached
    python3 build_report.py --config /path/to/report_config.json
    python3 build_report.py --skills-root /path/to/skills/
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# 路径推断
# ---------------------------------------------------------------------------

def find_skills_root(manual_override: str | None = None) -> Path:
    """推断 skills 根目录。优先顺序：命令行参数 > 标准相对路径 > ~/.claude/skills/"""
    if manual_override:
        p = Path(manual_override).expanduser().resolve()
        if p.is_dir():
            return p
        sys.exit(f"[错误] 指定的 --skills-root 不存在: {p}")

    # 脚本位置: {skills_root}/pm-research-report/scripts/build_report.py
    # 向上三级即为 skills_root
    candidate = Path(__file__).resolve().parent.parent.parent
    if (candidate / "pm-trend-radar").is_dir() or (candidate / "pm-competitor-intel").is_dir():
        return candidate

    # 备选: ~/.claude/skills/
    home_skills = Path.home() / ".claude" / "skills"
    if home_skills.is_dir():
        return home_skills

    # 最后回退：仍使用相对路径推断
    return candidate


def find_skill_dir(skills_root: Path) -> Path:
    """本技能目录"""
    return Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# 配置加载
# ---------------------------------------------------------------------------

def load_config(config_path: Path | None, skill_dir: Path) -> dict:
    if config_path is None:
        config_path = skill_dir / "config" / "report_config.json"

    if not config_path.exists():
        print(f"[警告] 配置文件不存在，使用默认配置: {config_path}")
        return {
            "report": {
                "title": "PM 市场调研报告",
                "author": "PM Research Assistant",
                "domain_focus": ["AI", "电商"],
                "competitor_focus": ["openai", "anthropic", "baidu-ai"],
                "sections": {
                    "market_background": True,
                    "trend_analysis": True,
                    "competitor_comparison": True,
                    "insights": True,
                    "action_items": True,
                },
                "output_formats": ["markdown", "html"],
                "trend_top_n": 15,
                "intel_window_hours": 48,
            }
        }

    with open(config_path, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# 上游数据加载
# ---------------------------------------------------------------------------

def load_trend_data(skills_root: Path) -> dict:
    trend_file = skills_root / "pm-trend-radar" / "data" / "trend_latest.json"
    if not trend_file.exists():
        print(
            "\n[错误] 趋势数据文件不存在:\n"
            f"  {trend_file}\n\n"
            "请先运行 pm-trend-radar 技能采集数据，或使用 --use-cached 确认数据已存在。\n"
            "示例：在 Claude 对话中调用 Skill 工具执行 pm-trend-radar 技能。\n"
        )
        sys.exit(1)

    with open(trend_file, encoding="utf-8") as f:
        return json.load(f)


def load_intel_data(skills_root: Path) -> tuple[dict, str | None]:
    """返回 (intel_json, intel_brief_md_text_or_None)"""
    intel_file = skills_root / "pm-competitor-intel" / "data" / "intel_latest.json"
    if not intel_file.exists():
        print(
            "\n[错误] 竞品情报文件不存在:\n"
            f"  {intel_file}\n\n"
            "请先运行 pm-competitor-intel 技能采集数据，或使用 --use-cached 确认数据已存在。\n"
            "示例：在 Claude 对话中调用 Skill 工具执行 pm-competitor-intel 技能。\n"
        )
        sys.exit(1)

    with open(intel_file, encoding="utf-8") as f:
        intel_data = json.load(f)

    brief_text = None
    brief_file = skills_root / "pm-competitor-intel" / "data" / "intel_brief.md"
    if brief_file.exists():
        with open(brief_file, encoding="utf-8") as f:
            brief_text = f.read()

    return intel_data, brief_text


# ---------------------------------------------------------------------------
# 数据摘要构建
# ---------------------------------------------------------------------------

def build_trend_summary(trend_data: dict, config: dict) -> dict:
    """从 trend_latest.json 提取结构化摘要"""
    top_n = config["report"].get("trend_top_n", 15)
    domain_focus = config["report"].get("domain_focus", [])

    # 兼容不同的 trend_latest.json 结构
    items: list = []
    if isinstance(trend_data, list):
        items = trend_data
    elif "items" in trend_data:
        items = trend_data["items"]
    elif "trends" in trend_data:
        items = trend_data["trends"]
    elif "data" in trend_data:
        items = trend_data["data"]

    # 领域分布统计
    domain_distribution: dict[str, int] = {}
    for item in items:
        domain = item.get("domain") or item.get("category") or item.get("source", "其他")
        domain_distribution[domain] = domain_distribution.get(domain, 0) + 1

    # Top N 条目
    def item_score(item):
        return (
            item.get("score")
            or item.get("heat")
            or item.get("hot_value")
            or item.get("rank_score")
            or 0
        )

    sorted_items = sorted(items, key=item_score, reverse=True)
    top_items = []
    for i, item in enumerate(sorted_items[:top_n], start=1):
        top_items.append(
            {
                "rank": i,
                "title": item.get("title") or item.get("name") or str(item),
                "score": item_score(item),
                "domain": item.get("domain") or item.get("category") or item.get("source", "-"),
                "sources": item.get("sources") or ([item.get("source")] if item.get("source") else []),
            }
        )

    return {
        "total_items": len(items),
        "domain_distribution": domain_distribution,
        "top_10": top_items[:10],  # report_data.json 固定收录前10
        "top_n": top_items,        # 完整 top_n 供模板使用
    }


def build_competitor_summary(intel_data: dict, config: dict) -> dict:
    """从 intel_latest.json 提取结构化摘要"""
    competitor_focus = config["report"].get("competitor_focus", [])

    signals: list = []
    if isinstance(intel_data, list):
        signals = intel_data
    elif "signals" in intel_data:
        signals = intel_data["signals"]
    elif "items" in intel_data:
        signals = intel_data["items"]
    elif "data" in intel_data:
        signals = intel_data["data"]

    high_confidence = [
        s for s in signals
        if s.get("confidence") in ("high", "HIGH", "高")
        or s.get("confidence_score", 0) >= 0.8
        or s.get("high_confidence") is True
    ]

    # 按竞品分组
    by_competitor: dict[str, dict] = {}
    for signal in signals:
        comp = signal.get("competitor") or signal.get("company") or signal.get("source", "unknown")
        if comp not in by_competitor:
            by_competitor[comp] = {"count": 0, "high": 0, "latest_title": ""}
        by_competitor[comp]["count"] += 1
        if signal in high_confidence:
            by_competitor[comp]["high"] += 1
        if not by_competitor[comp]["latest_title"]:
            by_competitor[comp]["latest_title"] = (
                signal.get("title") or signal.get("headline") or signal.get("summary", "")
            )[:60]

    return {
        "total_signals": len(signals),
        "high_confidence": len(high_confidence),
        "by_competitor": by_competitor,
    }


# ---------------------------------------------------------------------------
# 模板渲染
# ---------------------------------------------------------------------------

def render_data_overview_table(config: dict) -> str:
    """生成数据源概览表格行"""
    intel_hours = config["report"].get("intel_window_hours", 48)
    sources = [
        ("百度热搜", "热搜词条 / 搜索热度", f"过去 {intel_hours} 小时"),
        ("今日头条", "新闻热榜条目", f"过去 {intel_hours} 小时"),
        ("微博热搜", "热搜话题 / 热搜榜", f"过去 {intel_hours} 小时"),
        ("知乎", "热门问题 / 话题", f"过去 {intel_hours} 小时"),
        ("RSS 聚合", "行业媒体文章", f"过去 {intel_hours} 小时"),
    ]
    rows = []
    for name, items_desc, window in sources:
        rows.append(f"| {name} | {items_desc} | {window} |")
    return "\n".join(rows)


def render_domain_distribution_table(domain_distribution: dict) -> str:
    rows = ["| 领域 | 条目数 | 占比 |", "|------|--------|------|"]
    total = sum(domain_distribution.values()) or 1
    for domain, count in sorted(domain_distribution.items(), key=lambda x: x[1], reverse=True):
        pct = f"{count / total * 100:.1f}%"
        rows.append(f"| {domain} | {count} | {pct} |")
    return "\n".join(rows)


def render_trend_items_table(top_items: list) -> str:
    rows = [
        "| 排名 | 标题 | 热度分 | 领域 |",
        "|------|------|--------|------|",
    ]
    for item in top_items:
        title = item["title"][:40] + ("…" if len(item["title"]) > 40 else "")
        rows.append(f"| {item['rank']} | {title} | {item['score']} | {item['domain']} |")
    return "\n".join(rows)


def render_competitor_matrix_table(by_competitor: dict) -> str:
    rows = []
    for comp, stats in sorted(by_competitor.items(), key=lambda x: x[1]["count"], reverse=True):
        latest = stats["latest_title"] or "-"
        rows.append(f"| {comp} | {stats['count']} | {stats['high']} | {latest} |")
    if not rows:
        rows.append("| - | 0 | 0 | 暂无数据 |")
    return "\n".join(rows)


def render_competitor_detail(intel_data: dict, brief_text: str | None) -> str:
    """生成竞品详情文字段落"""
    if brief_text:
        return brief_text

    signals: list = []
    if isinstance(intel_data, list):
        signals = intel_data
    elif "signals" in intel_data:
        signals = intel_data["signals"]
    elif "items" in intel_data:
        signals = intel_data["items"]
    elif "data" in intel_data:
        signals = intel_data["data"]

    if not signals:
        return "_暂无竞品详情数据。_"

    lines = []
    # 按竞品分组输出
    grouped: dict[str, list] = {}
    for s in signals:
        comp = s.get("competitor") or s.get("company") or s.get("source", "unknown")
        grouped.setdefault(comp, []).append(s)

    for comp, items in grouped.items():
        lines.append(f"**{comp}**\n")
        for item in items[:3]:
            title = item.get("title") or item.get("headline") or "-"
            summary = item.get("summary") or item.get("content") or ""
            conf = item.get("confidence") or item.get("confidence_score") or "-"
            lines.append(f"- {title}（可信度: {conf}）")
            if summary:
                lines.append(f"  > {summary[:100]}{'…' if len(summary) > 100 else ''}")
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="PM 调研报告骨架生成器")
    parser.add_argument(
        "--use-cached",
        action="store_true",
        help="不重新采集，直接使用已有的上游数据文件",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="report_config.json 路径（默认：本技能目录下的 config/report_config.json）",
    )
    parser.add_argument(
        "--skills-root",
        type=str,
        default=None,
        help="skills 根目录路径（默认自动推断）",
    )
    args = parser.parse_args()

    # 路径初始化
    skill_dir = find_skill_dir(Path(__file__))
    skills_root = find_skills_root(args.skills_root)
    output_dir = skill_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    print(f"[信息] skill_dir  : {skill_dir}")
    print(f"[信息] skills_root: {skills_root}")
    print(f"[信息] output_dir : {output_dir}")

    # 配置
    config = load_config(args.config, skill_dir)
    report_cfg = config["report"]

    # 加载上游数据（--use-cached 不影响加载逻辑，只影响是否提示重新采集）
    if not args.use_cached:
        print("[信息] 完整链路模式：期望上游技能已完成数据采集")
    else:
        print("[信息] 快速模式 (--use-cached)：直接读取已有数据")

    trend_data = load_trend_data(skills_root)
    intel_data, intel_brief = load_intel_data(skills_root)

    # 构建摘要
    trend_summary = build_trend_summary(trend_data, config)
    competitor_summary = build_competitor_summary(intel_data, config)

    # 数据来源列表
    data_sources = list(
        trend_data.get("sources", [])
        or ["baidu", "toutiao", "weibo", "zhihu", "rss"]
    )

    intel_hours = report_cfg.get("intel_window_hours", 48)
    period_str = f"过去{intel_hours}小时"

    # 保存 report_data.json
    report_data = {
        "generated_at": datetime.now().isoformat(),
        "config": report_cfg,
        "trend_summary": {
            "total_items": trend_summary["total_items"],
            "domain_distribution": trend_summary["domain_distribution"],
            "top_10": trend_summary["top_10"],
        },
        "competitor_summary": competitor_summary,
        "data_sources": data_sources,
        "trend_period": period_str,
        "intel_period": period_str,
    }

    report_data_path = output_dir / "report_data.json"
    with open(report_data_path, "w", encoding="utf-8") as f:
        json.dump(report_data, f, ensure_ascii=False, indent=2)
    print(f"[信息] report_data.json 已保存: {report_data_path}")

    # 加载模板
    template_path = skill_dir / "templates" / "report_template.md"
    if not template_path.exists():
        print(f"[错误] 报告模板不存在: {template_path}")
        sys.exit(1)

    with open(template_path, encoding="utf-8") as f:
        template = f.read()

    # 渲染基础占位符
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    sources_summary = "、".join(data_sources) if data_sources else "多平台"
    domain_focus_str = "、".join(report_cfg.get("domain_focus", []))
    competitor_focus_str = "、".join(report_cfg.get("competitor_focus", []))
    top_n = report_cfg.get("trend_top_n", 15)

    data_overview_table = render_data_overview_table(config)
    domain_dist_table = render_domain_distribution_table(trend_summary["domain_distribution"])
    trend_items_table = render_trend_items_table(trend_summary["top_n"])
    competitor_matrix_table = render_competitor_matrix_table(competitor_summary["by_competitor"])
    competitor_detail = render_competitor_detail(intel_data, intel_brief)

    skeleton = (
        template
        .replace("{REPORT_TITLE}", report_cfg.get("title", "PM 市场调研报告"))
        .replace("{GENERATED_AT}", now_str)
        .replace("{SOURCES_SUMMARY}", sources_summary)
        .replace("{DOMAIN_FOCUS}", domain_focus_str)
        .replace("{COMPETITOR_FOCUS}", competitor_focus_str)
        .replace("{DATA_OVERVIEW_TABLE}", data_overview_table)
        .replace("{TREND_PERIOD}", period_str)
        .replace("{TOTAL_TREND_ITEMS}", str(trend_summary["total_items"]))
        .replace("{DOMAIN_DISTRIBUTION_TABLE}", domain_dist_table)
        .replace("{TREND_TOP_N}", str(top_n))
        .replace("{TREND_ITEMS_TABLE}", trend_items_table)
        .replace("{COMPETITOR_MATRIX_TABLE}", competitor_matrix_table)
        .replace("{COMPETITOR_DETAIL_CONTENT}", competitor_detail)
        # 文字分析占位符保留，供 Claude 填充
        # {TREND_ANALYSIS_CONTENT}
        # {INSIGHTS_CONTENT}
        # {ACTION_ITEMS_CONTENT}
    )

    # 保存骨架
    skeleton_path = output_dir / "report_skeleton.md"
    with open(skeleton_path, "w", encoding="utf-8") as f:
        f.write(skeleton)
    print(f"[信息] report_skeleton.md 已保存: {skeleton_path}")

    print()
    print("✅ 报告骨架已生成，请 Claude 填充分析内容后运行 render_html.py")
    print()
    print("下一步操作：")
    print(f"  1. 读取 {report_data_path}")
    print(f"  2. 为 {{TREND_ANALYSIS_CONTENT}}、{{INSIGHTS_CONTENT}}、{{ACTION_ITEMS_CONTENT}} 生成内容")
    print(f"  3. 替换 {skeleton_path} 中的占位符，另存为 pm_report_YYYYMMDD.md")
    print(f"  4. 运行: python3 {skill_dir}/scripts/render_html.py <pm_report_YYYYMMDD.md 路径>")


if __name__ == "__main__":
    main()
