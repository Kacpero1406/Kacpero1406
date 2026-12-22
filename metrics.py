from __future__ import annotations

import json
import math
import os
import sys
import urllib.request
from collections import Counter
from datetime import date, timedelta
from html import escape
from pathlib import Path

ROOT = Path(__file__).parent
OUTPUT = ROOT / "metrics"
BG, PANEL, LINE, TEXT, MUTED, BLUE = "#0d1117", "#151b23", "#30363d", "#f0f6fc", "#9198a1", "#58a6ff"
LEVELS = ["#1f2630", "#0e4429", "#006d32", "#26a641", "#39d353"]
MONTHS = ["sty", "lut", "mar", "kwi", "maj", "cze", "lip", "sie", "wrz", "paź", "lis", "gru"]
WEEKDAYS = ["pon", "wt", "śr", "czw", "pt", "sob", "nd"]
TECH_COLORS = {
    "Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "SQL": "#e38c00", "Luau": "#00a2ff",
    "Node.js": "#5fa04e", "React": "#61dafb", "React Native": "#61dafb", "Flask": "#6fc7c0", "Firebase": "#ffa000",
    "MongoDB": "#47a248", "SQLite": "#4aa3d8", "Docker": "#2496ed", "GitHub Actions": "#4a90ff", "Azure": "#2f8fe0",
}
QUERY = """query($login: String!) { user(login: $login) {
  createdAt
  contributionsCollection { contributionCalendar { totalContributions weeks { contributionDays { date contributionCount } } } }
  repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
    nodes { name description languages(first: 10) { edges { size node { name color } } } primaryLanguage { name color } }
  }
} }"""


def fetch(login: str, token: str) -> dict:
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {token}", "User-Agent": login, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise RuntimeError(f"GitHub zwrócił błąd: {result.get('errors')}")
    return result["data"]["user"]


def plural(n: int, one: str, few: str, many: str) -> str:
    if n == 1:
        return one
    return few if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else many


def longest_streak(days: list[tuple[date, int]]) -> int:
    best = current = 0
    previous = None
    for day, count in days:
        follows = previous is not None and day - previous == timedelta(days=1)
        current = (current if follows else 0) + 1 if count else 0
        best = max(best, current)
        previous = day
    return best


def level(count: int, top: int) -> int:
    return 0 if count == 0 else min(4, 1 + int(3 * math.sqrt(count / top) + 0.5))


def language_shares(repos: list[dict], limit: int = 5) -> list[tuple[str, str, float]]:
    sizes: Counter[str] = Counter()
    colors = {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            sizes[edge["node"]["name"]] += edge["size"]
            colors[edge["node"]["name"]] = edge["node"]["color"] or MUTED
    total = sum(sizes.values())
    if not total:
        return []
    top = [(name, colors[name], size / total) for name, size in sizes.most_common(limit)]
    rest = 1 - sum(share for _, _, share in top)
    return [*top, ("Inne", "#6e7681", rest)] if rest > 0.0005 else top


def wrap(text: str, width: int, lines: int) -> list[str]:
    result = [""]
    words = text.split()
    for word in words:
        candidate = f"{result[-1]} {word}".strip()
        if len(candidate) <= width:
            result[-1] = candidate
        elif len(result) < lines:
            result.append(word)
        else:
            result[-1] = result[-1][: width - 1].rstrip(" ,.:(") + "…"
            return result
    return result


def text(x: float, y: float, content: object, size: int = 14, color: str = TEXT, weight: int = 400, anchor: str = "start") -> str:
    return (
        f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{color}" font-weight="{weight}" '
        f'text-anchor="{anchor}">{escape(str(content))}</text>'
    )


def panel(x: float, y: float, w: float, h: float, fill: str = PANEL) -> str:
    return f'<rect x="{x + 0.5:g}" y="{y + 0.5:g}" width="{w - 1:g}" height="{h - 1:g}" rx="10" fill="{fill}" stroke="{LINE}"/>'


def svg(width: int, height: int, label: str, *parts: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(label)}" font-family="-apple-system,\'Segoe UI\',\'Noto Sans\',Helvetica,Arial,sans-serif">'
        + "".join(parts)
        + "</svg>\n"
    )


def pills(items: list[str], x: float, y: float, limit: float, colors: dict[str, str] | None = None) -> tuple[str, float]:
    parts = []
    left = x
    for item in items:
        color = (colors or {}).get(item)
        width = len(item) * 7.3 + (42 if color else 28)
        if left + width > limit:
            left = x
            y += 38
        tint = color or BLUE
        parts.append(
            f'<rect x="{left:g}" y="{y:g}" width="{width:g}" height="29" rx="14.5" fill="{tint}" fill-opacity=".13" '
            f'stroke="{tint}" stroke-opacity=".5"/>'
        )
        if color:
            parts.append(f'<circle cx="{left + 15:g}" cy="{y + 14.5:g}" r="4.5" fill="{color}"/>')
        parts.append(text(left + (width + (14 if color else 0)) / 2, y + 19.5, item, 13, TEXT, 500, "middle"))
        left += width + 9
    return "".join(parts), y + 29


def header(config: dict) -> str:
    tags, _ = pills(config["tags"], 44, 172, 660)
    shield = (
        '<g transform="translate(700 46)" fill="none" stroke="#39d353" stroke-width="6" stroke-linejoin="round" stroke-linecap="round">'
        '<path d="M50 0 L100 18 V60 C100 93 78 114 50 126 C22 114 0 93 0 60 V18 Z" fill="#39d353" fill-opacity=".1"/>'
        '<path d="M28 63 L44 79 L74 46"/></g>'
    )
    return svg(
        840, 230, f"{config['name']}. {config['role']}.",
        f'<defs><linearGradient id="g" x2="1" y2="1"><stop stop-color="{BG}"/><stop offset="1" stop-color="#0f2a3d"/></linearGradient></defs>',
        panel(0, 0, 840, 230, "url(#g)"),
        text(44, 80, config["name"], 46, TEXT, 700), text(44, 114, config["role"], 21, BLUE, 600),
        text(44, 144, config["tagline"], 15, MUTED), tags, shield,
    )


def stats(tiles: list[tuple[object, str]]) -> str:
    width = (840 - 3 * 14) / 4
    parts = []
    for i, (value, label) in enumerate(tiles):
        x = i * (width + 14)
        parts += [panel(x, 0, width, 112), text(x + width / 2, 58, value, 36, TEXT, 700, "middle"), text(x + width / 2, 86, label, 14, MUTED, 400, "middle")]
    return svg(840, 112, "; ".join(f"{label}: {value}" for value, label in tiles), *parts)


def about(education: list[list[str]], certificates: list[list[str]]) -> str:
    parts = [panel(0, 0, 413, 224), panel(427, 0, 413, 224), text(24, 38, "Wykształcenie", 20, TEXT, 600), text(451, 38, "Certyfikaty", 20, TEXT, 600)]
    for x, rows in ((24, education), (451, certificates)):
        for i, (title, detail) in enumerate(rows):
            y = 74 + i * 50
            parts.append(f'<rect x="{x}" y="{y - 14}" width="4" height="36" rx="2" fill="{LEVELS[4]}"/>')
            parts += [text(x + 16, y, title, 15, TEXT, 600), text(x + 16, y + 20, detail, 13, MUTED)]
    label = "; ".join(f"{title}, {detail}" for title, detail in [*education, *certificates])
    return svg(840, 224, f"Wykształcenie i certyfikaty: {label}", *parts)


def shade(color: str, factor: float) -> str:
    return "#" + "".join(f"{round(int(color[i : i + 2], 16) * factor):02x}" for i in (1, 3, 5))


def calendar(weeks: list[list[tuple[date, int]]], total: int) -> str:
    days = [day for week in weeks for day in week]
    top = max((count for _, count in days), default=0) or 1
    dx, dy = 11.2, 5.6
    origin_x, origin_y = 112, 96
    parts = [panel(0, 0, 840, 470), text(30, 42, "Aktywność w ostatnim roku", 20, TEXT, 600)]
    labels = []
    month = None
    for w, week in enumerate(weeks):
        for day, count in week:
            d = (day.weekday() + 1) % 7
            x = origin_x + (w - d) * dx
            y = origin_y + (w + d) * dy
            h = 3 + (52 * math.sqrt(count / top) if count else 0)
            color = LEVELS[level(count, top)]
            cx, cy = dx * 0.9, dy * 0.9
            parts.append(
                f'<path d="M{x - cx:.1f} {y - h:.1f}L{x:.1f} {y + cy - h:.1f}V{y + cy:.1f}L{x - cx:.1f} {y:.1f}Z" fill="{shade(color, 0.6)}"/>'
                f'<path d="M{x + cx:.1f} {y - h:.1f}L{x:.1f} {y + cy - h:.1f}V{y + cy:.1f}L{x + cx:.1f} {y:.1f}Z" fill="{shade(color, 0.8)}"/>'
                f'<path d="M{x:.1f} {y - cy - h:.1f}L{x + cx:.1f} {y - h:.1f}L{x:.1f} {y + cy - h:.1f}L{x - cx:.1f} {y - h:.1f}Z" fill="{color}"/>'
            )
        first = week[0][0]
        if first.month != month and first.day <= 7:
            labels.append(text(origin_x + (w - 7) * dx, origin_y + (w + 7) * dy + 14, MONTHS[first.month - 1], 12, MUTED, 400, "end"))
        month = first.month

    parts += labels
    active = sum(1 for _, count in days if count)
    streak = longest_streak(days)
    best_day, best = max(days, key=lambda item: item[1]) if days else (None, 0)
    facts = [
        (total, plural(total, "zmiana", "zmiany", "zmian") + " w ciągu roku"),
        (active, plural(active, "aktywny dzień", "aktywne dni", "aktywnych dni")),
        (streak, plural(streak, "dzień", "dni", "dni") + " najdłuższej serii"),
    ]
    if best:
        facts.append((best, f"najwięcej jednego dnia ({best_day.day} {MONTHS[best_day.month - 1]})"))
    for i, (value, label) in enumerate(facts):
        y = 74 + i * 33
        parts += [text(570, y, value, 21, LEVELS[4], 700, "end"), text(582, y, label, 14, TEXT)]

    counts = Counter()
    for day, count in days:
        counts[day.weekday()] += count
    most = max(counts.values(), default=0) or 1
    parts.append(text(30, 318, "Dni tygodnia", 14, MUTED))
    for i, name in enumerate(WEEKDAYS):
        x = 30 + i * 36
        height = 64 * counts[i] / most
        if counts[i]:
            parts.append(f'<rect x="{x}" y="{422 - height:.1f}" width="22" height="{height:.1f}" rx="3" fill="{LEVELS[3]}"/>')
        parts += [text(x + 11, 416 - height, counts[i], 12, TEXT, 400, "middle"), text(x + 11, 441, name, 12, MUTED, 400, "middle")]
    return svg(840, 470, f"Kalendarz aktywności: {total} zmian w ciągu roku", *parts)


def technologies(groups: dict[str, list[str]], shares: list[tuple[str, str, float]]) -> str:
    parts = [text(24, 38, "Technologie w projektach", 20, TEXT, 600), text(451, 38, "Języki w repozytoriach", 20, TEXT, 600)]
    y = 62.0
    for name, items in groups.items():
        parts.append(text(24, y + 10, name, 13, MUTED))
        block, bottom = pills(items, 24, y + 20, 400, TECH_COLORS)
        parts.append(block)
        y = bottom + 14
    height = round(y + 10)
    middle = height / 2 + 16
    radius, circumference, offset = 62, 2 * math.pi * 62, 0.0
    for _, color, share in shares:
        length = max(0.0, share * circumference - 2)
        parts.append(
            f'<circle cx="540" cy="{middle:g}" r="{radius}" fill="none" stroke="{color}" stroke-width="24" '
            f'stroke-dasharray="{length:.2f} {circumference - length:.2f}" stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 540 {middle:g})"/>'
        )
        offset += share * circumference
    start = middle + 5 - len(shares) * 15
    for i, (name, color, share) in enumerate(shares):
        row = start + i * 30 + 8
        percent = f"{share * 100:.1f}".replace(".", ",") + "%"
        parts += [f'<circle cx="652" cy="{row - 5}" r="6" fill="{color}"/>', text(667, row, name, 14), text(816, row, percent, 14, MUTED, 400, "end")]
    return svg(840, height, "Technologie w projektach i udział języków: " + ", ".join(f"{n} {s:.0%}" for n, _, s in shares),
        panel(0, 0, 413, height), panel(427, 0, 413, height), *parts)


def card(repo: dict, demo: bool) -> str:
    description = repo["description"] or ""
    parts = [panel(0, 0, 413, 134), text(20, 36, repo["name"], 17, BLUE, 600)]
    parts += [text(20, 62 + i * 20, line, 14, "#d1d7e0") for i, line in enumerate(wrap(description, 54, 2))]
    if language := repo["primaryLanguage"]:
        parts += [f'<circle cx="26" cy="110" r="6" fill="{language["color"] or MUTED}"/>', text(39, 115, language["name"], 13, MUTED)]
    if demo:
        parts += [f'<rect x="303" y="97" width="90" height="25" rx="12.5" fill="{LEVELS[4]}" fill-opacity=".14"/>', text(348, 114, "demo online", 12, LEVELS[4], 600, "middle")]
    return svg(413, 134, f"{repo['name']}: {description}", *parts)


def build(config: dict, user: dict) -> dict[str, str]:
    repos = [r for r in user["repositories"]["nodes"] if r["name"] != config["login"]]
    raw = user["contributionsCollection"]["contributionCalendar"]
    weeks = [[(date.fromisoformat(d["date"]), d["contributionCount"]) for d in w["contributionDays"]] for w in raw["weeks"]]
    shares = language_shares(repos)
    languages = {e["node"]["name"] for r in repos for e in r["languages"]["edges"]}
    projects, online = len(repos), len(set(config["demo"]) & {r["name"] for r in repos})
    files = {
        "header.svg": header(config),
        "stats.svg": stats([
            (projects, plural(projects, "publiczny projekt", "publiczne projekty", "publicznych projektów")),
            (online, plural(online, "aplikacja online", "aplikacje online", "aplikacji online")),
            (len(languages), plural(len(languages), "język", "języki", "języków")),
            (user["createdAt"][:4], "na GitHubie od"),
        ]),
        "about.svg": about(config["education"], config["certificates"]),
        "calendar.svg": calendar(weeks, raw["totalContributions"]),
        "technologies.svg": technologies(config["technologies"], shares),
    }
    for repo in repos:
        files[f"projects/{repo['name']}.svg"] = card(repo, repo["name"] in config["demo"])
    return files


def main() -> int:
    config = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        print("Ustaw zmienną GITHUB_TOKEN", file=sys.stderr)
        return 2
    files = build(config, fetch(config["login"], token))
    for name, content in files.items():
        path = OUTPUT / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    print(f"Zapisano {len(files)} plików")
    return 0


if __name__ == "__main__":
    sys.exit(main())
