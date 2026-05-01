"""
aggregate.py - PM 趋势雷达主聚合脚本
从百度/头条/微博/知乎的 SQLite 数据库中读取热榜数据，
过滤、评分、去重，输出 JSON + HTML 报告。
仅使用 Python 标准库。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


# ---------------------------------------------------------------------------
# 路径推断
# ---------------------------------------------------------------------------

def _find_skills_root(cli_root: str | None) -> list[Path]:
    """
    返回候选的 skills_root 路径列表（按优先级排序）。
    脚本位于 {skills_root}/pm-trend-radar/scripts/aggregate.py，
    所以向上三级即为 skills_root。
    也检查 ~/.claude/skills/ 作为备用。
    """
    candidates: list[Path] = []

    if cli_root:
        candidates.append(Path(cli_root).expanduser().resolve())

    # 从脚本位置推断
    script_inferred = Path(__file__).resolve().parent.parent.parent
    candidates.append(script_inferred)

    # ~/.claude/skills/
    home_skills = Path("~/.claude/skills").expanduser().resolve()
    candidates.append(home_skills)

    return candidates


# ---------------------------------------------------------------------------
# 数据源定义
# ---------------------------------------------------------------------------

SOURCES: list[dict[str, Any]] = [
    {"name": "baidu",    "dir": "baidu-hot-cn-1"},
    {"name": "toutiao",  "dir": "toutiao-news-trends-0"},
    {"name": "weibo",    "dir": "weibo-fresh-posts-0"},
    {"name": "zhihu",    "dir": "zhihu-fetcher"},
]


# ---------------------------------------------------------------------------
# 数据库读取
# ---------------------------------------------------------------------------

def _get_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return [r[0] for r in rows]


def _read_db(db_path: Path, source_name: str) -> list[dict[str, Any]]:
    """从单个 SQLite 数据库读取条目，自适应字段名"""
    items: list[dict[str, Any]] = []
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        tables = _get_tables(conn)

        # 优先尝试的表名
        candidate_tables = []
        for t in ["articles", "hot_items", "posts", "items", "news", "trends"]:
            if t in tables:
                candidate_tables.append(t)
        # 其余表也尝试
        for t in tables:
            if t not in candidate_tables:
                candidate_tables.append(t)

        if not candidate_tables:
            print(f"  [警告] {db_path.name}: 数据库中没有找到任何表，跳过")
            conn.close()
            return items

        for table in candidate_tables:
            try:
                rows = conn.execute(f"SELECT * FROM {table} LIMIT 200").fetchall()
                if not rows:
                    continue

                col_names = [desc[0].lower() for desc in conn.execute(
                    f"SELECT * FROM {table} LIMIT 0"
                ).description]

                for row in rows:
                    row_dict = dict(zip(col_names, row))

                    # 标题字段
                    title = (
                        row_dict.get("title")
                        or row_dict.get("keyword")
                        or row_dict.get("name")
                        or row_dict.get("content")
                        or ""
                    )
                    if not title or not str(title).strip():
                        continue
                    title = str(title).strip()

                    # 热度字段
                    heat_raw = (
                        row_dict.get("heat")
                        or row_dict.get("search_count")
                        or row_dict.get("hot_score")
                        or row_dict.get("score")
                        or row_dict.get("view_count")
                        or row_dict.get("read_count")
                        or 0
                    )
                    try:
                        heat = int(float(str(heat_raw).replace(",", "")))
                    except (ValueError, TypeError):
                        heat = 0

                    # URL 字段
                    url = (
                        row_dict.get("url")
                        or row_dict.get("link")
                        or row_dict.get("jump_url")
                        or ""
                    )

                    # 时间字段
                    fetched_at = (
                        row_dict.get("fetched_at")
                        or row_dict.get("created_at")
                        or row_dict.get("publish_time")
                        or row_dict.get("date")
                        or ""
                    )

                    items.append(
                        {
                            "title": title,
                            "heat": heat,
                            "url": str(url) if url else "",
                            "fetched_at": str(fetched_at) if fetched_at else "",
                            "source": source_name,
                        }
                    )

                # 若本表已读到数据，不再继续下一张表
                if items:
                    break

            except Exception as e:
                print(f"  [警告] 读取表 {table} 出错：{e}")
                continue

        conn.close()
    except Exception as e:
        print(f"  [警告] 无法打开数据库 {db_path}：{e}")

    return items


def load_source(skills_root: Path, source: dict[str, Any]) -> list[dict[str, Any]]:
    """加载单个数据源的所有 .db 文件"""
    data_dir = skills_root / source["dir"] / "data"
    if not data_dir.exists():
        print(f"[跳过] {source['name']}：目录不存在 → {data_dir}")
        return []

    db_files = list(data_dir.glob("*.db"))
    if not db_files:
        print(f"[跳过] {source['name']}：{data_dir} 中没有 .db 文件")
        return []

    all_items: list[dict[str, Any]] = []
    for db_file in sorted(db_files, key=lambda p: p.stat().st_mtime, reverse=True):
        print(f"  读取 {source['name']}: {db_file.name}")
        records = _read_db(db_file, source["name"])
        all_items.extend(records)
        # 每个数据源只读最新的一个数据库
        if all_items:
            break

    print(f"  {source['name']} 共加载 {len(all_items)} 条原始数据")
    return all_items


# ---------------------------------------------------------------------------
# 去重
# ---------------------------------------------------------------------------

def deduplicate(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    按 title 去重，合并多源信息。
    去重策略：title 完全相同 或 一个 title 包含另一个（长度差 ≤ 15 字）时视为同一条目。
    合并时取热度最大值，sources 合并。
    """
    merged: list[dict[str, Any]] = []

    def is_similar(a: str, b: str) -> bool:
        if a == b:
            return True
        shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
        if len(longer) - len(shorter) <= 15 and shorter in longer:
            return True
        return False

    for item in items:
        title = item["title"]
        found = False
        for existing in merged:
            if is_similar(existing["title"], title):
                # 合并
                existing["sources"] = list(
                    set(existing.get("sources", [existing["source"]]))
                    | {item["source"]}
                )
                if item["heat"] > existing["heat"]:
                    existing["heat"] = item["heat"]
                    existing["url"] = item["url"] or existing["url"]
                    existing["fetched_at"] = item["fetched_at"] or existing["fetched_at"]
                found = True
                break
        if not found:
            new_item = dict(item)
            new_item["sources"] = [item["source"]]
            merged.append(new_item)

    return merged


# ---------------------------------------------------------------------------
# 主函数
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="PM 趋势雷达聚合脚本")
    parser.add_argument(
        "--domain",
        default="ALL",
        help="领域筛选，如 AI、电商、出行；默认 ALL",
    )
    parser.add_argument(
        "--skills-root",
        default=None,
        help="skills 根目录路径（自动推断时不需要指定）",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=50,
        help="输出 Top N 条趋势，默认 50",
    )
    args = parser.parse_args()

    domain_filter: str = args.domain.strip()
    top_n: int = args.top_n

    # 1. 推断 skills_root
    skill_dir = Path(__file__).resolve().parent.parent
    candidate_roots = _find_skills_root(args.skills_root)

    skills_root: Path | None = None
    for candidate in candidate_roots:
        # 检查至少有一个数据源目录存在
        found_any = any(
            (candidate / src["dir"]).exists() for src in SOURCES
        )
        if found_any:
            skills_root = candidate
            print(f"[INFO] 使用 skills_root: {skills_root}")
            break

    if skills_root is None:
        # 兜底：使用第一个候选（即使不存在，后续会逐源跳过）
        skills_root = candidate_roots[0]
        print(f"[警告] 未找到有效的 skills_root，使用推断路径: {skills_root}")

    # 2. 加载各数据源
    config_path = skill_dir / "config" / "domains.json"
    if not config_path.exists():
        print(f"[错误] 找不到领域配置文件：{config_path}", file=sys.stderr)
        sys.exit(1)

    domains_config: dict[str, Any] = json.loads(
        config_path.read_text(encoding="utf-8")
    )

    all_raw: list[dict[str, Any]] = []
    sources_found: list[str] = []

    for source in SOURCES:
        items = load_source(skills_root, source)
        if items:
            sources_found.append(source["name"])
            all_raw.extend(items)

    if not all_raw:
        print(
            "\n[错误] 所有数据源均无数据！请先运行以下技能采集数据：\n"
            "  - baidu-hot-cn-1\n"
            "  - toutiao-news-trends-0\n"
            "  - weibo-fresh-posts-0\n"
            "  - zhihu-fetcher",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"\n共加载原始条目：{len(all_raw)} 条，来源：{sources_found}")

    # 3. 去重
    deduped = deduplicate(all_raw)
    print(f"去重后：{len(deduped)} 条")

    # 4. 导入 filter 模块（同目录）
    scripts_dir = Path(__file__).resolve().parent
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))

    from filter import score_items  # type: ignore[import]

    # 5. 评分过滤
    scored = score_items(deduped, domain_filter, domains_config)
    print(f"领域 [{domain_filter}] 过滤后：{len(scored)} 条")

    # 6. 排序 + 截取 Top N
    scored.sort(key=lambda x: x.get("score", 0), reverse=True)
    top_items = scored[:top_n]

    # 赋予排名
    for i, item in enumerate(top_items, start=1):
        item["rank"] = i

    # 7. 统计
    domain_dist: dict[str, int] = {}
    for item in top_items:
        d = item.get("domain", "其他")
        domain_dist[d] = domain_dist.get(d, 0) + 1

    top_themes = [item["title"][:20] for item in top_items[:5]]

    summary = {
        "total_items": len(top_items),
        "top_themes": top_themes,
        "domain_distribution": domain_dist,
    }

    # 8. 构建输出数据
    output_items = []
    for item in top_items:
        output_items.append(
            {
                "rank": item.get("rank"),
                "title": item.get("title", ""),
                "score": item.get("score", 0),
                "sources": item.get("sources", []),
                "domain": item.get("domain", "其他"),
                "heat": item.get("heat", 0),
                "url": item.get("url", ""),
                "fetched_at": item.get("fetched_at", ""),
            }
        )

    output_data: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "domain_filter": domain_filter,
        "sources_used": sources_found,
        "summary": summary,
        "items": output_items,
    }

    # 9. 写入 JSON
    data_dir = skill_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    json_path = data_dir / "trend_latest.json"
    json_path.write_text(
        json.dumps(output_data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nJSON 数据已写入：{json_path}")

    # 10. 生成 HTML 报告
    from render_html import render  # type: ignore[import]

    html_path = data_dir / "trend_report.html"
    render(output_data, html_path)

    # 11. 打印摘要
    print("\n" + "=" * 60)
    print(f"  PM 趋势雷达 | 领域：{domain_filter} | {output_data['generated_at']}")
    print("=" * 60)
    print(f"\nTop {min(10, len(top_items))} 趋势：\n")
    for item in top_items[:10]:
        sources_str = "+".join(
            {"baidu": "百度", "toutiao": "头条", "weibo": "微博", "zhihu": "知乎"}.get(s, s)
            for s in item.get("sources", [])
        )
        print(
            f"  #{item['rank']:>2} [{item['domain']:^4}] "
            f"{item['title'][:40]:<40} | {sources_str} | 分:{item['score']}"
        )

    print("\n领域分布：")
    for d, cnt in sorted(domain_dist.items(), key=lambda x: -x[1]):
        print(f"  {d}: {cnt} 条")

    print(f"\n数据来源：{' | '.join(sources_found)}")
    print(f"\n✅ 趋势雷达报告已生成：{html_path}")


if __name__ == "__main__":
    main()
