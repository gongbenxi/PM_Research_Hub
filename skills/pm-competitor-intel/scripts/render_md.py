"""
render_md.py — 竞品情报 Markdown 简报生成器

读取 intel_latest.json，按可信度分组输出 Markdown 情报简报，
保存到 {skill_dir}/data/intel_brief.md。

用法:
    python3 render_md.py                          # 自动定位 intel_latest.json
    python3 render_md.py --input /path/to/intel_latest.json
    python3 render_md.py --output /path/to/brief.md
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


# ---------------------------------------------------------------------------
# 路径推断
# ---------------------------------------------------------------------------

def _skill_dir() -> Path:
    """scripts/ 的上一级即 skill 根目录。"""
    return Path(__file__).resolve().parent.parent


def _default_input(skill_dir: Path) -> Path:
    return skill_dir / "data" / "intel_latest.json"


def _default_output(skill_dir: Path) -> Path:
    return skill_dir / "data" / "intel_brief.md"


# ---------------------------------------------------------------------------
# 格式化辅助
# ---------------------------------------------------------------------------

CONFIDENCE_LABEL = {
    "high": "高可信度",
    "medium": "中可信度",
    "low": "低可信度",
}

CONFIDENCE_ORDER = ["high", "medium", "low"]


def _fmt_time(ts: str | int | float | None) -> str:
    if ts is None or ts == "":
        return "未知"
    # Unix 时间戳（整数或浮点）
    if isinstance(ts, (int, float)):
        try:
            dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
            return dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            return str(ts)
    # ISO 字符串：去掉微秒后缀，保留到秒
    return str(ts)[:19].replace("T", " ")


def _fmt_platforms(sources: list[dict]) -> str:
    platforms = []
    seen = set()
    for s in sources:
        p = s.get("platform", "unknown")
        if p not in seen:
            platforms.append(p)
            seen.add(p)
    return " + ".join(platforms) if platforms else "未知"


def _first_url(sources: list[dict]) -> str:
    for s in sources:
        if s.get("url"):
            return s["url"]
    return ""


def _first_published(sources: list[dict]) -> str:
    times = []
    for s in sources:
        t = s.get("published_at")
        if t:
            times.append(t)
    if not times:
        return ""
    return min(times)


# ---------------------------------------------------------------------------
# 渲染逻辑
# ---------------------------------------------------------------------------

def render(data: dict) -> str:
    generated_at = _fmt_time(data.get("generated_at"))
    window = data.get("scan_window_hours", 48)
    total = data.get("total_signals", 0)
    high_conf = data.get("high_confidence", 0)
    competitors_monitored = data.get("competitors_monitored", [])
    items: list[dict] = data.get("items", [])

    lines: list[str] = []

    # 标题
    lines.append("# 竞品情报简报")
    lines.append(f"> 生成时间：{generated_at} | 扫描窗口：{window} 小时")
    lines.append("")

    # 执行摘要
    lines.append("## 执行摘要")
    lines.append("")
    lines.append(f"- 监控竞品：{len(competitors_monitored)} 个")
    lines.append(f"- 发现信号：{total} 条（高可信度 {high_conf} 条）")
    lines.append("")

    # 按竞品分组
    by_competitor: dict[str, list[dict]] = {}
    competitor_names: dict[str, str] = {}
    for item in items:
        cid = item.get("competitor_id", "unknown")
        by_competitor.setdefault(cid, []).append(item)
        if cid not in competitor_names:
            competitor_names[cid] = item.get("competitor_name", cid)

    if not by_competitor:
        lines.append("*本次扫描窗口内未发现相关信号。*")
        lines.append("")
        return "\n".join(lines)

    lines.append("## 竞品动态")
    lines.append("")

    for cid, citems in by_competitor.items():
        cname = competitor_names.get(cid, cid)
        lines.append(f"### {cname}（{len(citems)} 条信号）")
        lines.append("")

        # 按可信度排序：high > medium > low，同级按时间倒序
        def sort_key(x: dict):
            conf_rank = CONFIDENCE_ORDER.index(x.get("confidence", "low"))
            ts = x.get("first_seen") or _first_published(x.get("sources", []))
            return (conf_rank, ts or "")

        sorted_items = sorted(citems, key=sort_key)

        for item in sorted_items:
            conf = item.get("confidence", "low")
            conf_label = CONFIDENCE_LABEL.get(conf, conf)
            title = item.get("title", "（无标题）")
            sources = item.get("sources", [])
            platforms = _fmt_platforms(sources)
            time_str = _fmt_time(item.get("first_seen") or _first_published(sources))
            summary = (item.get("summary") or "").strip()
            url = _first_url(sources)

            lines.append(f"#### [{conf_label}] {title}")
            lines.append(f"**来源**: {platforms}")
            lines.append(f"**时间**: {time_str}")
            if summary:
                lines.append(f"**摘要**: {summary}")
            if url:
                lines.append(f"**链接**: {url}")
            lines.append("")
            lines.append("---")
            lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------

def main() -> None:
    skill_dir = _skill_dir()

    parser = argparse.ArgumentParser(description="生成竞品情报 Markdown 简报")
    parser.add_argument(
        "--input",
        type=Path,
        default=_default_input(skill_dir),
        help="intel_latest.json 路径",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_default_output(skill_dir),
        help="输出 Markdown 文件路径",
    )
    args = parser.parse_args()

    input_path: Path = args.input
    output_path: Path = args.output

    if not input_path.exists():
        print(f"[render_md] 未找到输入文件：{input_path}", file=sys.stderr)
        sys.exit(1)

    with open(input_path, encoding="utf-8") as f:
        data = json.load(f)

    md_content = render(data)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(md_content)

    print(f"[render_md] 情报简报已写入：{output_path}")


if __name__ == "__main__":
    main()
