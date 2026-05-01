"""
intel_scan.py — 竞品情报主扫描脚本

从 rss_fetcher、zhihu-fetcher、weibo-fresh-posts-0 三个数据库中
扫描竞品相关信号，经多源交叉验证后输出 JSON 报告和 Markdown 简报。

用法:
    python3 intel_scan.py                          # 全部竞品，默认 48h 窗口
    python3 intel_scan.py --competitor openai      # 仅扫描指定竞品
    python3 intel_scan.py --window 72              # 自定义时间窗口（小时）
    python3 intel_scan.py --skills-root /path/to/skills
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 路径推断
# ---------------------------------------------------------------------------

SKILL_DIR = Path(__file__).resolve().parent.parent


def _find_skills_root() -> Path:
    """
    推断 skills 根目录：
    1. scripts/ -> pm-competitor-intel/ -> skills/  （相对路径推断）
    2. 备选：~/.claude/skills/
    """
    candidate = SKILL_DIR.parent  # skills/
    if (candidate / "rss_fetcher").exists() or (candidate / "zhihu-fetcher").exists():
        return candidate
    alt = Path.home() / ".claude" / "skills"
    if alt.exists():
        return alt
    return candidate  # 返回推断值，缺失的 DB 会被 graceful 跳过


# ---------------------------------------------------------------------------
# 时间辅助
# ---------------------------------------------------------------------------

def _utcnow() -> datetime:
    return datetime.now(tz=timezone.utc)


def _parse_dt(ts: str | int | float | None) -> datetime | None:
    if ts is None or ts == "":
        return None
    # Unix 时间戳（整数或浮点）
    if isinstance(ts, (int, float)):
        try:
            return datetime.fromtimestamp(int(ts), tz=timezone.utc)
        except Exception:
            return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(str(ts)[:26], fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%S+00:00")


# ---------------------------------------------------------------------------
# 数据库扫描
# ---------------------------------------------------------------------------

def _glob_dbs(skills_root: Path, skill_name: str) -> list[Path]:
    return list((skills_root / skill_name / "data").glob("*.db"))


def _scan_rss(skills_root: Path, since: datetime) -> list[dict]:
    """从 rss_fetcher 数据库读取 articles 表。"""
    results: list[dict] = []
    dbs = _glob_dbs(skills_root, "rss_fetcher")
    if not dbs:
        print("[intel_scan] 警告：未找到 rss_fetcher 数据库，跳过", file=sys.stderr)
        return results

    for db_path in dbs:
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            # 先查询实际存在的列，兼容不同版本的 rss_fetcher 表结构
            cur.execute("PRAGMA table_info(articles)")
            existing_cols = {r["name"] for r in cur.fetchall()}
            summary_col = "summary" if "summary" in existing_cols else "content" if "content" in existing_cols else None
            select_summary = f", {summary_col}" if summary_col else ""
            cur.execute(
                f"""
                SELECT title, url, published_at{select_summary}
                FROM articles
                ORDER BY published_at DESC
                """
            )
            for row in cur.fetchall():
                results.append(
                    {
                        "platform": "rss",
                        "title": row["title"] or "",
                        "url": row["url"] or "",
                        "published_at": row["published_at"] or "",
                        "summary": (row[summary_col] if summary_col else "") or "",
                    }
                )
            conn.close()
        except Exception as e:
            print(f"[intel_scan] 警告：读取 {db_path} 失败 — {e}", file=sys.stderr)

    return results


def _scan_zhihu(skills_root: Path, since: datetime) -> list[dict]:
    """从 zhihu-fetcher 数据库读取 articles 表。"""
    results: list[dict] = []
    dbs = _glob_dbs(skills_root, "zhihu-fetcher")
    if not dbs:
        print("[intel_scan] 警告：未找到 zhihu-fetcher 数据库，跳过", file=sys.stderr)
        return results

    for db_path in dbs:
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            # 知乎表字段尝试读取 heat（热度）
            cur.execute(
                """
                SELECT title, url, heat, summary
                FROM articles
                ORDER BY rowid DESC
                """
            )
            for row in cur.fetchall():
                results.append(
                    {
                        "platform": "zhihu",
                        "title": row["title"] or "",
                        "url": row["url"] or "",
                        "published_at": "",
                        "summary": row["summary"] or "",
                        "heat": row["heat"] or 0,
                    }
                )
            conn.close()
        except Exception as e:
            print(f"[intel_scan] 警告：读取 {db_path} 失败 — {e}", file=sys.stderr)

    return results


def _scan_weibo(skills_root: Path, since: datetime) -> list[dict]:
    """从 weibo-fresh-posts-0 数据库读取 hot_items 表。"""
    results: list[dict] = []
    dbs = _glob_dbs(skills_root, "weibo-fresh-posts-0")
    if not dbs:
        print("[intel_scan] 警告：未找到 weibo-fresh-posts-0 数据库，跳过", file=sys.stderr)
        return results

    for db_path in dbs:
        try:
            conn = sqlite3.connect(str(db_path))
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(
                """
                SELECT title, url, heat
                FROM hot_items
                ORDER BY rowid DESC
                """
            )
            for row in cur.fetchall():
                results.append(
                    {
                        "platform": "weibo",
                        "title": row["title"] or "",
                        "url": row["url"] or "",
                        "published_at": "",
                        "summary": "",
                        "heat": row["heat"] or 0,
                    }
                )
            conn.close()
        except Exception as e:
            print(f"[intel_scan] 警告：读取 {db_path} 失败 — {e}", file=sys.stderr)

    return results


# ---------------------------------------------------------------------------
# 关键词匹配
# ---------------------------------------------------------------------------

def _matches_competitor(record: dict, keywords: list[str]) -> bool:
    """在 title 和 summary 中检索关键词（不区分大小写）。"""
    text = " ".join(
        [record.get("title") or "", record.get("summary") or ""]
    ).lower()
    return any(kw.lower() in text for kw in keywords)


# ---------------------------------------------------------------------------
# 聚合：将原始记录按竞品分组，构建 item 结构
# ---------------------------------------------------------------------------

def _build_items(
    all_records: list[dict],
    competitors: list[dict],
    window_hours: int,
    target_ids: set[str] | None,
) -> dict[str, list[dict]]:
    """
    返回 {competitor_id: [item, ...]} 字典。
    item 结构:
      {
        competitor_id, competitor_name,
        title, summary,
        sources: [{platform, url, published_at}],
        first_seen,
        signal_type,
      }
    """
    since = _utcnow() - timedelta(hours=window_hours)

    # 按 (competitor_id, title_lower) 聚合
    aggregated: dict[tuple[str, str], dict] = {}

    for rec in all_records:
        # 时间过滤（仅对有时间的记录；无时间的记录也纳入）
        pub_dt = _parse_dt(rec.get("published_at"))
        if pub_dt is not None and pub_dt < since:
            continue

        title = (rec.get("title") or "").strip()
        if not title:
            continue

        for comp in competitors:
            cid = comp["id"]
            if target_ids and cid not in target_ids:
                continue
            if not _matches_competitor(rec, comp["keywords"]):
                continue

            key = (cid, title.lower())
            source_entry = {
                "platform": rec.get("platform", "unknown"),
                "url": rec.get("url", ""),
                "published_at": rec.get("published_at", ""),
            }

            if key not in aggregated:
                aggregated[key] = {
                    "competitor_id": cid,
                    "competitor_name": comp["name"],
                    "title": title,
                    "summary": rec.get("summary", ""),
                    "sources": [source_entry],
                    "first_seen": rec.get("published_at", _iso(_utcnow())),
                    "signal_type": "news",
                }
            else:
                existing = aggregated[key]
                # 避免同一 URL 重复
                existing_urls = {s["url"] for s in existing["sources"]}
                if source_entry["url"] not in existing_urls:
                    existing["sources"].append(source_entry)
                # 更新 first_seen 为最早时间
                if pub_dt:
                    cur_fs = _parse_dt(existing["first_seen"])
                    if cur_fs is None or pub_dt < cur_fs:
                        existing["first_seen"] = rec.get("published_at", "")
                # 补充 summary（若原来没有）
                if not existing["summary"] and rec.get("summary"):
                    existing["summary"] = rec["summary"]

    # 按竞品分组
    by_comp: dict[str, list[dict]] = {}
    for (cid, _), item in aggregated.items():
        by_comp.setdefault(cid, []).append(item)

    return by_comp


# ---------------------------------------------------------------------------
# 时间线持久化
# ---------------------------------------------------------------------------

def _update_timeline(timeline_path: Path, new_items: list[dict]) -> None:
    """将 new_items 追加到 intel_timeline.json，按 URL 去重。"""
    existing: list[dict] = []
    if timeline_path.exists():
        try:
            with open(timeline_path, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = []

    existing_urls: set[str] = set()
    for item in existing:
        for src in item.get("sources", []):
            if src.get("url"):
                existing_urls.add(src["url"])

    added = 0
    for item in new_items:
        # 该 item 的所有 URL 都不在已有记录中，才追加
        item_urls = {s["url"] for s in item.get("sources", []) if s.get("url")}
        if not item_urls or item_urls.issubset(existing_urls):
            continue
        existing.append(item)
        existing_urls.update(item_urls)
        added += 1

    timeline_path.parent.mkdir(parents=True, exist_ok=True)
    with open(timeline_path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)

    print(f"[intel_scan] 时间线更新：新增 {added} 条，累计 {len(existing)} 条")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="竞品情报扫描器")
    parser.add_argument(
        "--competitor",
        default="all",
        help="指定竞品 id（默认 all）",
    )
    parser.add_argument(
        "--window",
        type=int,
        default=48,
        help="扫描时间窗口（小时，默认 48）",
    )
    parser.add_argument(
        "--skills-root",
        type=Path,
        default=None,
        help="skills 根目录（默认自动推断）",
    )
    args = parser.parse_args()

    skills_root: Path = args.skills_root or _find_skills_root()
    window_hours: int = args.window
    competitor_arg: str = args.competitor

    print(f"[intel_scan] skills 根目录：{skills_root}")
    print(f"[intel_scan] 时间窗口：{window_hours} 小时")

    # 读取竞品配置
    config_path = SKILL_DIR / "config" / "competitors.json"
    if not config_path.exists():
        print(f"[intel_scan] 错误：未找到竞品配置 {config_path}", file=sys.stderr)
        sys.exit(1)

    with open(config_path, encoding="utf-8") as f:
        config = json.load(f)
    competitors: list[dict] = config.get("competitors", [])

    target_ids: set[str] | None = None
    if competitor_arg != "all":
        target_ids = {competitor_arg}
        matched = [c for c in competitors if c["id"] == competitor_arg]
        if not matched:
            print(
                f"[intel_scan] 错误：未找到竞品 id '{competitor_arg}'",
                file=sys.stderr,
            )
            sys.exit(1)

    monitored_ids = (
        [c["id"] for c in competitors]
        if target_ids is None
        else list(target_ids)
    )
    print(f"[intel_scan] 监控竞品：{', '.join(monitored_ids)}")

    # 从三个数据源扫描
    since = _utcnow() - timedelta(hours=window_hours)
    all_records: list[dict] = []
    all_records.extend(_scan_rss(skills_root, since))
    all_records.extend(_scan_zhihu(skills_root, since))
    all_records.extend(_scan_weibo(skills_root, since))
    print(f"[intel_scan] 原始记录总数：{len(all_records)}")

    # 按竞品聚合
    by_comp = _build_items(all_records, competitors, window_hours, target_ids)

    # 拍平为列表，调用交叉验证
    flat_items: list[dict] = []
    for items in by_comp.values():
        flat_items.extend(items)

    # 导入交叉验证模块（同目录）
    sys.path.insert(0, str(Path(__file__).parent))
    from cross_validate import validate  # noqa: E402

    validated_items = validate(flat_items)

    # 按时间倒序排列
    def _sort_key(x: dict) -> str:
        return x.get("first_seen") or ""

    validated_items.sort(key=_sort_key, reverse=True)

    # 统计
    high_conf = sum(1 for i in validated_items if i.get("confidence") == "high")

    # 输出 intel_latest.json
    data_dir = SKILL_DIR / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    latest_path = data_dir / "intel_latest.json"

    output: dict[str, Any] = {
        "generated_at": _iso(_utcnow()),
        "scan_window_hours": window_hours,
        "competitors_monitored": monitored_ids,
        "total_signals": len(validated_items),
        "high_confidence": high_conf,
        "items": validated_items,
    }

    with open(latest_path, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"[intel_scan] intel_latest.json 已写入：{latest_path}")

    # 更新 intel_timeline.json
    timeline_path = data_dir / "intel_timeline.json"
    _update_timeline(timeline_path, validated_items)

    # 生成 Markdown 简报
    brief_path = data_dir / "intel_brief.md"
    try:
        from render_md import render  # noqa: E402

        md_content = render(output)
        with open(brief_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        print(f"[intel_scan] intel_brief.md 已写入：{brief_path}")
    except Exception as e:
        print(f"[intel_scan] 警告：生成 Markdown 简报失败 — {e}", file=sys.stderr)

    # 打印摘要
    print()
    print("=" * 60)
    print(f"竞品情报扫描完成")
    print(f"  监控竞品：{len(monitored_ids)} 个")
    print(f"  时间窗口：{window_hours} 小时")
    print(f"  发现信号：{len(validated_items)} 条（高可信度 {high_conf} 条）")
    print("=" * 60)

    # 高可信度信号预览
    high_items = [i for i in validated_items if i.get("confidence") == "high"]
    if high_items:
        print()
        print("【高可信度信号预览】")
        for item in high_items[:5]:
            platforms = " + ".join(
                {s.get("platform", "") for s in item.get("sources", [])} - {""}
            )
            ts = (item.get("first_seen") or "")[:16].replace("T", " ")
            print(f"  [{item.get('competitor_name', '')}] {item.get('title', '')}")
            print(f"    来源：{platforms}  时间：{ts}")

    print()
    print(f"✅ 竞品情报已生成：{brief_path}")


if __name__ == "__main__":
    main()
