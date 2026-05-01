"""
render_html.py - HTML 报告生成模块
读取 trend_latest.json，生成自包含的可交互 HTML 报告
仅使用 Python 标准库
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


# 来源平台颜色配置
SOURCE_COLORS: dict[str, str] = {
    "baidu": "#4e6ef2",      # 百度蓝
    "toutiao": "#e8321a",    # 头条红
    "weibo": "#ff8200",      # 微博橙
    "zhihu": "#0084ff",      # 知乎蓝蓝
}

SOURCE_LABELS: dict[str, str] = {
    "baidu": "百度",
    "toutiao": "头条",
    "weibo": "微博",
    "zhihu": "知乎",
}


def _source_badge(source: str) -> str:
    color = SOURCE_COLORS.get(source, "#888888")
    label = SOURCE_LABELS.get(source, source)
    return (
        f'<span class="source-badge" style="background:{color}">{label}</span>'
    )


def _domain_button(domain: str, active: bool = False) -> str:
    cls = "domain-btn active" if active else "domain-btn"
    return f'<button class="{cls}" onclick="filterDomain(\'{domain}\')">{domain}</button>'


def render(data: dict, output_path: Path) -> None:
    """生成 HTML 报告并写入 output_path"""
    generated_at = data.get("generated_at", "")
    domain_filter = data.get("domain_filter", "ALL")
    items = data.get("items", [])
    summary = data.get("summary", {})
    domain_dist = summary.get("domain_distribution", {})
    sources_used = data.get("sources_used", [])

    # 收集所有出现的领域
    all_domains = sorted(set(item.get("domain", "其他") for item in items))

    # 域按钮
    domain_buttons = _domain_button("ALL", active=(domain_filter == "ALL"))
    for d in all_domains:
        domain_buttons += "\n    " + _domain_button(d, active=(domain_filter == d))

    # 趋势卡片
    cards_html = ""
    for item in items:
        rank = item.get("rank", "")
        title = item.get("title", "")
        score = item.get("score", 0)
        domain = item.get("domain", "其他")
        heat = item.get("heat", 0) or 0
        url = item.get("url", "") or ""
        sources = item.get("sources", []) or []

        badges = "".join(_source_badge(s) for s in sources)

        # 热度格式化
        if isinstance(heat, (int, float)) and heat >= 10000:
            heat_str = f"{heat / 10000:.1f}万"
        else:
            heat_str = str(heat)

        title_html = (
            f'<a href="{url}" target="_blank" rel="noopener">{title}</a>'
            if url
            else title
        )

        cards_html += f"""
    <div class="card" data-domain="{domain}">
      <div class="card-rank">#{rank}</div>
      <div class="card-body">
        <div class="card-title">{title_html}</div>
        <div class="card-meta">
          <span class="domain-tag">{domain}</span>
          {badges}
          <span class="heat-label">热度 {heat_str}</span>
          <span class="score-label">综合分 {score}</span>
        </div>
      </div>
    </div>"""

    # 领域分布统计
    dist_html = ""
    for d, cnt in sorted(domain_dist.items(), key=lambda x: -x[1]):
        dist_html += f'<div class="dist-item"><span class="dist-name">{d}</span><span class="dist-count">{cnt} 条</span></div>\n    '

    # 来源统计
    source_stats_html = ""
    for s in sources_used:
        label = SOURCE_LABELS.get(s, s)
        color = SOURCE_COLORS.get(s, "#888")
        cnt = sum(1 for item in items if s in (item.get("sources") or []))
        source_stats_html += (
            f'<span class="src-stat" style="border-color:{color};color:{color}">'
            f'{label}: {cnt} 条</span>\n    '
        )

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>PM 趋势雷达</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
                   "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
      background: #f5f6fa;
      color: #222;
      min-height: 100vh;
    }}
    header {{
      background: linear-gradient(135deg, #1a1a2e 0%, #16213e 60%, #0f3460 100%);
      color: #fff;
      padding: 28px 32px 20px;
    }}
    header h1 {{
      font-size: 2rem;
      font-weight: 700;
      letter-spacing: 0.02em;
    }}
    header .meta {{
      margin-top: 6px;
      font-size: 0.85rem;
      opacity: 0.75;
    }}
    .toolbar {{
      background: #fff;
      padding: 14px 32px;
      border-bottom: 1px solid #e8e8e8;
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      align-items: center;
    }}
    .toolbar-label {{
      font-size: 0.82rem;
      color: #888;
      margin-right: 4px;
    }}
    .domain-btn {{
      padding: 5px 14px;
      border: 1.5px solid #d0d0d0;
      border-radius: 20px;
      background: #fff;
      color: #555;
      cursor: pointer;
      font-size: 0.82rem;
      transition: all 0.15s;
    }}
    .domain-btn:hover {{ border-color: #4e6ef2; color: #4e6ef2; }}
    .domain-btn.active {{
      background: #4e6ef2;
      border-color: #4e6ef2;
      color: #fff;
    }}
    .main {{
      max-width: 860px;
      margin: 24px auto;
      padding: 0 16px;
    }}
    .card {{
      background: #fff;
      border-radius: 10px;
      padding: 16px 20px;
      margin-bottom: 12px;
      display: flex;
      align-items: flex-start;
      gap: 16px;
      box-shadow: 0 1px 4px rgba(0,0,0,0.07);
      transition: box-shadow 0.15s;
    }}
    .card:hover {{ box-shadow: 0 4px 16px rgba(0,0,0,0.12); }}
    .card.hidden {{ display: none; }}
    .card-rank {{
      font-size: 1.3rem;
      font-weight: 700;
      color: #bbb;
      min-width: 42px;
      text-align: center;
      padding-top: 2px;
    }}
    .card:nth-child(-n+3) .card-rank {{ color: #e8321a; }}
    .card-body {{ flex: 1; }}
    .card-title {{
      font-size: 1rem;
      font-weight: 600;
      line-height: 1.45;
      margin-bottom: 8px;
    }}
    .card-title a {{ color: #222; text-decoration: none; }}
    .card-title a:hover {{ color: #4e6ef2; text-decoration: underline; }}
    .card-meta {{
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      align-items: center;
      font-size: 0.78rem;
    }}
    .domain-tag {{
      background: #f0f2ff;
      color: #4e6ef2;
      border-radius: 4px;
      padding: 2px 8px;
      font-weight: 600;
    }}
    .source-badge {{
      color: #fff;
      border-radius: 4px;
      padding: 2px 7px;
      font-size: 0.75rem;
    }}
    .heat-label {{ color: #aaa; }}
    .score-label {{
      margin-left: 4px;
      color: #e8321a;
      font-weight: 600;
    }}
    .stats-section {{
      background: #fff;
      border-radius: 10px;
      padding: 20px 24px;
      margin-bottom: 12px;
      box-shadow: 0 1px 4px rgba(0,0,0,0.07);
    }}
    .stats-section h3 {{
      font-size: 0.9rem;
      color: #888;
      margin-bottom: 12px;
      font-weight: 600;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }}
    .dist-item {{
      display: flex;
      justify-content: space-between;
      padding: 6px 0;
      border-bottom: 1px solid #f0f0f0;
      font-size: 0.9rem;
    }}
    .dist-item:last-child {{ border-bottom: none; }}
    .dist-count {{ color: #4e6ef2; font-weight: 600; }}
    .src-stat {{
      display: inline-block;
      border: 1.5px solid;
      border-radius: 4px;
      padding: 3px 10px;
      font-size: 0.82rem;
      margin: 4px 4px 4px 0;
      font-weight: 600;
    }}
    footer {{
      text-align: center;
      color: #bbb;
      font-size: 0.8rem;
      padding: 24px;
    }}
    .no-results {{
      text-align: center;
      color: #aaa;
      padding: 40px;
      font-size: 1rem;
    }}
  </style>
</head>
<body>

<header>
  <h1>PM 趋势雷达</h1>
  <div class="meta">
    生成时间：{generated_at} &nbsp;|&nbsp;
    当前领域：{domain_filter} &nbsp;|&nbsp;
    共 {len(items)} 条趋势
  </div>
</header>

<div class="toolbar">
  <span class="toolbar-label">领域筛选：</span>
  {domain_buttons}
</div>

<div class="main">

  <div class="stats-section">
    <h3>数据来源</h3>
    {source_stats_html}
  </div>

  <div id="cards-container">
    {cards_html}
  </div>

  <div class="no-results" id="no-results" style="display:none">
    当前领域暂无数据
  </div>

  <div class="stats-section">
    <h3>领域分布</h3>
    {dist_html}
  </div>

</div>

<footer>
  由 PM 趋势雷达自动生成 &mdash; 数据来源：百度 / 头条 / 微博 / 知乎
</footer>

<script>
  var currentDomain = "{domain_filter}";

  function filterDomain(domain) {{
    currentDomain = domain;

    // 更新按钮状态
    document.querySelectorAll('.domain-btn').forEach(function(btn) {{
      btn.classList.toggle('active', btn.textContent === domain);
    }});

    // 过滤卡片
    var cards = document.querySelectorAll('.card');
    var visible = 0;
    cards.forEach(function(card) {{
      if (domain === 'ALL' || card.dataset.domain === domain) {{
        card.classList.remove('hidden');
        visible++;
      }} else {{
        card.classList.add('hidden');
      }}
    }});

    document.getElementById('no-results').style.display = visible === 0 ? 'block' : 'none';
  }}
</script>

</body>
</html>
"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")
    print(f"HTML 报告已写入：{output_path}")


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="生成 PM 趋势雷达 HTML 报告")
    parser.add_argument(
        "--json",
        default=None,
        help="trend_latest.json 路径（默认自动推断）",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="输出 HTML 路径（默认自动推断）",
    )
    args = parser.parse_args()

    skill_dir = Path(__file__).resolve().parent.parent
    json_path = Path(args.json) if args.json else skill_dir / "data" / "trend_latest.json"
    output_path = Path(args.output) if args.output else skill_dir / "data" / "trend_report.html"

    if not json_path.exists():
        print(f"错误：找不到 JSON 文件 {json_path}", file=sys.stderr)
        sys.exit(1)

    data = json.loads(json_path.read_text(encoding="utf-8"))
    render(data, output_path)


if __name__ == "__main__":
    main()
