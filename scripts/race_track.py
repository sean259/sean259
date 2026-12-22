#!/usr/bin/env python3
"""Draw the profile's GitHub activity panel from live data.

Usage:
  GITHUB_TOKEN=... python scripts/race_track.py <username> dist
  python scripts/race_track.py --demo dist      # random data, labelled as demo

Writes activity.svg into the output folder.
"""
import datetime as dt
import json
import os
import random
import sys
import urllib.request
from html import escape

WIDTH, PAD = 900, 36
INNER = WIDTH - 2 * PAD
WEEKS_SHOWN = 26
TIMEZONE = dt.timezone(dt.timedelta(hours=8))  # Philippines

TEXT, MUTED, ACCENT = "#f4f1ff", "#9a93b8", "#ff2fd6"
LINE, AXIS, TRACK = "#1c1830", "#3a3360", "#211c38"
BAR = "url(#bar)"

# The typeface travels inside each image, because GitHub blocks outside fonts.
TYPE = ("text{font-family:Archivo,-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}"
        ".wide{font-family:ArchivoWide,Archivo,-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:600}"
        ".tech{font-family:ArchivoTech,'Arial Narrow',Archivo,'Segoe UI',Arial,sans-serif;font-weight:500}"
        ".body{font-family:Archivo,-apple-system,'Segoe UI',Helvetica,Arial,sans-serif;font-weight:400}")
FONT_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "fonts.css")


def stylesheet():
    faces = ""
    if os.path.exists(FONT_FILE):
        with open(FONT_FILE, encoding="utf-8") as f:
            faces = f.read()
    return f"<style>{faces}{TYPE}</style>"


def panel(width, height):
    """Dark card with a soft top light."""
    return (
        '<defs><linearGradient id="pf" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#120e24"/>'
        '<stop offset="1" stop-color="#07060d"/></linearGradient><linearGradient id="pe" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#2ff3ff" stop-opacity="0.6"/><stop offset="0.5" stop-color="#9b5cff" stop-opacity="0.25"/><stop offset="1" stop-color="#ff2fd6" stop-opacity="0.5"/>'
        "</linearGradient></defs>"
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="13.5" fill="url(#pf)" stroke="url(#pe)"/>'
    )


QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount contributionLevel } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes {
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name } }
        }
      }
    }
  }
}"""


def fetch(login, token):
    body = json.dumps({"query": QUERY, "variables": {"login": login}}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=body,
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        sys.exit(f"GitHub API error: {data['errors']}")
    user = data["data"]["user"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = [w["contributionDays"] for w in cal["weeks"]]
    langs = {}
    for repo in user["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            name = e["node"]["name"]
            langs[name] = langs.get(name, 0) + e["size"]
    return weeks, cal["totalContributions"], langs


def demo():
    """53 weeks of random data ending today."""
    rnd = random.Random(7)
    today = dt.date.today()
    day = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    weeks, total = [], 0
    while day <= today:
        if day.weekday() == 6:
            weeks.append([])
        n = rnd.choice([0, 0, 0, 1, 2, 3, 5, 8, 12])
        weeks[-1].append({"date": day.isoformat(), "contributionCount": n,
                          "contributionLevel": LEVELS[min(4, (n + 2) // 3)]})
        total += n
        day += dt.timedelta(days=1)
    return weeks, total, {"TypeScript": 50, "JavaScript": 30, "CSS": 20}


def summarize(weeks, total):
    days = [d["contributionCount"] for w in weeks for d in w]
    longest = run = 0
    for n in days:
        run = run + 1 if n else 0
        longest = max(longest, run)
    if days and days[-1] == 0:  # today may have no commits yet
        days = days[:-1]
    current = 0
    for n in reversed(days):
        if not n:
            break
        current += 1
    active = sum(1 for w in weeks for d in w if d["contributionCount"])
    return {"total": total, "active": active, "current": current, "longest": longest}


LEVELS = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
HEAT = ["#17142a", "#0d3d58", "#0b7899", "#14c3e6", "#8af8ff"]   # one hue, dark to bright
BLUE, SOFT = "#2ff3ff", "#c9c3e6"


def axis_step(peak):
    """A round gridline step that covers the peak in two to four intervals."""
    for step in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000):
        if peak <= step * 4:
            return step
    return 5000


def nice_date(iso):
    d = dt.date.fromisoformat(iso)
    return f"{d:%b} {d.day}"


def smooth(points):
    """Monotone cubic path through the points, so the line never overshoots."""
    n = len(points)
    if n < 2:
        return ""
    xs, ys = zip(*points)
    d = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(n - 1)]
    m = [d[0]] + [0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0
    path = f"M{xs[0]:.1f},{ys[0]:.1f}"
    for i in range(n - 1):
        h = (xs[i + 1] - xs[i]) / 3
        path += (f" C{xs[i] + h:.1f},{ys[i] + m[i] * h:.1f} {xs[i + 1] - h:.1f},{ys[i + 1] - m[i + 1] * h:.1f}"
                 f" {xs[i + 1]:.1f},{ys[i + 1]:.1f}")
    return path


def build(weeks, totals, stats, langs, updated):
    """weeks: daily calendar from GitHub; totals: (first date, contributions) per week."""
    def text(x, y, body, size=12, fill=MUTED, extra=""):
        return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" {extra}>{body}</text>'

    def eyebrow(x, y, body, extra=""):
        return text(x, y, body.upper(), 10.5, MUTED, f'letter-spacing="1.4" {extra}')

    height = 600
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" width="{WIDTH}" height="{height}">', stylesheet(),
        panel(WIDTH, height),
        '<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2ff3ff" stop-opacity="0.3"/>'
        '<stop offset="1" stop-color="#2ff3ff" stop-opacity="0"/></linearGradient>'
        '<radialGradient id="halo"><stop offset="0" stop-color="#ff2fd6" stop-opacity="0.7"/><stop offset="1" stop-color="#ff2fd6" stop-opacity="0"/></radialGradient>'
        '<filter id="glow" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="2.4" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter><linearGradient id="top" x1="0" x2="1"><stop offset="0" stop-color="#2ff3ff" stop-opacity="0"/><stop offset="0.5" stop-color="#ff2fd6" stop-opacity="0.95"/>'
        '<stop offset="1" stop-color="#2ff3ff" stop-opacity="0"/></linearGradient></defs>',
        f'<rect x="120" y="0.5" width="{WIDTH - 240}" height="1" fill="url(#top)"/>',
    ]

    # ---- headline figures
    best_first, best = max(totals, key=lambda w: w[1]) if totals else ("", 0)
    days_counted = sum(len(w) for w in weeks) or 1
    tiles = [
        ("Contributions", f"{stats['total']:,}", "", "Last 12 months"),
        ("Active days", f"{stats['active']:,}", "", f"{stats['active'] / days_counted:.0%} of days"),
        ("Current streak", f"{stats['current']:,}", "day" if stats["current"] == 1 else "days",
         f"Longest {stats['longest']} day{'' if stats['longest'] == 1 else 's'}"),
        ("Best week", f"{best:,}", "", f"Week of {nice_date(best_first)}" if best else "No contributions yet"),
    ]
    col = WIDTH / 4
    for k, (label, value, unit, note) in enumerate(tiles):
        x = k * col + (PAD if k == 0 else 28)
        out.append(eyebrow(x, 40, label))
        unit = f' <tspan class="body" font-size="15" fill="{MUTED}">{unit}</tspan>' if unit else ""
        out.append(text(x, 82, f"{value}{unit}", 36, TEXT, 'class="wide"'))
        out.append(text(x, 104, note, 12.5, SOFT))
        if k:
            out.append(f'<path d="M{k * col:.0f},26 V108" stroke="{LINE}"/>')
    out.append(f'<path d="M1,130.5 H{WIDTH - 1}" stroke="{LINE}"/>')

    # ---- contribution calendar, the whole year
    top, step, cell = 190, 15, 11
    grid_x = WIDTH - PAD - (len(weeks) * step - (step - cell))
    out.append(eyebrow(PAD, 162, "Contribution calendar"))
    legend_x = WIDTH - PAD - (len(HEAT) * 15 - 4) - 30
    out.append(text(legend_x - 8, 162, "Less", 11, MUTED, 'text-anchor="end"'))
    for k, color in enumerate(HEAT):
        out.append(f'<rect x="{legend_x + k * 15}" y="153" width="11" height="11" rx="2.5" fill="{color}"/>')
    out.append(text(WIDTH - PAD, 162, "More", 11, MUTED, 'text-anchor="end"'))
    for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        out.append(text(PAD, top + row * step + 9.5, name, 10.5))
    last_month, last_x = None, -99
    for c, week in enumerate(weeks):
        x = grid_x + c * step
        month = week[0]["date"][:7]
        if month != last_month:
            if last_month is not None and x - last_x >= 30 and x < WIDTH - PAD - 20:
                out.append(text(x, top - 9, dt.date.fromisoformat(week[0]["date"]).strftime("%b"), 10.5))
                last_x = x
            last_month = month
        offset = 7 - len(week) if c == 0 else 0
        for i, day in enumerate(week):
            level = LEVELS.index(day.get("contributionLevel", "NONE")) if day.get("contributionLevel") in LEVELS else 0
            out.append(f'<rect x="{x}" y="{top + (i + offset) * step}" width="{cell}" height="{cell}" rx="2.5" fill="{HEAT[level]}"{' filter="url(#glow)"' if level == 4 else ''}/>')
    out.append(f'<path d="M1,325.5 H{WIDTH - 1}" stroke="{LINE}"/>')

    # ---- weekly trend
    left, right, ctop, base = PAD + 30, 560, 392, 530
    peak = max([n for _, n in totals] + [1])
    gstep = axis_step(peak)
    ceiling = max(gstep * -(-peak // gstep), gstep)
    out.append(eyebrow(PAD, 357, "Contributions per week"))
    out.append(text(right, 357, f"Last {len(totals)} full weeks", 11, MUTED, 'text-anchor="end"'))
    for v in range(0, ceiling + 1, gstep):
        y = base - v / ceiling * (base - ctop)
        out.append(f'<path d="M{left},{y:.1f} H{right}" stroke="{AXIS if v == 0 else LINE}"/>')
        out.append(text(left - 10, y + 4, f"{v:,}", 10.5, MUTED, 'text-anchor="end"'))
    span = max(len(totals) - 1, 1)
    pts = [(left + k / span * (right - left), base - n / ceiling * (base - ctop)) for k, (_, n) in enumerate(totals)]
    line = smooth(pts)
    if line:
        out.append(f'<path d="{line} L{right},{base} L{left},{base}Z" fill="url(#area)"/>')
        out.append(f'<path d="{line}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-linejoin="round" filter="url(#glow)"/>')
    last_month = None
    last_x = -99
    for k, (first, n) in enumerate(totals):
        x = pts[k][0]
        if first[:7] != last_month:
            if last_month is not None and x - last_x >= 34 and x < right - 12:
                out.append(text(x, base + 20, dt.date.fromisoformat(first).strftime("%b"), 10.5, MUTED, 'text-anchor="middle"'))
                last_x = x
            last_month = first[:7]
    if best:
        k = next(i for i, w in enumerate(totals) if w[0] == best_first)
        bx, by = pts[k]
        out.append(f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="14" fill="url(#halo)"/>'
                   f'<circle cx="{bx:.1f}" cy="{by:.1f}" r="4.5" fill="#07060d" stroke="{ACCENT}" stroke-width="2"/>')
        anchor = "end" if bx > right - 60 else "start"
        dx = -12 if anchor == "end" else 12
        out.append(text(bx + dx, by - 2, f"{best} contributions", 12, TEXT, f'text-anchor="{anchor}" font-weight="600"'))
        out.append(text(bx + dx, by + 13, f"Week of {nice_date(best_first)}", 11, MUTED, f'text-anchor="{anchor}"'))

    # ---- languages
    lx, end = 616, WIDTH - PAD
    out.append(f'<path d="M588,326 V{height - 1}" stroke="{LINE}"/>')
    out.append(eyebrow(lx, 357, "Languages"))
    out.append(text(end, 357, "Public repos", 11, MUTED, 'text-anchor="end"'))
    ranked = sorted(((s_, n) for n, s_ in langs.items() if n != "Other"), reverse=True)
    top_langs = ranked[:5]
    rest = sum(s_ for s_, _ in ranked[5:]) + langs.get("Other", 0)
    if rest:
        top_langs.append((rest, "Other"))
    whole = sum(s_ for s_, _ in top_langs) or 1
    for k, (size, name) in enumerate(top_langs):
        y = 392 + k * 29
        out.append(text(lx, y, escape(name), 12.5, TEXT))
        out.append(text(end, y, f"{size / whole:.0%}", 12.5, SOFT, 'text-anchor="end" font-variant-numeric="tabular-nums"'))
        out.append(f'<rect x="{lx}" y="{y + 7}" width="{end - lx}" height="3" rx="1.5" fill="{TRACK}"/>')
        out.append(f'<rect x="{lx}" y="{y + 7}" width="{max(size / whole * (end - lx), 3):.1f}" height="3" rx="1.5" '
                   f'fill="{BLUE if k == 0 else SOFT}" opacity="{1 if k == 0 else 0.55}"/>')

    out.append(text(PAD, height - 22, escape(updated), 11))
    out.append("</svg>")
    return "\n".join(out)


def weekly(weeks):
    """Weekly totals for the last 26 complete weeks; the week in progress would always dip."""
    done = [w for w in weeks if len(w) == 7]
    if weeks and len(weeks[-1]) < 7:
        done = [w for w in weeks[:-1] if len(w) == 7]
    return [(w[0]["date"], sum(d["contributionCount"] for d in w)) for w in done][-26:]


def main():
    args = sys.argv[1:]
    if len(args) != 2:
        sys.exit(__doc__)
    who, dest = args
    if who == "--demo":
        weeks, total, langs = demo()
        updated = "Demo data, not real contributions"
    else:
        token = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN is not set")
        weeks, total, langs = fetch(who, token)
        now = dt.datetime.now(TIMEZONE)
        updated = f"Updated {now:%b} {now.day}, {now.year}"
    os.makedirs(dest, exist_ok=True)
    path = os.path.join(dest, "activity.svg")
    with open(path, "w", encoding="utf-8") as f:
        f.write(build(weeks, weekly(weeks), summarize(weeks, total), langs, updated))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
