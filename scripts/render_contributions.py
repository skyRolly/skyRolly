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
    "dark": dict(bg="#21102f", text="#fff1f5", title="#ff78cb", line="#ff78cb", border="#754084", muted="#cbb2d0", border_opacity=".65", violet="#b478f1", coral="#ffab78"),
    "light": dict(bg="#fcf6fa", text="#462039", title="#b01479", line="#d0208c", border="#e6bed7", muted="#85536f", border_opacity=".8", violet="#a52a96", coral="#e86a70"),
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
    left, right, top, bottom = 51, 470, 52, 167
    target = max(1, max(counts) * 1.08 / 4)
    power = 10 ** math.floor(math.log10(target))
    step = next(math.ceil(n * power) for n in (1, 2, 2.5, 3, 4, 5, 6, 7.5, 10) if n * power >= target)
    ceiling = step * 4
    coords = [(left + (right-left)*i/(DAYS-1), bottom - (bottom-top)*n/ceiling)
              for i, n in enumerate(counts)]
    line = "M" + " L".join(f"{x:.2f} {y:.2f}" for x, y in coords)
    area = line + f" L{right} {bottom} L{left} {bottom} Z"
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="495" height="207" viewBox="0 -1 495 207" preserveAspectRatio="none" role="img" aria-labelledby="title desc">',
        '<title id="title">Last 90 Days</title>',
        f'<desc id="desc">{sum(counts)} contributions from {dates[0]} to {dates[-1]}.</desc>',
        f'<rect x="0.5" y="0.5" width="494" height="204" rx="9" fill="{c["bg"]}" stroke="{c["border"]}" stroke-opacity="{c["border_opacity"]}"/>',
        '<g font-family="Segoe UI, Arial, Liberation Sans, sans-serif">',
        f'<text x="20" y="34" font-size="18" font-weight="600" fill="{c["title"]}">Last 90 Days</text>',
        f'<text x="475" y="33" text-anchor="end" font-size="14" font-weight="600" fill="{c["text"]}">{sum(counts):,} contributions</text>',
    ]
    grid_opacity = ".32" if c["bg"] == THEMES["dark"]["bg"] else ".55"
    for i in range(5):
        y = bottom - (bottom-top)*i/4
        parts.extend([
            f'<line x1="{left}" x2="{right}" y1="{y}" y2="{y}" stroke="{c["border"]}" stroke-opacity="{grid_opacity}" stroke-dasharray="3 4"/>',
            f'<text x="{left-8}" y="{y+3}" text-anchor="end" font-size="10" fill="{c["muted"]}">{i*step}</text>',
        ])
    # The gradient and real data points are identical in both variants.
    area_top, area_bottom = (.58, .14) if c["bg"] == THEMES["dark"]["bg"] else (.54, .16)
    parts.append(f'<defs><linearGradient id="line-gradient" gradientUnits="userSpaceOnUse" x1="{left}" y1="0" x2="{right}" y2="0"><stop stop-color="{c["violet"]}"/><stop offset=".55" stop-color="{c["line"]}"/><stop offset="1" stop-color="{c["coral"]}"/></linearGradient><linearGradient id="area-fade" gradientUnits="userSpaceOnUse" x1="0" y1="{top}" x2="0" y2="{bottom}"><stop stop-color="#ffffff" stop-opacity="{area_top}"/><stop offset="1" stop-color="#ffffff" stop-opacity="{area_bottom}"/></linearGradient><mask id="area-mask" maskUnits="userSpaceOnUse" maskContentUnits="userSpaceOnUse" x="{left}" y="{top}" width="{right-left}" height="{bottom-top}"><rect x="{left}" y="{top}" width="{right-left}" height="{bottom-top}" fill="url(#area-fade)"/></mask></defs>')
    if motion:
        rounded = [(round(x, 2), round(y, 2)) for x, y in coords]
        length = sum(math.hypot(b[0] - a[0], b[1] - a[1])
                     for a, b in zip(rounded, rounded[1:]))
        parts.extend([
            f'<path d="{area}" fill="url(#line-gradient)" mask="url(#area-mask)"><animate attributeName="opacity" values="0;0;1" keyTimes="0;.67;1" calcMode="spline" keySplines="0 0 1 1;.42 0 .58 1" dur="2.7s" fill="freeze"/></path>',
            f'<path d="{line}" fill="none" stroke="url(#line-gradient)" stroke-width="2.1" stroke-linejoin="round" stroke-linecap="round" stroke-dasharray="{length:.3f} {length:.3f}" stroke-dashoffset="0"><animate attributeName="stroke-dashoffset" from="{length:.3f}" to="0" dur="2.2s" calcMode="spline" keyTimes="0;1" keySplines=".42 0 .58 1" fill="freeze"/></path>',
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
            f'<path d="{area}" fill="url(#line-gradient)" mask="url(#area-mask)"/>',
            f'<path d="{line}" fill="none" stroke="url(#line-gradient)" stroke-width="2.1" stroke-linejoin="round" stroke-linecap="round"/>',
        ])
    for i, anchor in ((0, "start"), (45, "middle"), (89, "end")):
        x = coords[i][0]
        label = dates[i].strftime("%b %d")
        parts.append(f'<text x="{x:.2f}" y="188" font-size="11" text-anchor="{anchor}" fill="{c["muted"]}">{label}</text>')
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
        f'<svg xmlns="http://www.w3.org/2000/svg" width="495" height="{height+2}" viewBox="0 -1 495 {height+2}" preserveAspectRatio="none" role="img" aria-labelledby="title desc">',
        f'<title id="title">{escape(title)}</title><desc id="desc">{escape(desc)}</desc>',
        f'<rect x=".5" y=".5" width="494" height="{height-1}" rx="9" fill="{c["bg"]}" stroke="{c["border"]}" stroke-opacity="{c["border_opacity"]}"/>',
        '<g font-family="Segoe UI, Arial, Liberation Sans, sans-serif">',
        f'<text x="20" y="32" font-size="18" font-weight="600" fill="{c["title"]}">{escape(title)}</text>',
    ]


def finish(parts):
    svg = "\n".join(parts + ['</g>', '</svg>']) + "\n"
    ET.fromstring(svg)
    return svg


def count_roll_values(value):
    """Sample a monotone count-up, preserving decimal carry boundaries."""
    if value < 0:
        raise ValueError("Negative statistic")
    if value <= 24:
        return list(range(value + 1))
    # Integer smoothstep samples keep large counters compact and ease in/out.
    n = 24
    values = {0, 1, value}
    for i in range(1, n):
        values.add((value * i*i*(3*n-2*i) + n**3//2) // n**3)
    boundary = 10
    while boundary <= value:
        values.update((boundary - 1, boundary))
        boundary *= 10
    return sorted(values)


def count_roll_timeline(steps, duration):
    """One continuous smoothstep across the whole roll, without per-digit stops."""
    def progress(t):
        return t*t*(3-2*t)

    # Invert the shared progress curve at each complete roll. Round only
    # the time boundaries (milliseconds), so adjacent SMIL segments meet.
    times = [0]
    for i in range(1, steps):
        lo, hi = 0.0, 1.0
        for _ in range(32):
            mid = (lo + hi) / 2
            if progress(mid) < i / steps:
                lo = mid
            else:
                hi = mid
        times.append(round(duration * (lo + hi) / 2))
    times.append(duration)

    # A cubic Hermite segment with time-linear Bezier x coordinates.
    # Use the harmonic mean of adjacent velocities at each boundary, so
    # the outgoing and incoming glyphs share the same instantaneous speed.
    rates = [1 / (b-a) for a, b in zip(times, times[1:])]
    velocity = [0.0] + [2*a*b/(a+b) for a, b in zip(rates, rates[1:])] + [0.0]
    for i, (a, b) in enumerate(zip(times, times[1:])):
        travel = b-a
        y1 = velocity[i] * travel / 3
        y2 = 1 - velocity[i+1] * travel / 3
        yield a, b, f".333333 {y1:.8f} .666667 {y2:.8f}"


def count_roll(value, index, x, y, size, available, advance, comma_advance, attrs):
    """Roll actual unpadded decimal values in image-safe SMIL."""
    values = count_roll_values(value)
    if len(values) == 1:
        return 0, []
    initial = 120
    steps = len(values) - 1
    # Keep the main contribution count as the last metric to settle.
    end = (2160, 1950, 1650, 850, 950, 1250)[index]
    duration = end - initial
    pitch = 1.24 * size
    clip = f"count-roll-{index}"

    def positions(text):
        result = []
        pos = x
        for char in text:
            result.append(pos)
            pos += comma_advance if char == "," else advance
        return result

    def glyphs(text, xs, baseline):
        if not text:
            return ""
        x_list = " ".join(f"{p:.3f}" for p in xs)
        return f'<text x="{x_list}" y="{baseline:.3f}">{text}</text>'

    def visible(start, finish):
        return f'<set attributeName="visibility" to="visible" begin="{start}ms" dur="{finish-start}ms"/>'

    parts = [
        f'<defs><clipPath id="{clip}"><rect x="{x-size*.04:.3f}" y="{y-size:.3f}" width="{available+size*.15:.3f}" height="{pitch:.3f}"/></clipPath></defs>',
        f'<g clip-path="url(#{clip})" {attrs} aria-hidden="true">',
        '<g visibility="hidden">' + visible(0, initial) + glyphs("0", [x], y) + '</g>',
    ]
    for (before, after), (a, b, spline) in zip(zip(values, values[1:]), count_roll_timeline(steps, duration)):
        start, finish = initial + a, initial + b
        travel = finish - start
        previous, following = f"{before:,}", f"{after:,}"
        old_x, new_x = positions(previous), positions(following)
        parts.append('<g visibility="hidden">' + visible(start, finish))
        if len(previous) != len(following):
            # Soft Handoff: keep both numbers left-aligned, shorten the
            # vertical travel, and gently hand off opacity at the carry.
            # The primary metric travels 15 px; secondary metrics scale
            # proportionally. Reuse the shared roll timing and easing.
            distance = size * (15 / 39)
            fade = ".333333 0 .666667 1"
            parts.extend([
                '<g>',
                f'<animateTransform attributeName="transform" type="translate" from="0 0" to="0 {-distance:.3f}" begin="{start}ms" dur="{travel}ms" calcMode="spline" keyTimes="0;1" keySplines="{spline}" fill="freeze"/>',
                '<g opacity="1">',
                f'<animate attributeName="opacity" values="1;0;0" keyTimes="0;.58;1" calcMode="spline" keySplines="{fade};0 0 1 1" begin="{start}ms" dur="{travel}ms" fill="freeze"/>',
                glyphs(previous, old_x, y),
                '</g><g opacity="0">',
                f'<animate attributeName="opacity" values="0;0;1" keyTimes="0;.42;1" calcMode="spline" keySplines="0 0 1 1;{fade}" begin="{start}ms" dur="{travel}ms" fill="freeze"/>',
                glyphs(following, new_x, y+distance),
                '</g></g></g>',
            ])
            continue
        # Keep unchanged characters stationary; only changed digits roll.
        same = [j for j, (a, b) in enumerate(zip(previous, following)) if a == b]
        changed = [j for j, (a, b) in enumerate(zip(previous, following)) if a != b]
        parts.append(glyphs("".join(previous[j] for j in same), [old_x[j] for j in same], y))
        old_text, old_positions = "".join(previous[j] for j in changed), [old_x[j] for j in changed]
        new_text, new_positions = "".join(following[j] for j in changed), [new_x[j] for j in changed]
        parts.extend([
            '<g>',
            f'<animateTransform attributeName="transform" type="translate" from="0 0" to="0 {-pitch:.3f}" begin="{start}ms" dur="{travel}ms" calcMode="spline" keyTimes="0;1" keySplines="{spline}" fill="freeze"/>',
            glyphs(old_text, old_positions, y),
            glyphs(new_text, new_positions, y+pitch),
            '</g></g>',
        ])
    parts.append('</g>')
    return end, parts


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
    parts.append(f'<defs><linearGradient id="stats-divider" gradientUnits="userSpaceOnUse" x1="200" y1="46" x2="200" y2="150"><stop stop-color="{c["border"]}" stop-opacity="0"/><stop offset=".25" stop-color="{c["border"]}" stop-opacity=".65"/><stop offset=".75" stop-color="{c["border"]}" stop-opacity=".65"/><stop offset="1" stop-color="{c["border"]}" stop-opacity="0"/></linearGradient></defs>')
    parts.append('<line x1="200" x2="200" y1="46" y2="150" stroke="url(#stats-divider)"/>')
    # Contributions is the lead metric; the remaining five share secondary
    # typography, with all three lower metrics on the same baseline.
    positions = [(20, 85, 39, 170), (221, 85, 23, 125), (353, 85, 23, 122),
                 (221, 137, 23, 125), (353, 137, 23, 122), (20, 137, 23, 170)]
    for i, (label, value) in enumerate(metrics):
        x, y, nominal, available = positions[i]
        ink = c["title"] if i == 0 else c["text"]
        text = f"{value:,}"
        digit_units = .57 if i == 0 else .60
        comma_units = .26 if i == 0 else .30
        units = sum(comma_units if char == "," else digit_units for char in text)
        size = min(nominal, available / max(units, digit_units))
        weight = 600
        advance = digit_units * size
        comma_advance = comma_units * size
        pitch = 1.24 * size
        positions_x = []
        offset = 0.0
        for char in text:
            positions_x.append(x + offset)
            offset += comma_advance if char == "," else advance
        attrs = f'font-size="{size:.3f}" font-weight="{weight}" style="font-variant-numeric:tabular-nums" fill="{ink}"'
        roll_end, rolling = count_roll(value, i, x, y, size, available, advance, comma_advance, attrs) if motion else (0, [])
        hide = f'<set attributeName="opacity" to="0" begin="0s" dur="{roll_end}ms"/>' if roll_end else ""
        # Explicit per-character x positions keep the animated and final
        # typography aligned even when different system fonts are substituted.
        x_list = " ".join(f"{p:.3f}" for p in positions_x)
        parts.append(f'<text x="{x_list}" y="{y}" {attrs}>{text}{hide}</text>')
        label_y = y + (20 if i < 3 else 16)
        label_size = 11 if i == 0 else 10
        parts.append(f'<text x="{x}" y="{label_y}" font-size="{label_size}" fill="{c["muted"]}">{escape(label)}</text>')
        parts.extend(rolling)
    return finish(parts)


def render_languages(languages, colors, theme, motion=False):
    c = theme
    total = sum(languages.values())
    parts = frame("Top Languages", 135, c, "Language byte shares in owned public non-fork repositories, excluding the profile repository.")
    parts.append(f'<text x="475" y="31" text-anchor="end" font-size="10" fill="{c["muted"]}">By code volume</text>')
    if not total:
        parts.append(f'<text x="20" y="78" font-size="12" fill="{c["text"]}">No language data available</text>')
        return finish(parts)
    ordered = sorted(languages.items(), key=lambda pair: (-pair[1], pair[0]))
    # Show up to four individually, group the remainder rather than renormalizing.
    shown = [(name, size, colors.get(name, "#8b8294")) for name, size in ordered[:4] if size / total >= .01]
    remainder = total - sum(size for _, size, _ in shown)
    if remainder:
        shown.append(("Others", remainder, "#8b8294"))
    reveal = ('<clipPath id="bar-reveal"><rect x="20" y="49" width="455" height="13">'
              '<animate attributeName="width" from="0" to="455" dur="1.8s" calcMode="spline" keyTimes="0;1" keySplines=".25 .1 .25 1" fill="freeze"/>'
              '</rect></clipPath>') if motion else ""
    parts.append(f'<defs><clipPath id="bar"><rect x="20" y="49" width="455" height="13" rx="6.5"/></clipPath>{reveal}</defs>')
    parts.append('<g clip-path="url(#bar)">')
    if motion:
        parts.append('<g clip-path="url(#bar-reveal)">')
    x = 20
    def tint(color, target, amount):
        rgb = [int(color[i:i+2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(v+(target-v)*amount):02x}" for v in rgb)

    for i, (name, size, color) in enumerate(shown):
        width = 455 * size / total
        # Keep GitHub's language hue and legend swatch, with a subtle
        # darker-to-lighter gradient inside each exact-width segment.
        start = tint(color, 0, .12)
        end = tint(color, 255, .24 if c["bg"] == THEMES["dark"]["bg"] else .16)
        parts.append(f'<defs><linearGradient id="language-{i}"><stop stop-color="{start}"/><stop offset="1" stop-color="{end}"/></linearGradient></defs>')
        parts.append(f'<rect x="{x:.5f}" y="49" width="{width:.5f}" height="13" fill="url(#language-{i})"/>')
        x += width
    if motion:
        parts.append('</g>')
        # The reveal and its leading highlight share exactly the same timing.
        parts.extend([
            '<defs><linearGradient id="bar-glint"><stop stop-color="#ffffff" stop-opacity="0"/><stop offset="1" stop-color="#ffffff" stop-opacity=".65"/></linearGradient></defs>',
            '<rect x="6" y="49" width="14" height="13" fill="url(#bar-glint)" opacity="0" aria-hidden="true">',
            '<animate attributeName="x" from="6" to="461" dur="1.8s" calcMode="spline" keyTimes="0;1" keySplines=".25 .1 .25 1" fill="freeze"/>',
            '<animate attributeName="opacity" values="0;1;1;0" keyTimes="0;.12;.78;1" dur="1.8s" fill="freeze"/>',
            '</rect>',
        ])
    parts.append('</g>')
    for i, (name, size, color) in enumerate(shown):
        x = 20 + (i % 3) * 155
        y = 80 + (i // 3) * 26
        parts.append(f'<circle cx="{x+4}" cy="{y}" r="4" fill="{color}"/>')
        # Reserve a dedicated, right-aligned percentage column. Long names
        # retain their full text while fitting within the legend cell.
        name_fit = ' textLength="73" lengthAdjust="spacingAndGlyphs"' if len(name) * 6.1 > 73 else ""
        parts.append(f'<text x="{x+15}" y="{y+4}" font-size="11" fill="{c["text"]}"{name_fit}>{escape(name)}</text>')
        parts.append(f'<text x="{x+130}" y="{y+4}" text-anchor="end" font-size="11" style="font-variant-numeric:tabular-nums" fill="{c["muted"]}">{size/total:.1%}</text>')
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
