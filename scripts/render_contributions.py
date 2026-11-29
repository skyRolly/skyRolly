#!/usr/bin/env python3
"""Render a rolling 90-day GitHub contribution chart in both profile themes."""
import datetime as dt
import json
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
    "dark": dict(bg="#21102f", text="#fff1f5", title="#ff78cb", line="#ff78cb", border="#673176"),
    "light": dict(bg="#fff5f9", text="#441750", title="#97117e", line="#b51a91", border="#e5b4d8"),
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


def render(dates, counts, theme):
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
        '<g font-family="Segoe UI, Ubuntu, sans-serif">',
        f'<text x="25" y="34" font-size="18" font-weight="600" fill="{c["title"]}">Last 90 Days</text>',
        f'<text x="470" y="33" text-anchor="end" font-size="11" fill="{c["text"]}">{sum(counts):,} contributions</text>',
    ]
    for i in range(5):
        y = bottom - (bottom-top)*i/4
        parts.extend([
            f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="{c["border"]}" stroke-opacity=".45" stroke-dasharray="3 4"/>',
            f'<text x="{left-8}" y="{y+3}" text-anchor="end" font-size="10" fill="{c["text"]}">{i*step}</text>',
        ])
    parts.extend([
        f'<path d="{area}" fill="{c["line"]}" fill-opacity=".21"/>',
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
    return stars, languages, colors


def frame(title, height, theme, desc):
    c = theme
    return [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="495" height="{height}" viewBox="0 0 495 {height}" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>',
        f'<rect x=".5" y=".5" width="494" height="{height-1}" rx="9" fill="{c["bg"]}" stroke="{c["border"]}"/>',
        '<g font-family="Segoe UI, Ubuntu, sans-serif">',
        f'<text x="25" y="34" font-size="18" font-weight="600" fill="{c["title"]}">{escape(title)}</text>',
    ]


def finish(parts):
    svg = "\n".join(parts + ['</g>', '</svg>']) + "\n"
    ET.fromstring(svg)
    return svg


def render_stats(stats, stars, counts, theme):
    metrics = [
        ("Contributions · 1y", stats["contributionCalendar"]["totalContributions"]),
        ("Commits · 1y", stats["totalCommitContributions"]),
        ("Pull requests · 1y", stats["totalPullRequestContributions"]),
        ("Stars earned", stars),
        ("Commit repos · 1y", stats["totalRepositoriesWithContributedCommits"]),
        ("Contributions · 90d", sum(counts)),
    ]
    c = theme
    parts = frame("GitHub Stats", 183, c, "; ".join(f"{k}: {v:,}" for k, v in metrics))
    parts.append(f'<line x1="25" x2="470" y1="108" y2="108" stroke="{c["border"]}" stroke-opacity=".5"/>')
    for i, (label, value) in enumerate(metrics):
        x = 25 + (i % 3) * 153
        y = 75 + (i // 3) * 63
        parts.append(f'<text x="{x}" y="{y}" font-size="24" font-weight="600" fill="{c["text"]}">{value:,}</text>')
        parts.append(f'<text x="{x}" y="{y+17}" font-size="11" fill="{c["text"]}" opacity=".8">{escape(label)}</text>')
    return finish(parts)


def render_languages(languages, colors, theme):
    c = theme
    total = sum(languages.values())
    parts = frame("Top Languages", 148, c, "Language byte shares in owned public non-fork repositories, excluding the profile repository.")
    if not total:
        parts.append(f'<text x="25" y="78" font-size="12" fill="{c["text"]}">No language data available</text>')
        return finish(parts)
    ordered = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))
    # Show up to four individually, group the remainder rather than renormalizing.
    shown = [(name, size, colors.get(name, "#8b8294")) for name, size in ordered[:4] if size / total >= .01]
    remainder = total - sum(size for _, size, _ in shown)
    if remainder:
        shown.append(("Others", remainder, "#8b8294"))
    parts.append('<defs><clipPath id="bar"><rect x="25" y="52" width="445" height="8" rx="4"/></clipPath></defs>')
    parts.append('<g clip-path="url(#bar)">')
    x = 25
    for name, size, color in shown:
        width = 445 * size / total
        parts.append(f'<rect x="{x:.5f}" y="52" width="{width:.5f}" height="8" fill="{color}"/>')
        x += width
    parts.append('</g>')
    for i, (name, size, color) in enumerate(shown):
        x = 25 + (i % 3) * 153
        y = 83 + (i // 3) * 28
        parts.append(f'<circle cx="{x+4}" cy="{y}" r="4" fill="{color}"/>')
        parts.append(f'<text x="{x+15}" y="{y+4}" font-size="11" fill="{c["text"]}">{escape(name)} {size/total:.1%}</text>')
    return finish(parts)


def migrate_readme(text):
    # Only replace known card URLs after every SVG has been successfully rendered.
    pattern = r'https://github-stats-extended\.vercel\.app/api(/top-langs)?\?[^"]+'
    def replacement(match):
        card = "languages" if match.group(1) else "stats"
        mode = "light" if "bg_color=fff5f9" in match.group() else "dark"
        return f"assets/{card}-{mode}.svg"
    updated, count = re.subn(pattern, replacement, text)
    if count == 6:
        return updated.replace("GitHub statistics: contributions, commits, pull requests, stars and contributed repositories",
                               "GitHub statistics: annual contributions, commits, pull requests, stars, commit repositories and 90-day contributions")
    if count == 0 and all(text.count(f"assets/{card}-dark.svg") == 2 and text.count(f"assets/{card}-light.svg") == 1 for card in ("stats", "languages")):
        return text
    raise RuntimeError("Unexpected statistics card markup; refusing to rewrite README")


def main():
    dates, counts = fetch_days()
    stats = fetch_stats()
    stars, languages, colors = fetch_repos()
    outputs = {}
    for mode, theme in THEMES.items():
        outputs[f"contributions-{mode}"] = render(dates, counts, theme)
        outputs[f"stats-{mode}"] = render_stats(stats, stars, counts, theme)
        outputs[f"languages-{mode}"] = render_languages(languages, colors, theme)
    readme = ROOT / "README.md"
    original = readme.read_text(encoding="utf-8")
    updated = migrate_readme(original)
    for name, svg in outputs.items():
        (ROOT / "assets" / f"{name}.svg").write_text(svg, encoding="utf-8")
    if updated != original:
        readme.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
