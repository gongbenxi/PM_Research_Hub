"""
cross_validate.py — 多源交叉验证模块

根据信号在不同平台出现的次数计算可信度：
- 1 个平台 -> confidence = "low"
- 2 个平台 -> confidence = "medium"
- 3 个平台 -> confidence = "high"

同一事件的判定规则：相同 title（忽略大小写）且发布时间在 24 小时以内。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any


def _parse_dt(ts: str | None) -> datetime | None:
    """宽松解析 ISO-8601 时间字符串，失败时返回 None。"""
    if not ts:
        return None
    for fmt in (
        "%Y-%m-%dT%H:%M:%S%z",
        "%Y-%m-%dT%H:%M:%S.%f%z",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(ts[:26], fmt)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except ValueError:
            continue
    return None


def _same_event(a: dict, b: dict) -> bool:
    """判断两条记录是否属于同一事件（相同标题 + 24h 内）。"""
    title_a = (a.get("title") or "").strip().lower()
    title_b = (b.get("title") or "").strip().lower()
    if not title_a or title_a != title_b:
        return False

    # 取各自第一条 source 的时间做比较
    time_a = _parse_dt(
        (a.get("sources") or [{}])[0].get("published_at") or a.get("first_seen")
    )
    time_b = _parse_dt(
        (b.get("sources") or [{}])[0].get("published_at") or b.get("first_seen")
    )
    if time_a is None or time_b is None:
        return True  # 无时间信息时只按标题判断
    return abs((time_a - time_b).total_seconds()) <= 86400  # 24 h


def _merge_items(base: dict, incoming: dict) -> dict:
    """将 incoming 的 sources 合并进 base，保持 URL 去重。"""
    existing_urls = {s.get("url") for s in base.get("sources", [])}
    for src in incoming.get("sources", []):
        if src.get("url") not in existing_urls:
            base["sources"].append(src)
            existing_urls.add(src.get("url"))
    # 保留最早的 first_seen
    fs_base = _parse_dt(base.get("first_seen"))
    fs_inc = _parse_dt(incoming.get("first_seen"))
    if fs_base and fs_inc and fs_inc < fs_base:
        base["first_seen"] = incoming["first_seen"]
    return base


def _assign_confidence(item: dict) -> str:
    """根据来源平台数量分配可信度。"""
    platforms = {s.get("platform") for s in item.get("sources", []) if s.get("platform")}
    n = len(platforms)
    if n >= 3:
        return "high"
    elif n == 2:
        return "medium"
    else:
        return "low"


def validate(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    输入: items 列表，每个 item 含 sources 列表（每个 source 含 platform、url、published_at）。
    输出: 合并同一事件后，添加 confidence 字段的 items 列表。
    """
    merged: list[dict] = []

    for item in items:
        # 确保 sources 字段存在
        if "sources" not in item:
            item["sources"] = []

        matched = False
        for existing in merged:
            if _same_event(existing, item):
                _merge_items(existing, item)
                matched = True
                break

        if not matched:
            # 深拷贝，避免修改原始数据
            new_item = dict(item)
            new_item["sources"] = list(item.get("sources", []))
            merged.append(new_item)

    # 为每条记录标注可信度
    for item in merged:
        item["confidence"] = _assign_confidence(item)

    return merged
