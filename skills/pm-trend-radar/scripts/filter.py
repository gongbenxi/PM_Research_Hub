"""
filter.py - 领域过滤与评分模块
PM 趋势雷达的核心评分逻辑，仅使用标准库
"""

from __future__ import annotations

import re
from typing import Any


def _match_domain(title: str, keywords: list[str]) -> bool:
    """检查 title 是否包含任意一个关键词（大小写不敏感）"""
    title_lower = title.lower()
    for kw in keywords:
        if kw.lower() in title_lower:
            return True
    return False


def _keyword_score(title: str, keywords: list[str]) -> float:
    """返回 title 命中关键词的数量（用于细化打分）"""
    title_lower = title.lower()
    count = sum(1 for kw in keywords if kw.lower() in title_lower)
    return float(count)


def _normalize_heat(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """将 heat 字段归一化到 0-100，基于列表中的最大值"""
    max_heat = max((item.get("heat", 0) or 0 for item in items), default=1)
    if max_heat == 0:
        max_heat = 1
    for item in items:
        raw = item.get("heat", 0) or 0
        item["heat_norm"] = round(raw / max_heat * 100, 2)
    return items


def _multi_source_bonus(sources: list[str]) -> float:
    """多源加成系数：1源=1.0，2源=1.2，3源及以上=1.5"""
    n = len(set(sources))
    if n >= 3:
        return 1.5
    elif n == 2:
        return 1.2
    return 1.0


def score_items(
    items: list[dict[str, Any]],
    domain_filter: str,
    domains_config: dict[str, Any],
) -> list[dict[str, Any]]:
    """
    对条目列表进行领域过滤与综合评分。

    参数：
        items: 原始条目列表，每条至少含 title、heat、sources 字段
        domain_filter: 目标领域名称，如 "AI"、"电商"；传 "ALL" 则匹配所有领域
        domains_config: domains.json 解析后的字典

    返回：
        带有 score、domain、heat_norm 字段的条目列表（已过滤掉不匹配条目）
    """
    # 归一化热度
    items = _normalize_heat(list(items))

    scored: list[dict[str, Any]] = []

    for item in items:
        title = item.get("title", "") or ""
        heat_norm = item.get("heat_norm", 0.0)
        sources = item.get("sources", []) or []
        bonus = _multi_source_bonus(sources)

        if domain_filter == "ALL":
            # 对所有领域分别匹配，取最高得分
            best_score = 0.0
            best_domain = "其他"
            for domain_name, domain_cfg in domains_config.items():
                keywords = domain_cfg.get("include", [])
                weight = domain_cfg.get("weight", 1.0)
                if _match_domain(title, keywords):
                    kw_cnt = _keyword_score(title, keywords)
                    # 多关键词命中额外加成（最多 +20%）
                    kw_bonus = min(1.0 + kw_cnt * 0.05, 1.2)
                    candidate = round(heat_norm * weight * bonus * kw_bonus, 2)
                    if candidate > best_score:
                        best_score = candidate
                        best_domain = domain_name
            if best_score > 0:
                item["score"] = best_score
                item["domain"] = best_domain
                scored.append(item)
        else:
            # 指定单一领域
            domain_cfg = domains_config.get(domain_filter)
            if domain_cfg is None:
                # 未知领域，全部纳入，使用默认权重
                item["score"] = round(heat_norm * bonus, 2)
                item["domain"] = domain_filter
                scored.append(item)
            else:
                keywords = domain_cfg.get("include", [])
                weight = domain_cfg.get("weight", 1.0)
                if _match_domain(title, keywords):
                    kw_cnt = _keyword_score(title, keywords)
                    kw_bonus = min(1.0 + kw_cnt * 0.05, 1.2)
                    item["score"] = round(heat_norm * weight * bonus * kw_bonus, 2)
                    item["domain"] = domain_filter
                    scored.append(item)

    return scored
