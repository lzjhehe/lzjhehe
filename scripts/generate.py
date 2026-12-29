#!/usr/bin/env python3
"""Generate dual-theme animated Neofetch terminal SVGs for a GitHub profile.

Uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import html
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config.json"
ASSETS_DIR = ROOT / "assets"

UTC_PLUS_8 = dt.timezone(dt.timedelta(hours=8))

THEMES = {
    "dark": {
        "bg": "#161b22",
        "titlebar": "#1c2128",
        "border": "#30363d",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "accent": "#58a6ff",
        "key": "#79c0ff",
        "green": "#7ee787",
        "art": "#c9d1d9",
        "fortune": "#d2a8ff",
        "dots": ("#ff5f56", "#ffbd2e", "#27c93f"),
        "swatches": (
            "#484f58",
            "#ff7b72",
            "#7ee787",
            "#d29922",
            "#58a6ff",
            "#d2a8ff",
            "#39c5cf",
            "#b1bac4",
        ),
    },
    "light": {
        "bg": "#ffffff",
        "titlebar": "#f6f8fa",
        "border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#656d76",
        "accent": "#0969da",
        "key": "#0550ae",
        "green": "#1a7f37",
        "art": "#24292f",
        "fortune": "#8250df",
        "dots": ("#ff5f56", "#ffbd2e", "#27c93f"),
        "swatches": (
            "#24292f",
            "#cf222e",
            "#1a7f37",
            "#9a6700",
            "#0969da",
            "#8250df",
            "#1b7c83",
            "#8c959f",
        ),
    },
}

MAX_VALUE_LEN = 44


def api_headers(token: str | None) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "lzjhehe-profile-generator/1.0",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_json(url: str, token: str | None, payload: dict | None = None) -> dict | list:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=api_headers(token))
    if payload is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_github_stats(username: str, token: str | None) -> dict[str, object]:
    user = fetch_json(f"https://api.github.com/users/{username}", token)
    if not isinstance(user, dict):
        raise ValueError("Unexpected /users response format")

    repos = fetch_json(
        f"https://api.github.com/users/{username}/repos?per_page=100&type=owner",
        token,
    )
    if not isinstance(repos, list):
        raise ValueError("Unexpected /repos response format")

    stars = sum(int(repo.get("stargazers_count", 0)) for repo in repos)
    contributions = 0

    if token:
        query = (
            "query($login: String!) {"
            "  user(login: $login) {"
            "    contributionsCollection {"
            "      contributionCalendar { totalContributions }"
            "    }"
            "  }"
            "}"
        )
        try:
            gql = fetch_json(
                "https://api.github.com/graphql",
                token,
                payload={"query": query, "variables": {"login": username}},
            )
            if isinstance(gql, dict):
                contributions = int(
                    gql.get("data", {})
                    .get("user", {})
                    .get("contributionsCollection", {})
                    .get("contributionCalendar", {})
                    .get("totalContributions", 0)
                )
        except (urllib.error.URLError, ValueError, KeyError, TypeError) as exc:
            print(f"[warn] GraphQL contributions fetch skipped: {exc}", file=sys.stderr)

    return {
        "created_at": str(user["created_at"]),
        "public_repos": int(user["public_repos"]),
        "followers": int(user["followers"]),
        "stars": stars,
        "contributions": contributions,
    }


def compute_uptime(created_at_iso: str, today: dt.date) -> str:
    created_date = dt.datetime.fromisoformat(created_at_iso.replace("Z", "+00:00")).astimezone(UTC_PLUS_8).date()
    years = today.year - created_date.year
    months = today.month - created_date.month
    days = today.day - created_date.day

    if days < 0:
        months -= 1
        prev_month = today.month - 1 if today.month > 1 else 12
        prev_year = today.year if today.month > 1 else today.year - 1
        days += calendar.monthrange(prev_year, prev_month)[1]

    if months < 0:
        years -= 1
        months += 12

    return f"{years}y {months}m {days}d (since {created_date.year})"


def render_svg(
    theme: dict[str, object],
    config: dict[str, object],
    rows: list[tuple[str, str, str]],
    synced_date: str,
) -> str:
    username = html.escape(str(config["username"]))
    tagline = html.escape(str(config["tagline"]))

    bg = theme["bg"]
    titlebar = theme["titlebar"]
    border = theme["border"]
    text = theme["text"]
    muted = theme["muted"]
    accent = theme["accent"]
    key_color = theme["key"]
    green = theme["green"]
    art = theme["art"]
    dots = theme["dots"]
    swatches = theme["swatches"]

    # Build aligned right-column info rows
    row_lines = []
    for i, (label, value, color) in enumerate(rows):
        y = 112 + i * 22
        escaped_label = html.escape(label)
        escaped_value = html.escape(value)
        row_lines.append(
            f'  <text x="304" y="{y}" class="mono key">{escaped_label}</text>'
        )
        row_lines.append(
            f'  <text x="412" y="{y}" class="mono val" fill="{color}">{escaped_value}</text>'
        )

    swatch_rects = []
    for i, swatch in enumerate(swatches):
        x = 304 + i * 28
        swatch_rects.append(
            f'  <rect x="{x}" y="268" width="22" height="12" rx="3" fill="{swatch}"/>'
        )

    dot_red, dot_yellow, dot_green = dots
    art_x = 46

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 820 330" width="820" height="330" role="img" aria-label="{username} terminal profile">
  <style>
    .mono {{
      font-family: ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace;
      font-size: 13px;
    }}
    .title {{
      font-size: 12px;
      fill: {muted};
    }}
    .header {{
      font-size: 14px;
      font-weight: 600;
    }}
    .key {{
      font-weight: 600;
      fill: {key_color};
    }}
    .val {{
      font-weight: 400;
    }}
    .art {{
      font-size: 13.5px;
      fill: {art};
    }}
    .tagline {{
      font-size: 12px;
      fill: {muted};
      letter-spacing: 0.4px;
    }}
    .sync {{
      font-size: 11px;
      fill: {muted};
    }}
    .prompt {{
      font-size: 12.5px;
    }}
    .cursor {{
      animation: blink 1.1s step-end infinite;
    }}
    .eyes-open {{
      animation: eyesOpen 6s infinite;
    }}
    .eyes-closed {{
      opacity: 0;
      animation: eyesClosed 6s infinite;
    }}
    @keyframes blink {{
      0%, 50% {{ opacity: 1; }}
      50.01%, 100% {{ opacity: 0; }}
    }}
    @keyframes eyesOpen {{
      0%, 93%, 97%, 100% {{ opacity: 1; }}
      93.5%, 96.5% {{ opacity: 0; }}
    }}
    @keyframes eyesClosed {{
      0%, 93%, 97%, 100% {{ opacity: 0; }}
      93.5%, 96.5% {{ opacity: 1; }}
    }}
  </style>

  <defs>
    <clipPath id="frame-clip">
      <rect x="0.5" y="0.5" width="819" height="329" rx="12"/>
    </clipPath>
  </defs>

  <!-- Outer window -->
  <g clip-path="url(#frame-clip)">
    <rect x="0.5" y="0.5" width="819" height="329" rx="12" fill="{bg}"/>
    <rect x="0" y="0" width="820" height="38" fill="{titlebar}"/>
    <line x1="0" y1="38" x2="820" y2="38" stroke="{border}" stroke-width="1"/>
  </g>
  <rect x="0.5" y="0.5" width="819" height="329" rx="12" fill="none" stroke="{border}" stroke-width="1"/>

  <!-- Title bar -->
  <circle cx="22" cy="19.5" r="5.5" fill="{dot_red}"/>
  <circle cx="40" cy="19.5" r="5.5" fill="{dot_yellow}"/>
  <circle cx="58" cy="19.5" r="5.5" fill="{dot_green}"/>
  <text x="410" y="23.5" text-anchor="middle" class="mono title">{username}@github — zsh — 80×24</text>

  <!-- Left column: ASCII cat + mini terminal -->
  <text x="{art_x}" y="82" class="mono art" xml:space="preserve">      /\\_____/\\</text>
  <text x="{art_x}" y="102" class="mono art" xml:space="preserve">     /         \\</text>
  <text x="{art_x}" y="102" class="mono art eyes-open" xml:space="preserve">        o   o</text>
  <text x="{art_x}" y="102" class="mono art eyes-closed" xml:space="preserve">        -   -</text>
  <text x="{art_x}" y="122" class="mono art" xml:space="preserve">    ( ==  ^  == )</text>
  <text x="{art_x}" y="142" class="mono art" xml:space="preserve">     )         (</text>
  <text x="{art_x}" y="162" class="mono art" xml:space="preserve"> +---------------+</text>
  <text x="{art_x}" y="182" class="mono art" xml:space="preserve"> | <tspan fill="{green}">$</tspan> whoami      |</text>
  <text x="{art_x}" y="202" class="mono art" xml:space="preserve"> | <tspan fill="{muted}">&gt;</tspan> <tspan fill="{accent}">{username}</tspan>     |</text>
  <text x="{art_x}" y="222" class="mono art" xml:space="preserve"> | <tspan fill="{green}">$</tspan> <tspan class="cursor">_</tspan>           |</text>
  <text x="{art_x}" y="242" class="mono art" xml:space="preserve"> +---------------+</text>
  <text x="140" y="268" text-anchor="middle" class="mono tagline">{tagline}</text>

  <!-- Divider -->
  <line x1="278" y1="60" x2="278" y2="296" stroke="{border}" stroke-width="1" stroke-dasharray="4 4"/>

  <!-- Right column: Neofetch info -->
  <text x="304" y="74" class="mono header"><tspan fill="{accent}">{username}</tspan><tspan fill="{muted}">@</tspan><tspan fill="{accent}">github</tspan></text>
  <line x1="304" y1="86" x2="788" y2="86" stroke="{border}" stroke-width="1"/>

{chr(10).join(row_lines)}

  <!-- Neofetch color swatches -->
{chr(10).join(swatch_rects)}
  <text x="788" y="278" text-anchor="end" class="mono sync">synced {html.escape(synced_date)}</text>

  <!-- Bottom prompt -->
  <text x="304" y="306" class="mono prompt" xml:space="preserve"><tspan fill="{green}">$</tspan> <tspan fill="{text}">neofetch --stealth --daily</tspan> <tspan fill="{accent}" class="cursor">▌</tspan></text>
</svg>
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate dual-theme GitHub profile SVGs.")
    parser.add_argument("--offline", action="store_true", help="Use fallback stats without API calls.")
    args = parser.parse_args()

    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    username = str(config["username"])
    fortunes = [str(item) for item in config["fortunes"]]
    if not fortunes:
        raise ValueError("config.json must define at least one fortune.")

    for f in fortunes:
        if len(f) > 40:
            raise ValueError(f"Fortune exceeds 40 chars ({len(f)}): {f!r}")

    today = dt.datetime.now(UTC_PLUS_8).date()
    synced_date = today.isoformat()
    fortune = fortunes[today.toordinal() % len(fortunes)]

    if args.offline:
        stats = {
            "created_at": "2019-09-17T05:56:47Z",
            "public_repos": 3,
            "followers": 8,
            "stars": 4,
            "contributions": 0,
        }
        print("[info] Running in --offline mode with fallback stats.")
    else:
        token = os.environ.get("GITHUB_TOKEN") or None
        stats = fetch_github_stats(username, token)

    uptime = compute_uptime(str(stats["created_at"]), today)
    public_repos = int(stats["public_repos"])
    stars = int(stats["stars"])
    followers = int(stats["followers"])
    contributions = int(stats["contributions"])

    github_summary = f"{public_repos} public repos · {stars} stars · {followers} followers"
    if contributions > 0:
        status_text = str(config["status_active_template"]).format(contributions=contributions)
    else:
        status_text = str(config["status_quiet"])

    fortune_display = f'"{fortune}"'

    base_rows = [
        ("Host", str(config["host"]), "text"),
        ("Uptime", uptime, "text"),
        ("Kernel", str(config["kernel"]), "text"),
        ("Stack", str(config["stack"]), "text"),
        ("GitHub", github_summary, "text"),
        ("Status", status_text, "text"),
        ("Fortune", fortune_display, "fortune"),
    ]

    for label, value, _ in base_rows:
        if len(value) > MAX_VALUE_LEN:
            raise ValueError(f"Row {label!r} value exceeds {MAX_VALUE_LEN} chars ({len(value)}): {value!r}")

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    outputs = [
        ("dark", ASSETS_DIR / "dark_mode.svg"),
        ("light", ASSETS_DIR / "light_mode.svg"),
    ]

    for theme_name, out_path in outputs:
        theme = THEMES[theme_name]
        themed_rows = [
            (label, value, str(theme[color_key]))
            for label, value, color_key in base_rows
        ]
        svg_content = render_svg(theme, config, themed_rows, synced_date)
        out_path.write_text(svg_content, encoding="utf-8", newline="\n")
        # Validate well-formed XML
        ET.parse(out_path)
        print(f"[ok] Wrote & validated {out_path.relative_to(ROOT)} ({len(svg_content)} bytes)")

    print(f"[info] synced={synced_date} | uptime={uptime} | {github_summary} | fortune={fortune_display}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
