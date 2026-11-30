#!/usr/bin/env python3
"""Render a rolling 90-day GitHub contribution chart in both profile themes."""
import datetime as dt
import json
import hashlib
import shutil
import math
import os
from pathlib import Path
import re
from collections import defaultdict
from xml.sax.saxutils import escape
import urllib.request
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DAYS = 90
THEMES = {
    "dark": dict(bg="#21102f", text="#fff1f5", title="#ff78cb", line="#ff78cb", border="#754084", muted="#cbb2d0"),
    "light": dict(bg="#fcf6fa", text="#462039", title="#b01479", line="#d0208c", border="#e6bed7", muted="#85536f"),
}
QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""

def fetch_days():
    now = dt.datetime.now(dt.timezone.utc)
    start = now.date() - dt.timedelta(days=DAYS - 1)
    payload = {"query": QUERY, "variables": {
        "login": os.environ.get("GITHUB_REPOSITORY_OWNER", "skyRolly"),
        "from": dt.datetime.combine(start, dt.time.min, dt.timezone.utc).isoformat(),
        "to": now.isoformat(),
    }}
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Content-Type": "application/json", "User-Agent": "profile-contribution-card"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get("errors"):
        raise RuntimeError(str(data["errors"]))
    weeks = data["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    by_date = {dt.date.fromisoformat(day["date"]): day["contributionCount"]
               for week in weeks for day in week["contributionDays"]}
    dates = [start + dt.timedelta(days=i) for i in range(DAYS)]
    # Never turn missing API data into invented zeroes.
    if any(day not in by_date for day in dates):
        raise RuntimeError("GitHub returned an incomplete 90-day calendar")
    counts = [by_date[day] for day in dates]
    if any(type(count) is not int or count < 0 for count in counts):
        raise RuntimeError("Invalid contribution count")
    return dates, counts


def render(dates, counts, theme, motion=False):
    if len(dates) != DAYS or len(counts) != DAYS:
        raise ValueError("Expected exactly 90 daily values")
    c = theme
    left, right, top, bottom = 51, 470, 58, 145
    target = max(1, max(counts) * 1.08 / 4)
    power = 10 ** math.floor(math.log10(target))
    step = next(math.ceil(n * power) for n in (1, 2, 2.5, 3, 4, 5, 6, 7.5, 10) if n * power >= target)
    ceiling = step * 4
    coords = [(left + (right-left)*i/(DAYS-1), bottom - (bottom-top)*n/ceiling)
              for i, n in enumerate(counts)]
    line = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in coords)
    area = line + f" L{right} {bottom} L{left} {bottom} Z"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="495" height="190" viewBox="0 0 495 190" role="img" aria-labelledby="title desc">',
        '<title id="title">Last 90 Days</title>',
        f'<desc id="desc">{sum(counts)} contributions from {dates[0]} to {dates[-1]}.</desc>',
        f'<rect x="0.5" y="0.5" width="494" height="189" rx="9" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        '<g font-family="Segoe UI, Arial, Liberation Sans, sans-serif">',
        f'<text x="25" y="34" font-size="18" font-weight="600" fill="{c["title"]}">Last 90 Days</text>',
        f'<text x="470" y="33" text-anchor="end" font-size="11" fill="{c["text"]}">{sum(counts):,} contributions</text>',
    ]
    for i in range(5):
        y = bottom - (bottom-top)*i/4
        parts.extend([
            f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="{c["border"]}" stroke-opacity=".45" stroke-dasharray="3 4"/>',
            f'<text x="{left-8}" y="{y+3}" text-anchor="end" font-size="10" fill="{c["text"]}">{i*step}</text>',
        ])
    # The gradient and real data points are identical in both variants.
    parts.append(f'<defs><linearGradient id="area-gradient" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{c["line"]}" stop-opacity=".28"/><stop offset="1" stop-color="{c["line"]}" stop-opacity=".025"/></linearGradient></defs>')
    if motion:
        rounded = [(round(x, 2), round(y, 2)) for x, y in coords]
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1])
                     for a, b in zip(rounded, rounded[1:]))
        parts.extend([
            f'<path d="{area}" fill="url(#area-gradient)"><animate attributeName="opacity" values="0;0;1" keyTimes="0;.67;1" calcMode="spline" keySplines="0 0 1 1;.42 0 .58 1" dur="2.7s" fill="freeze"/></path>',
            f'<path d="{line}" fill="none" stroke="{c["line"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="{length:.3f} {length:.3f}" stroke-dashoffset="0"><animate attributeName="stroke-dashoffset" from="{length:.3f}" to="0" dur="2.2s" calcMode="spline" keyTimes="0;1" keySplines=".42 0 .58 1" fill="freeze"/></path>',
            f'<defs><radialGradient id="trace-glow"><stop stop-color="{c["line"]}" stop-opacity=".55"/><stop offset="1" stop-color="{c["line"]}" stop-opacity="0"/></radialGradient></defs>',
            '<g opacity="0" aria-hidden="true">',
            '<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.08;.8;1" dur="2.6s" fill="freeze"/>',
            f'<animateMotion path="{line}" dur="2.2s" calcMode="spline" keyPoints="0;1" keyTimes="0;1" keySplines=".42 0 .58 1" fill="freeze"/>',
            '<circle r="7" fill="url(#trace-glow)"/>',
            f'<circle r="2.4" fill="{c["text"]}" stroke="{c["line"]}" stroke-width=".6"/>',
            '</g>',
        ])
    else:
        parts.extend([
            f'<path d="{area}" fill="url(#area-gradient)"/>',
            f'<path d="{line}" fill="none" stroke="{c["line"]}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>',
        ])
    for i, anchor in ((0, "start"), (45, "middle"), (89, "end")):
        x = coords[i][0]
        label = dates[i].strftime("%b %d")
        parts.append(f'<text x="{x:.2f}" y="166" font-size="11" text-anchor="{anchor}" fill="{c["text"]}">{label}</text>')
    parts.extend(['</g>', '</svg>'])
    svg = "\n".join(parts) + "\n"
    ET.fromstring(svg)
    return svg


def graphql(query, variables):
    payload = json.dumps({"query": query, "variables": variables}).encode()
    request = urllib.request.Request(
        "https://api.github.com/graphql", data=payload,
        headers={"Authorization": "Bearer " + os.environ["GH_TOKEN"],
                 "Content-Type": "application/json", "User-Agent": "profile-contribution-card"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get("errors"):
        raise RuntimeError(str(data["errors"]))
    if not data.get("data"):
        raise RuntimeError("Empty GitHub GraphQL response")
    return data["data"]


def fetch_stats():
    login = os.environ.get("GITHUB_REPOSITORY_OWNER", "skyRolly")
    now = dt.datetime.now(dt.timezone.utc)
    start = now.date() - dt.timedelta(days=364)
    data = graphql("""
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          contributionCalendar { totalContributions }
          totalCommitContributions
          totalPullRequestContributions
          totalRepositoriesWithContributedCommits
        }
      }
    }
    """, {"login": login, "from": dt.datetime.combine(start, dt.time.min, dt.timezone.utc).isoformat(),
          "to": now.isoformat()})
    return data["user"]["contributionsCollection"]


def fetch_repos():
    login = os.environ.get("GITHUB_REPOSITORY_OWNER", "skyRolly")
    public_repos = graphql("""
    query($login: String!) {
      user(login: $login) {
        repositories(first: 1, ownerAffiliations: OWNER, privacy: PUBLIC) { totalCount }
      }
    }
    """, {"login": login})["user"]["repositories"]["totalCount"]
    after = None
    languages = defaultdict(int)
    colors = {}
    stars = 0
    while True:
        data = graphql("""
        query($login: String!, $after: String) {
          user(login: $login) {
            repositories(first: 50, after: $after, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
              pageInfo { hasNextPage endCursor }
              nodes {
                name stargazerCount
                languages(first: 100, orderBy: {field: SIZE, direction: DESC}) {
                  pageInfo { hasNextPage }
                  edges { size node { name color } }
                }
              }
            }
          }
        }
        """, {"login": login, "after": after})["user"]["repositories"]
        for repo in data["nodes"]:
            stars += repo["stargazerCount"]
            # Do not let the generated profile assets skew the language mix.
            if repo["name"].casefold() == login.casefold():
                continue
            if repo["languages"]["pageInfo"]["hasNextPage"]:
                raise RuntimeError("Language pagination required for " + repo["name"])
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                languages[name] += edge["size"]
                color = edge["node"]["color"]
                if color and re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                    colors[name] = color
        if not data["pageInfo"]["hasNextPage"]:
            break
        after = data["pageInfo"]["endCursor"]
        if not after:
            raise RuntimeError("Missing repository pagination cursor")
    return stars, languages, colors, public_repos


def frame(title, height, theme, desc):
    c = theme
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="495" height="{height}" viewBox="0 0 495 {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>',
        f'<rect x=".5" y=".5" width="494" height="{height-1}" rx="9" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        '<g font-family="Segoe UI, Arial, Liberation Sans, sans-serif">',
        f'<text x="25" y="32" font-size="18" font-weight="600" fill="{c["title"]}">{escape(title)}</text>',
    ]


def finish(parts):
    svg = "\n".join(parts + ['</g>', '</svg>']) + "\n"
    ET.fromstring(svg)
    return svg


def render_stats(stats, stars, public_repos, theme, motion=False):
    metrics = [
        ("Contributions · 1y", stats["contributionCalendar"]["totalContributions"]),
        ("Commits · 1y", stats["totalCommitContributions"]),
        ("Pull requests · 1y", stats["totalPullRequestContributions"]),
        ("Stars earned", stars),
        ("Commit repos · 1y", stats["totalRepositoriesWithContributedCommits"]),
        ("Public repositories", public_repos),
    ]
    c = theme
    parts = frame("GitHub Stats", 175, c, "; ".join(f"{k}: {v:,}" for k, v in metrics))
    parts.append(f'<line x1="25" x2="470" y1="103" y2="103" stroke="{c["border"]}" stroke-opacity=".5"/>')
    # Roll individual decimal digits in clipped windows. The canonical final
    # text is always present; SMIL temporarily swaps in the decorative wheels.
    for i, (label, value) in enumerate(metrics):
        x = 25 + (i % 3) * 153
        y = 72 + (i // 3) * 61
        ink = c["title"] if i == 0 else c["text"]
        text = f"{value:,}"
        hide = '<set attributeName="opacity" to="0" begin="0s" dur="2.2s"/>' if motion else ""
        parts.append(f'<text x="{x}" y="{y}" font-size="24" font-weight="600" style="font-variant-numeric:tabular-nums" fill="{ink}">{text}{hide}</text>')
        parts.append(f'<text x="{x}" y="{y+17}" font-size="11" fill="{c["muted"]}">{escape(label)}</text>')
        if not motion:
            continue
        # Align each wheel to its final digit position; commas do not roll.
        parts.append('<g opacity="0" aria-hidden="true"><set attributeName="opacity" to="1" begin="0s" dur="2.2s"/>')
        offset = 0.0
        for j, char in enumerate(text):
            pos = x + offset
            if char == ",":
                parts.append(f'<text x="{pos:.2f}" y="{y}" font-size="24" font-weight="600" fill="{ink}">,</text>')
                offset += 6.7
                continue
            digit = int(char)
            clip = f"wheel-{i}-{j}"
            parts.append(f'<defs><clipPath id="{clip}"><rect x="{pos-1:.2f}" y="{y-24}" width="15.4" height="29"/></clipPath></defs>')
            parts.append(f'<g clip-path="url(#{clip})"><g>')
            if digit:
                delay = min(440, i * 45 + j * 65)
                parts.append(f'<animateTransform attributeName="transform" type="translate" from="0 0" to="0 {-digit*29}" begin="{delay}ms" dur="1500ms" calcMode="spline" keyTimes="0;1" keySplines=".18 .75 .25 1" fill="freeze"/>')
            for k in range(digit + 1):
                parts.append(f'<text x="{pos:.2f}" y="{y+k*29}" font-size="24" font-weight="600" style="font-variant-numeric:tabular-nums" fill="{ink}">{k}</text>')
            parts.append('</g></g>')
            offset += 13.4
        parts.append('</g>')
    return finish(parts)


def render_languages(languages, colors, theme, motion=False):
    c = theme
    total = sum(languages.values())
    parts = frame("Top Languages", 135, c, "Language byte shares in owned public non-fork repositories, excluding the profile repository.")
    parts.append(f'<text x="470" y="31" text-anchor="end" font-size="10" fill="{c["muted"]}">By code volume</text>')
    if not total:
        parts.append(f'<text x="25" y="78" font-size="12" fill="{c["text"]}">No language data available</text>')
        return finish(parts)
    ordered = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))
    # Show up to four individually, group the remainder rather than renormalizing.
    shown = [(name, size, colors.get(name, "#8b8294")) for name, size in ordered[:4] if size / total >= .01]
    remainder = total - sum(size for _, size, _ in shown)
    if remainder:
        shown.append(("Others", remainder, "#8b8294"))
    reveal = ('<clipPath id="bar-reveal"><rect x="25" y="49" width="445" height="9">'
              '<animate attributeName="width" from="0" to="445" dur="1.8s" calcMode="spline" keyTimes="0;1" keySplines=".25 .1 .25 1" fill="freeze"/>'
              '</rect></clipPath>') if motion else ""
    parts.append(f'<defs><clipPath id="bar"><rect x="25" y="49" width="445" height="9" rx="4.5"/></clipPath>{reveal}</defs>')
    parts.append('<g clip-path="url(#bar)">')
    if motion:
        parts.append('<g clip-path="url(#bar-reveal)">')
    x = 25
    for name, size, color in shown:
        width = 445 * size / total
        parts.append(f'<rect x="{x:.5f}" y="49" width="{width:.5f}" height="9" fill="{color}"/>')
        x += width
    if motion:
        parts.append('</g>')
        # The reveal and its leading highlight share exactly the same timing.
        parts.extend([
            '<defs><linearGradient id="bar-glint"><stop stop-color="#ffffff" stop-opacity="0"/><stop offset="1" stop-color="#ffffff" stop-opacity=".65"/></linearGradient></defs>',
            '<rect x="11" y="49" width="14" height="9" fill="url(#bar-glint)" opacity="0" aria-hidden="true">',
            '<animate attributeName="x" from="11" to="456" dur="1.8s" calcMode="spline" keyTimes="0;1" keySplines=".25 .1 .25 1" fill="freeze"/>',
            '<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.12;.78;1" dur="1.8s" fill="freeze"/>',
            '</rect>',
        ])
    parts.append('</g>')
    for i, (name, size, color) in enumerate(shown):
        x = 25 + (i % 3) * 153
        y = 80 + (i // 3) * 26
        parts.append(f'<circle cx="{x+4}" cy="{y}" r="4" fill="{color}"/>')
        parts.append(f'<text x="{x+15}" y="{y+4}" font-size="11" fill="{c["text"]}">{escape(name)} {size/total:.1%}</text>')
    return finish(parts)


def versioned_readme(text, outputs):
    # One content digest for all twelve variants, so a README never mixes batches.
    digest = hashlib.sha256()
    for name, svg in sorted(outputs.items()):
        digest.update(name.encode("utf-8") + b"\x00" + svg.encode("utf-8") + b"\x00")
    version = digest.hexdigest()[:16]
    # Add motion sources only when migrating an older README. Static sources
    # follow them, so unknown/reduced-motion settings always get static images.
    def add_motion_sources(match):
        block = match.group(0)
        if "-motion.svg" in block:
            return block
        sources = re.findall(r'<source media="\(prefers-color-scheme: (dark|light)\)" srcset="([^"]+)" />', block)
        if len(sources) != 2:
            raise RuntimeError("Unexpected statistics picture sources")
        extra = "\n".join(
            f'    <source media="(prefers-reduced-motion: no-preference) and (prefers-color-scheme: {mode})" srcset="{path[:-4]}-motion.svg" />'
            for mode, path in sources
        )
        return block.replace("<picture>", "<picture>\n" + extra, 1)
    text = re.sub(r'<picture>(?:(?!</picture>)[\s\S])*?assets/(?:generated/[0-9a-f]{16}/)?(?:stats|languages|contributions)-(?:dark|light)(?:-motion)?\.svg(?:(?!</picture>)[\s\S])*?</picture>', add_motion_sources, text)
    pattern = r'assets/(?:generated/[0-9a-f]{16}/)?((?:stats|languages|contributions)-(?:dark|light)(?:-motion)?)\.svg(?=")'
    updated, count = re.subn(pattern, lambda m: f"assets/generated/{version}/{m.group(1)}.svg", text)
    if count != 15:
        raise RuntimeError("Unexpected statistics card markup; refusing to rewrite README")
    return updated, version


def main():
    dates, counts = fetch_days()
    stats = fetch_stats()
    stars, languages, colors, public_repos = fetch_repos()
    outputs = {}
    for mode, theme in THEMES.items():
        for motion in (False, True):
            suffix = f"{mode}-motion" if motion else mode
            outputs[f"contributions-{suffix}"] = render(dates, counts, theme, motion)
            outputs[f"stats-{suffix}"] = render_stats(stats, stars, public_repos, theme, motion)
            outputs[f"languages-{suffix}"] = render_languages(languages, colors, theme, motion)
    readme = ROOT / "README.md"
    original = readme.read_text(encoding="utf-8")
    updated, version = versioned_readme(original, outputs)
    generated = ROOT / "assets" / "generated"
    destination = generated / version
    destination.mkdir(parents=True, exist_ok=True)
    for name, svg in outputs.items():
        # Preserve stable asset paths for existing direct links.
        if not name.endswith("-motion"):
            (ROOT / "assets" / f"{name}.svg").write_text(svg, encoding="utf-8")
        (destination / f"{name}.svg").write_text(svg, encoding="utf-8")
    if updated != original:
        # Keep the prior batch as well for visitors with a cached README.
        previous = set(re.findall(r"assets/generated/([0-9a-f]{16})/", original))
        readme.write_text(updated, encoding="utf-8")
        for folder in generated.iterdir():
            if (folder.is_dir() and re.fullmatch(r"[0-9a-f]{16}", folder.name)
                    and folder.name not in previous | {version}):
                shutil.rmtree(folder)


if __name__ == "__main__":
    main()
