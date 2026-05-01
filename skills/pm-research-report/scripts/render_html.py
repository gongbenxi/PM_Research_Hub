#!/usr/bin/env python3
"""
render_html.py — 将 PM 调研报告 Markdown 渲染为 HTML

用法:
    python3 render_html.py /path/to/pm_report_20260501.md

输出同目录的 pm_report_20260501.html
"""

import re
import sys
from datetime import datetime
from pathlib import Path


# ---------------------------------------------------------------------------
# Markdown → HTML 转换
# ---------------------------------------------------------------------------

def escape_html(text: str) -> str:
    return (
        text
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def inline_md(text: str) -> str:
    """处理行内格式：**bold**、*italic*、`code`、[text](url)"""
    # **bold**
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    # *italic*
    text = re.sub(r"\*(.+?)\*", r"<em>\1</em>", text)
    # `code`
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    # [text](url)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def parse_table(lines: list[str]) -> str:
    """将 Markdown 表格行列表转为 HTML table"""
    html_rows = []
    is_header_done = False
    for line in lines:
        # 分隔行（纯 - 和 |）跳过
        if re.match(r"^\|[-| :]+\|$", line.strip()):
            is_header_done = True
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if not is_header_done:
            cells_html = "".join(f"<th>{inline_md(escape_html(c))}</th>" for c in cells)
            html_rows.append(f"  <tr>{cells_html}</tr>")
        else:
            cells_html = "".join(f"<td>{inline_md(escape_html(c))}</td>" for c in cells)
            html_rows.append(f"  <tr>{cells_html}</tr>")
    return "<table>\n" + "\n".join(html_rows) + "\n</table>"


def md_to_html_body(md_text: str) -> str:
    """将 Markdown 文本转为 HTML body 内容（不含 <html>/<body> 标签）"""
    lines = md_text.splitlines()
    html_parts: list[str] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        raw = line.rstrip()

        # --- 空行 ---
        if not raw.strip():
            i += 1
            continue

        # --- 水平线 ---
        if re.match(r"^---+$", raw.strip()) or re.match(r"^===+$", raw.strip()):
            html_parts.append("<hr>")
            i += 1
            continue

        # --- 标题 ---
        heading_match = re.match(r"^(#{1,6})\s+(.*)", raw)
        if heading_match:
            level = len(heading_match.group(1))
            content = heading_match.group(2).strip()
            # 生成锚点 id（用于导航）
            anchor = re.sub(r"[^\w一-鿿-]", "", content).lower()
            html_parts.append(f'<h{level} id="{anchor}">{inline_md(escape_html(content))}</h{level}>')
            i += 1
            continue

        # --- blockquote ---
        if raw.startswith(">"):
            bq_lines = []
            while i < len(lines) and lines[i].startswith(">"):
                bq_lines.append(lines[i][1:].lstrip())
                i += 1
            inner = " ".join(bq_lines)
            html_parts.append(f"<blockquote>{inline_md(escape_html(inner))}</blockquote>")
            continue

        # --- 无序列表 ---
        if re.match(r"^[-*+]\s+", raw):
            ul_items = []
            while i < len(lines) and re.match(r"^[-*+]\s+", lines[i].rstrip()):
                item_text = re.sub(r"^[-*+]\s+", "", lines[i].rstrip())
                ul_items.append(f"  <li>{inline_md(escape_html(item_text))}</li>")
                i += 1
            html_parts.append("<ul>\n" + "\n".join(ul_items) + "\n</ul>")
            continue

        # --- 有序列表 ---
        if re.match(r"^\d+\.\s+", raw):
            ol_items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].rstrip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].rstrip())
                ol_items.append(f"  <li>{inline_md(escape_html(item_text))}</li>")
                i += 1
            html_parts.append("<ol>\n" + "\n".join(ol_items) + "\n</ol>")
            continue

        # --- 表格 ---
        if raw.startswith("|") and raw.endswith("|"):
            table_lines = []
            while i < len(lines) and lines[i].rstrip().startswith("|"):
                table_lines.append(lines[i].rstrip())
                i += 1
            html_parts.append(parse_table(table_lines))
            continue

        # --- 代码块 ---
        if raw.startswith("```"):
            lang = raw[3:].strip()
            code_lines = []
            i += 1
            while i < len(lines) and not lines[i].rstrip().startswith("```"):
                code_lines.append(escape_html(lines[i]))
                i += 1
            i += 1  # 跳过结束 ```
            lang_class = f' class="language-{lang}"' if lang else ""
            html_parts.append(f"<pre><code{lang_class}>" + "\n".join(code_lines) + "</code></pre>")
            continue

        # --- 普通段落 ---
        para_lines = []
        while i < len(lines):
            l = lines[i].rstrip()
            if (
                not l.strip()
                or l.startswith("#")
                or l.startswith(">")
                or re.match(r"^[-*+]\s+", l)
                or re.match(r"^\d+\.\s+", l)
                or l.startswith("|")
                or l.startswith("```")
                or re.match(r"^---+$", l.strip())
            ):
                break
            para_lines.append(l)
            i += 1
        if para_lines:
            para_html = "<br>".join(inline_md(escape_html(pl)) for pl in para_lines)
            html_parts.append(f"<p>{para_html}</p>")
        continue

    return "\n".join(html_parts)


# ---------------------------------------------------------------------------
# HTML 模板
# ---------------------------------------------------------------------------

CSS = """
* { box-sizing: border-box; margin: 0; padding: 0; }

body {
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
               "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  font-size: 15px;
  line-height: 1.75;
  color: #2c3e50;
  background: #f5f6fa;
}

/* ── 顶部 Header ── */
#site-header {
  position: fixed;
  top: 0; left: 0; right: 0;
  height: 56px;
  background: #1a2744;
  color: #fff;
  display: flex;
  align-items: center;
  padding: 0 24px;
  z-index: 100;
  box-shadow: 0 2px 8px rgba(0,0,0,0.3);
}
#site-header h1 {
  font-size: 18px;
  font-weight: 600;
  flex: 1;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
#site-header .meta {
  font-size: 12px;
  color: #a0aec0;
  white-space: nowrap;
}

/* ── 布局容器 ── */
#layout {
  display: flex;
  margin-top: 56px;
  min-height: calc(100vh - 56px);
}

/* ── 左侧导航 ── */
#sidebar {
  width: 240px;
  min-width: 240px;
  background: #fff;
  border-right: 1px solid #e2e8f0;
  position: fixed;
  top: 56px;
  bottom: 0;
  left: 0;
  overflow-y: auto;
  padding: 24px 0 40px;
}
#sidebar ul {
  list-style: none;
  padding: 0;
}
#sidebar .nav-title {
  font-size: 11px;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: #718096;
  padding: 0 20px 8px;
}
#sidebar li a {
  display: block;
  padding: 7px 20px;
  font-size: 13.5px;
  color: #4a5568;
  text-decoration: none;
  border-left: 3px solid transparent;
  transition: all 0.15s;
}
#sidebar li a:hover {
  color: #1a2744;
  background: #edf2f7;
}
#sidebar li a.active {
  color: #1a56db;
  border-left-color: #1a56db;
  background: #ebf4ff;
  font-weight: 500;
}

/* ── 右侧内容 ── */
#content {
  margin-left: 240px;
  flex: 1;
  padding: 40px 48px 80px;
}
#content-inner {
  max-width: 860px;
  margin: 0 auto;
}

/* ── 排版 ── */
h1 { font-size: 28px; font-weight: 700; margin: 32px 0 16px; color: #1a2744; }
h2 { font-size: 22px; font-weight: 600; margin: 40px 0 14px; color: #1a2744;
     padding-bottom: 8px; border-bottom: 2px solid #e2e8f0; }
h3 { font-size: 17px; font-weight: 600; margin: 28px 0 10px; color: #2d3748; }
h4 { font-size: 15px; font-weight: 600; margin: 20px 0 8px; color: #4a5568; }

p  { margin: 10px 0; }
hr { border: none; border-top: 1px solid #e2e8f0; margin: 28px 0; }

blockquote {
  border-left: 4px solid #4299e1;
  background: #ebf8ff;
  padding: 12px 18px;
  margin: 16px 0;
  color: #2b6cb0;
  border-radius: 0 6px 6px 0;
  font-style: italic;
}

ul, ol { margin: 10px 0 10px 22px; }
li     { margin: 4px 0; }

code {
  background: #edf2f7;
  padding: 1px 6px;
  border-radius: 4px;
  font-family: "SF Mono", "Fira Code", monospace;
  font-size: 13px;
  color: #c53030;
}
pre {
  background: #1a202c;
  color: #e2e8f0;
  padding: 18px;
  border-radius: 8px;
  overflow-x: auto;
  margin: 16px 0;
  font-size: 13px;
}
pre code { background: none; color: inherit; padding: 0; }

/* ── 表格 ── */
table {
  width: 100%;
  border-collapse: collapse;
  margin: 16px 0;
  font-size: 14px;
  box-shadow: 0 1px 4px rgba(0,0,0,0.06);
  border-radius: 8px;
  overflow: hidden;
}
th {
  background: #1a2744;
  color: #fff;
  padding: 10px 14px;
  text-align: left;
  font-weight: 600;
  font-size: 13px;
}
td {
  padding: 9px 14px;
  border-bottom: 1px solid #e2e8f0;
  vertical-align: top;
}
tr:nth-child(even) td { background: #f7fafc; }
tr:last-child td      { border-bottom: none; }
tr:hover td           { background: #ebf4ff; }

/* ── 打印样式 ── */
@media print {
  #site-header { position: static; }
  #sidebar      { display: none; }
  #content      { margin-left: 0; padding: 20px; }
  #content-inner { max-width: 100%; }
  table { box-shadow: none; }
  th { background: #333 !important; -webkit-print-color-adjust: exact; }
}
"""

JS = """
(function () {
  // 自动生成左侧目录
  const sidebar = document.getElementById('nav-list');
  const headings = document.querySelectorAll('#content-inner h2');
  headings.forEach(function (h) {
    const id = h.getAttribute('id') || h.textContent.trim().replace(/\\s+/g, '-');
    h.setAttribute('id', id);
    const li = document.createElement('li');
    const a  = document.createElement('a');
    a.href = '#' + id;
    a.textContent = h.textContent;
    li.appendChild(a);
    sidebar.appendChild(li);
  });

  // 滚动时高亮当前章节
  const links = sidebar.querySelectorAll('a');
  function onScroll() {
    let current = '';
    headings.forEach(function (h) {
      if (window.scrollY >= h.offsetTop - 80) {
        current = h.getAttribute('id');
      }
    });
    links.forEach(function (a) {
      a.classList.toggle('active', a.getAttribute('href') === '#' + current);
    });
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
})();
"""

HTML_TEMPLATE = """\
<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{REPORT_TITLE}</title>
  <style>
{CSS}
  </style>
</head>
<body>

<header id="site-header">
  <h1>{REPORT_TITLE}</h1>
  <span class="meta">生成时间：{GENERATED_AT}</span>
</header>

<div id="layout">
  <nav id="sidebar">
    <div class="nav-title">目录</div>
    <ul id="nav-list"></ul>
  </nav>

  <main id="content">
    <div id="content-inner">
{BODY_HTML}
    </div>
  </main>
</div>

<script>
{JS}
</script>
</body>
</html>
"""


# ---------------------------------------------------------------------------
# 标题提取（用于 HTML <title> 和 header）
# ---------------------------------------------------------------------------

def extract_title(md_text: str) -> str:
    for line in md_text.splitlines():
        m = re.match(r"^#\s+(.*)", line)
        if m:
            return m.group(1).strip()
    return "PM 调研报告"


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------

def main():
    if len(sys.argv) < 2:
        print("用法: python3 render_html.py <markdown_file>")
        sys.exit(1)

    md_path = Path(sys.argv[1]).resolve()
    if not md_path.exists():
        print(f"[错误] 文件不存在: {md_path}")
        sys.exit(1)

    with open(md_path, encoding="utf-8") as f:
        md_text = f.read()

    title = extract_title(md_text)
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M")

    body_html = md_to_html_body(md_text)

    html = (
        HTML_TEMPLATE
        .replace("{REPORT_TITLE}", escape_html(title))
        .replace("{GENERATED_AT}", escape_html(generated_at))
        .replace("{BODY_HTML}", body_html)
        .replace("{CSS}", CSS)
        .replace("{JS}", JS)
    )

    html_path = md_path.with_suffix(".html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)

    print(f"✅ HTML 报告已生成：{html_path}")


if __name__ == "__main__":
    main()
