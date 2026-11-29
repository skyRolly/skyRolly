#!/usr/bin/env python3
"""Render a rolling 90-day GitHub contribution chart in both profile themes."""
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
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
    target = max(1, max(counts) / 4)
    power = 10 ** math.floor(math.log10(target))
    step = next(int(n * power) for n in (1, 2, 5, 10) if n * power >= target)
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
        f'<path d="{area}" fill="{c["line"]}" fill-opacity=".13"/>',
        f'<path d="{line}" fill="none" stroke="{c["line"]}" stroke-width="1.6" stroke-linejoin="round" stroke-linecap="round"/>',
    ])
    for i, anchor in ((0, "start"), (45, "middle"), (89, "end")):
        x = coords[i][0]
        label = dates[i].strftime("%b %d")
        parts.append(f'<text x="{x:.2f}" y="166" font-size="11" text-anchor="{anchor}" fill="{c["text"]}">{label}</text>')
    parts.extend(['</g>', '</svg>'])
    svg = "\n".join(parts) + "\n"
    ET.fromstring(svg)
    return svg


def migrate_readme(text):
    pattern = r'https://github\.pumbas\.net/api/contributions/skyRolly\?[^"]+'
    def replacement(match):
        mode = "light" if "bgColour=fff5f9" in match.group() else "dark"
        return f"assets/contributions-{mode}.svg"
    updated, count = re.subn(pattern, replacement, text)
    if count == 3:
        return updated
    if count == 0 and text.count("assets/contributions-dark.svg") == 2 and text.count("assets/contributions-light.svg") == 1:
        return text
    raise RuntimeError("Unexpected contribution card markup; refusing to rewrite README")


def main():
    dates, counts = fetch_days()
    outputs = {mode: render(dates, counts, theme) for mode, theme in THEMES.items()}
    readme = ROOT / "README.md"
    original = readme.read_text(encoding="utf-8")
    updated = migrate_readme(original)
    for mode, svg in outputs.items():
        (ROOT / "assets" / f"contributions-{mode}.svg").write_text(svg, encoding="utf-8")
    if updated != original:
        readme.write_text(updated, encoding="utf-8")


if __name__ == "__main__":
    main()
