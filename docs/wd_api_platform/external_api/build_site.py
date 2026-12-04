#!/usr/bin/env python3
"""从正式 Markdown 协议生成可离线部署的静态 Developer Portal。"""

from __future__ import annotations

import html
import re
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "BeeSmart_WMS_Standard_API_Webhook_Integration_Specification_v1.0.md"
TEMPLATE = ROOT / "site_template"
OUTPUT = ROOT / "site"
ASSETS = OUTPUT / "assets"
CJK = re.compile(r"[\u3400-\u9fff]")


def has_cjk(value: str) -> bool:
    """判断文本是否包含中文字符，用于把双语 Markdown 转成语言片段。"""
    return bool(CJK.search(value))


def split_pair(value: str) -> tuple[str | None, str | None]:
    """识别“中文 / English”形式的单元格、标题或短句。"""
    parts = re.split(r"\s+/\s+", value, maxsplit=1)
    if len(parts) == 2 and (has_cjk(parts[0]) or has_cjk(parts[1])):
        if has_cjk(parts[0]):
            return parts[0].strip(), parts[1].strip()
        return parts[1].strip(), parts[0].strip()
    return None, None


def inline_markup(value: str) -> str:
    """转义 Markdown 行内代码、强调和链接，避免把协议文本当成 HTML 执行。"""
    token_pattern = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^)]+\))")
    result: list[str] = []
    cursor = 0
    for match in token_pattern.finditer(value):
        result.append(html.escape(value[cursor : match.start()]))
        token = match.group(0)
        if token.startswith("`"):
            result.append(f"<code>{html.escape(token[1:-1])}</code>")
        elif token.startswith("**"):
            result.append(f"<strong>{html.escape(token[2:-2])}</strong>")
        else:
            link = re.fullmatch(r"\[([^\]]+)\]\(([^)]+)\)", token)
            assert link
            label, target = link.groups()
            safe_target = target if target.startswith(("https://", "http://", "#", "/")) else "#"
            external = " target=\"_blank\" rel=\"noopener noreferrer\"" if safe_target.startswith(("https://", "http://")) else ""
            result.append(f"<a href=\"{html.escape(safe_target, quote=True)}\"{external}>{html.escape(label)}</a>")
        cursor = match.end()
    result.append(html.escape(value[cursor:]))
    return "".join(result)


def bilingual(value: str, common: bool = True) -> str:
    """输出依当前语言切换的文本片段；代码名等非中文内容保持通用显示。"""
    label = re.match(r"^\*\*(.+?)\s+/\s+(.+?)\*\*(.*)$", value)
    if label and (has_cjk(label.group(1)) or has_cjk(label.group(2))):
        zh_label, en_label, suffix = label.groups()
        if en_label.endswith(":") and not zh_label.endswith((":", "：")):
            zh_label += ":"
        suffix = suffix.strip()
        suffix_zh, suffix_en = split_pair(suffix) if suffix else (None, None)
        if suffix_zh is not None:
            suffix_html = (
                f'<span class="lang-zh" lang="zh-CN">{inline_markup(suffix_zh)}</span>'
                f'<span class="lang-en" lang="en">{inline_markup(suffix_en or "")}</span>'
            )
        elif suffix:
            # “Chinese title” 后的中文正式名称是专名，两个语言界面都应可读。
            suffix_html = f'<span class="language-neutral">{inline_markup(suffix)}</span>'
        else:
            suffix_html = ""
        return (
            f'<span class="lang-zh" lang="zh-CN"><strong>{inline_markup(zh_label)}</strong></span>'
            f'<span class="lang-en" lang="en"><strong>{inline_markup(en_label)}</strong></span>'
            f'{(" " + suffix_html) if suffix_html else ""}'
        )
    zh, en = split_pair(value)
    if zh is not None:
        return (
            f'<span class="lang-zh" lang="zh-CN">{inline_markup(zh)}</span>'
            f'<span class="lang-en" lang="en">{inline_markup(en or "")}</span>'
        )
    if has_cjk(value):
        return f'<span class="lang-zh" lang="zh-CN">{inline_markup(value)}</span>'
    if common:
        return f'<span class="language-neutral">{inline_markup(value)}</span>'
    return f'<span class="lang-en" lang="en">{inline_markup(value)}</span>'


def paired_lines(lines: list[str]) -> str:
    """识别相邻的中文与英文段落，并为界面语言切换生成对应 span。"""
    output: list[str] = []
    index = 0
    while index < len(lines):
        current = lines[index].strip()
        if index + 1 < len(lines):
            following = lines[index + 1].strip()
            if has_cjk(current) and not has_cjk(following) and re.search(r"[A-Za-z]", following):
                output.append(
                    f'<span class="lang-zh" lang="zh-CN">{inline_markup(current)}</span>'
                    f'<span class="lang-en" lang="en">{inline_markup(following)}</span>'
                )
                index += 2
                continue
        output.append(bilingual(current))
        index += 1
    return "<br>".join(output)


def slug_for(title: str, prefix: str, number: int) -> str:
    """创建稳定、无依赖外部库的目录锚点。"""
    zh, en = split_pair(title)
    basis = en or zh or title
    words = re.sub(r"[^a-zA-Z0-9]+", "-", basis.lower()).strip("-")
    return f"{prefix}-{words[:48] or number}"


def render_code(language: str, code: str) -> str:
    """输出本地高亮器可识别的代码块及复制按钮。"""
    clean = code.rstrip("\n")
    escaped = html.escape(clean)
    return (
        f'<div class="code-shell searchable" data-code-language="{html.escape(language)}">'
        f'<div class="code-toolbar"><span>{html.escape(language.upper() or "TEXT")}</span>'
        '<button class="copy-button" type="button" data-copy>Copy</button></div>'
        f'<pre><code class="language-{html.escape(language or "text")}">{escaped}</code></pre>'
        '</div>'
    )


def render_table(rows: list[str]) -> str:
    """渲染 Markdown 表格，并逐格支持中英文切换。"""
    parsed = [[cell.strip() for cell in row.strip().strip("|").split("|")] for row in rows]
    parsed = [row for row in parsed if not all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in row)]
    if not parsed:
        return ""
    header, *body = parsed
    head_html = "".join(f"<th scope=\"col\">{bilingual(cell)}</th>" for cell in header)
    body_html = "".join(
        '<tr class="searchable">' + "".join(f"<td>{bilingual(cell)}</td>" for cell in row) + "</tr>"
        for row in body
    )
    return f'<div class="table-wrap"><table><thead><tr>{head_html}</tr></thead><tbody>{body_html}</tbody></table></div>'


def render_list(items: list[str], ordered: bool = False) -> str:
    """渲染 Markdown 列表；相邻中文和英文条目合并成同一条目。"""
    rendered: list[str] = []
    index = 0
    while index < len(items):
        current = items[index].strip()
        if index + 1 < len(items):
            following = items[index + 1].strip()
            if has_cjk(current) and not has_cjk(following) and re.search(r"[A-Za-z]", following):
                value = (
                    f'<span class="lang-zh" lang="zh-CN">{inline_markup(current)}</span>'
                    f'<span class="lang-en" lang="en">{inline_markup(following)}</span>'
                )
                index += 2
            else:
                value = bilingual(current)
                index += 1
        else:
            value = bilingual(current)
            index += 1
        rendered.append(f'<li class="searchable">{value}</li>')
    tag = "ol" if ordered else "ul"
    return f"<{tag}>{''.join(rendered)}</{tag}>"


def render_document(markdown: str) -> tuple[str, list[dict]]:
    """把协议 Markdown 转成安全的 HTML 正文，并收集左右目录结构。"""
    lines = markdown.splitlines()
    output: list[str] = []
    toc: list[dict] = []
    major_count = 0
    sub_count = 0
    in_section = False
    in_subsection = False
    index = 0

    def close_subsection() -> None:
        nonlocal in_subsection
        if in_subsection:
            output.append("</section>")
            in_subsection = False

    def close_section() -> None:
        nonlocal in_section
        close_subsection()
        if in_section:
            output.append("</section>")
            in_section = False

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()
        if not stripped:
            index += 1
            continue

        fence = re.match(r"^~~~([\w+-]*)\s*$", stripped)
        if fence:
            language = fence.group(1).lower()
            code_lines: list[str] = []
            index += 1
            while index < len(lines) and not re.match(r"^~~~\s*$", lines[index].strip()):
                code_lines.append(lines[index])
                index += 1
            output.append(render_code(language, "\n".join(code_lines)))
            index += 1
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()
            if level == 1:
                output.append(f'<h1 id="spec-title" class="spec-title">{bilingual(title)}</h1>')
            elif level == 2:
                close_section()
                major_count += 1
                sub_count = 0
                item = {"level": 2, "title": title, "id": slug_for(title, "chapter", major_count), "children": []}
                toc.append(item)
                output.append(f'<section class="doc-section" id="{item["id"]}"><h2>{bilingual(title)}</h2>')
                in_section = True
            elif level == 3:
                close_subsection()
                sub_count += 1
                item = {"level": 3, "title": title, "id": slug_for(title, f"section-{major_count}-{sub_count}", sub_count), "children": []}
                if toc:
                    toc[-1]["children"].append(item)
                output.append(f'<section class="doc-subsection" id="{item["id"]}"><h3>{bilingual(title)}</h3>')
                in_subsection = True
            else:
                output.append(f'<h{level} class="nested-heading">{bilingual(title)}</h{level}>')
            index += 1
            continue

        if stripped.startswith("|"):
            table_lines: list[str] = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                table_lines.append(lines[index].strip())
                index += 1
            output.append(render_table(table_lines))
            continue

        if re.match(r"^(?:-\s+|\*\s+|\d+\.\s+)", stripped):
            ordered = bool(re.match(r"^\d+\.\s+", stripped))
            list_items: list[str] = []
            pattern = r"^(?:-\s+|\*\s+|\d+\.\s+)"
            while index < len(lines) and re.match(pattern, lines[index].strip()):
                list_items.append(re.sub(pattern, "", lines[index].strip(), count=1))
                index += 1
            output.append(render_list(list_items, ordered))
            continue

        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while index < len(lines) and lines[index].strip().startswith(">"):
                quote_lines.append(re.sub(r"^>\s?", "", lines[index].strip()))
                index += 1
            output.append(f'<blockquote class="searchable">{paired_lines(quote_lines)}</blockquote>')
            continue

        paragraph: list[str] = [stripped]
        index += 1
        while index < len(lines):
            candidate = lines[index].strip()
            if not candidate or candidate.startswith(("~~~", "|", "#", ">")) or re.match(r"^(?:-\s+|\*\s+|\d+\.\s+)", candidate):
                break
            paragraph.append(candidate)
            index += 1
        output.append(f'<p class="searchable">{paired_lines(paragraph)}</p>')

    close_section()
    return "\n".join(output), toc


def nav_link(item: dict, nested: bool = False) -> str:
    """生成侧边目录链接并保留双语标题。"""
    css = "nav-link nested" if nested else "nav-link"
    return f'<a class="{css}" href="#{item["id"]}">{bilingual(item["title"])}</a>'


def build_navigation(toc: list[dict]) -> tuple[str, str]:
    """按接入指南、标准 API、Webhook 和运行规范生成左右导航。"""
    left_groups: list[tuple[str, list[dict]]] = []
    for item in toc:
        title = item["title"]
        zh, en = split_pair(title)
        title_for_match = zh or en or title
        if title_for_match.startswith(("1.", "2.", "3.")):
            group = "Getting started / 接入指南"
        elif title_for_match.startswith("4."):
            group = "Standard APIs / 标准 API"
        elif title_for_match.startswith("5."):
            group = "Webhooks / Webhook 通知"
        else:
            group = "Operations / 调用与运维"
        if not left_groups or left_groups[-1][0] != group:
            left_groups.append((group, []))
        left_groups[-1][1].append(item)

    left_html = []
    for group, items in left_groups:
        group_zh, group_en = split_pair(group)
        left_html.append(f'<div class="nav-group"><h3><span class="lang-zh" lang="zh-CN">{group_zh}</span><span class="lang-en" lang="en">{group_en}</span></h3>')
        for item in items:
            left_html.append(nav_link(item))
            for child in item["children"]:
                left_html.append(nav_link(child, nested=True))
        left_html.append("</div>")

    right_html = []
    for item in toc:
        right_html.append(nav_link(item))
        for child in item["children"]:
            right_html.append(nav_link(child, nested=True))
    return "\n".join(left_html), "\n".join(right_html)


def build() -> None:
    """生成可直接静态托管的文件，并复制全部本地资源。"""
    if not SOURCE.is_file():
        raise FileNotFoundError(f"协议 Markdown 不存在: {SOURCE}")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    body, toc = render_document(SOURCE.read_text(encoding="utf-8"))
    left_nav, right_nav = build_navigation(toc)
    for asset in (TEMPLATE / "assets").iterdir():
        if asset.is_file():
            shutil.copy2(asset, ASSETS / asset.name)
    html_document = f'''<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="description" content="BeeSmart WMS Standard API & Webhook Integration Specification v1.0">
  <title>BeeSmart Developer Portal — Standard API & Webhook Specification v1.0</title>
  <link rel="icon" type="image/png" href="assets/beesmart-logo.png">
  <link rel="stylesheet" href="assets/portal.css">
  <script defer src="assets/portal.js"></script>
</head>
<body data-lang="en">
  <a class="skip-link" href="#main-content">Skip to documentation</a>
  <header class="topbar">
    <button class="mobile-menu-button" type="button" aria-label="Open navigation" aria-expanded="false" data-menu-toggle>☰</button>
    <a class="brand" href="#spec-title" aria-label="BeeSmart Developer Portal home">
      <img src="assets/beesmart-logo.png" alt="BeeSmart Wholesale logo" width="140" height="42">
      <span class="brand-divider"></span>
      <span class="brand-title">BeeSmart <strong>Developer Portal</strong></span>
    </a>
    <div class="top-actions">
      <label class="search-box" for="doc-search">
        <span class="search-icon" aria-hidden="true">⌕</span>
        <input id="doc-search" type="search" placeholder="Search documentation" autocomplete="off">
        <kbd>/</kbd>
        <button type="button" class="clear-search" aria-label="Clear search" data-clear-search hidden>×</button>
      </label>
      <div class="language-switch" role="group" aria-label="Language">
        <button type="button" data-lang-switch="en" aria-pressed="true">EN</button>
        <button type="button" data-lang-switch="zh" aria-pressed="false">中文</button>
      </div>
    </div>
  </header>
  <div class="portal-grid">
    <div class="mobile-backdrop" data-menu-close></div>
    <aside class="left-sidebar" aria-label="Documentation directory">
      <div class="sidebar-heading"><span class="eyebrow">DEVELOPER RESOURCES</span><span class="sidebar-title"><span class="lang-en">Documentation</span><span class="lang-zh">文档目录</span></span></div>
      <nav class="left-nav">{left_nav}</nav>
      <div class="sidebar-footer"><span class="status-dot"></span><span>Specification v1.0</span></div>
    </aside>
    <main id="main-content" class="content-column">
      <div class="hero-card">
        <div class="hero-copy">
          <span class="eyebrow accent"><span class="lang-en">STANDARD INTEGRATION</span><span class="lang-zh">标准集成协议</span></span>
          <div class="hero-title"><span class="lang-en">Build with BeeSmart WMS</span><span class="lang-zh">接入 BeeSmart WMS</span></div>
          <p><span class="lang-en">Default API and Webhook protocol for every new customer integration.</span><span class="lang-zh">面向所有新客户的默认 API 与 Webhook 接入协议。</span></p>
          <div class="hero-meta"><span class="version-pill">v1.0</span><span><span class="lang-en">English · 中文</span><span class="lang-zh">中英文版本</span></span><span class="meta-separator">•</span><span><span class="lang-en">Offline-ready</span><span class="lang-zh">支持离线浏览</span></span></div>
        </div>
        <div class="hero-mark" aria-hidden="true"><div class="hero-orbit orbit-one"></div><div class="hero-orbit orbit-two"></div><div class="hero-package"><span></span><span></span><span></span></div></div>
      </div>
      <div class="search-status" aria-live="polite" data-search-status hidden></div>
      <article class="spec-content">{body}</article>
      <footer class="page-footer"><img src="assets/beesmart-logo.png" alt="" width="112" height="34"><span>BeeSmart WMS Standard API & Webhook Integration Specification v1.0</span><a href="#spec-title"><span class="lang-en">Back to top ↑</span><span class="lang-zh">返回顶部 ↑</span></a></footer>
    </main>
    <aside class="right-sidebar" aria-label="On this page">
      <div class="right-sticky"><span class="eyebrow"><span class="lang-en">ON THIS PAGE</span><span class="lang-zh">本章导航</span></span><nav class="right-nav">{right_nav}</nav></div>
    </aside>
  </div>
  <div class="toast" role="status" aria-live="polite" data-toast></div>
</body>
</html>'''
    (OUTPUT / "index.html").write_text(html_document, encoding="utf-8")
    print(f"Generated {OUTPUT / 'index.html'} from {SOURCE.name}")


if __name__ == "__main__":
    build()
