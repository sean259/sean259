#!/usr/bin/env python3
"""Draw the profile's contribution race and dashboard from live GitHub data.

A sports car drives left to right under the contribution graph. As it passes
each week, that week's contributions drop into the car and fill the fuel gauge.

Usage:
  GITHUB_TOKEN=... python scripts/race_track.py <username> dist
  python scripts/race_track.py --demo dist          # random data, labelled as demo
  python scripts/race_track.py --placeholder dist   # empty grid, before the first run

Writes race-track.svg and dashboard.svg into the output folder.
"""
import datetime as dt
import json
import os
import random
import sys
import urllib.request
from html import escape

CELL, GAP = 11, 4
STEP = CELL + GAP
PAD_X, PAD_TOP = 30, 92
LAP_SECONDS = 16
DRIVE = 0.92          # share of the lap spent driving; the rest is the refill
CAR_SCALE = 0.46
CAR_LEN = 260 * CAR_SCALE

LEVEL_COLORS = {
    "NONE": "#1e1b2e",
    "FIRST_QUARTILE": "#5b1f4a",
    "SECOND_QUARTILE": "#a3245a",
    "THIRD_QUARTILE": "#ff5e7e",
    "FOURTH_QUARTILE": "#ffd36b",
}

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
          edges { size node { name color } }
        }
      }
    }
  }
}"""

FONT = "<style>text{font-family:'Segoe UI',Verdana,sans-serif}</style>"

# Side view, nose pointing right, 260 wide, tyres touching y=70.
CAR_DEFS = """
<linearGradient id="paint" x1="0" y1="0" x2="0" y2="1">
  <stop offset="0" stop-color="#ff6a5e"/><stop offset="0.38" stop-color="#f0222f"/><stop offset="1" stop-color="#8d0b1c"/>
</linearGradient>
<linearGradient id="glass" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#4b6a94"/><stop offset="0.45" stop-color="#18203a"/><stop offset="1" stop-color="#0b0e1b"/>
</linearGradient>
<g id="wheel">
  <circle r="19.5" fill="#0b0b11"/><circle r="14.6" fill="#23242f"/>
  <path d="M-11,-7 A13,13 0 0 1 -3,-12.6 L-2,-8 A8,8 0 0 0 -7,-4.5Z" fill="#ffd36b"/>
  <g>
    <g stroke="#d9dcea" stroke-width="2.3" stroke-linecap="round">
      <path d="M0,0 L-2.6,-13 M0,0 L2.6,-13"/>
      <path d="M0,0 L-2.6,-13 M0,0 L2.6,-13" transform="rotate(72)"/>
      <path d="M0,0 L-2.6,-13 M0,0 L2.6,-13" transform="rotate(144)"/>
      <path d="M0,0 L-2.6,-13 M0,0 L2.6,-13" transform="rotate(216)"/>
      <path d="M0,0 L-2.6,-13 M0,0 L2.6,-13" transform="rotate(288)"/>
    </g>
    <animateTransform attributeName="transform" type="rotate" from="0" to="360" dur="0.55s" repeatCount="indefinite"/>
  </g>
  <circle r="14.2" fill="none" stroke="#d9dcea" stroke-width="1.5"/><circle r="3" fill="#f0222f"/>
</g>
<g id="car">
  <!-- exhaust flame -->
  <path d="M8,53 L-16,50.5 L-9,53.5 L-20,56 L8,57Z" fill="#ffb13b">
    <animate attributeName="opacity" values="1;0.35;0.9;0.2;1" dur="0.35s" repeatCount="indefinite"/>
  </path>
  <!-- rear wing -->
  <path d="M19,23 L15,9 L20,9 L27,22Z" fill="#12121c"/>
  <path d="M-3,5 L33,8.5 Q35,11 32,11.5 L-3,9.5Z" fill="#1d1d2b"/><path d="M-5,2 L0,2 L1,13 L-4,13Z" fill="#f0222f"/>
  <!-- dark underbody seen through the arches -->
  <path d="M14,44 L250,46 L252,62 L14,62Z" fill="#0c0c14"/>
  <!-- body -->
  <path d="M12,59 C7,53 5,45 7,35 L4,24 C18,21.5 33,21 46,18.5 C66,8.5 88,3.5 112,3.5 C137,3.5 160,12 181,24.5 C207,27 235,33.5 250,43.5 C256,47.5 259,53 256,60 L225,60 A22.7,22.7 0 1 0 183,60 L72,60 A22.7,22.7 0 1 0 30,60Z" fill="url(#paint)"/>
  <!-- side glass -->
  <path d="M82,21.5 C95,11 108,7.8 120,7.8 C140,8.2 157,15 171,24.8 L148,26.2Z" fill="url(#glass)"/>
  <path d="M117,7.6 L122,7.6 L127,24.8 L121,24.4Z" fill="#a50f20"/>
  <path d="M133,10 L141,12 L153,25.4 L146,25.6Z" fill="#fff" opacity="0.16"/>
  <!-- engine louvres on the rear deck -->
  <path d="M50,19.5 L66,12.5 M56,20.5 L72,13 M62,21.2 L78,13.8" stroke="#3b0710" stroke-width="2"/>
  <!-- highlights and shut lines -->
  <path d="M8,27 C60,22 150,28 186,28.5 C212,30 234,36 249,44.5" fill="none" stroke="#ffb3a8" stroke-width="1.3" opacity="0.8"/>
  <path d="M104,26 L99,52 L166,54 C170,44 168,34 162,27.5" fill="none" stroke="#6d0715" stroke-width="1"/>
  <!-- side intake -->
  <path d="M76,33 L103,30 L96,47 L84,45Z" fill="#0d0d16"/><path d="M80,36 L98,34" stroke="#3a3a4d" stroke-width="1.2"/>
  <path d="M100,47 C130,42 158,44 178,50 L178,54 L98,54Z" fill="#6d0715" opacity="0.55"/>
  <!-- skirt, splitter, diffuser -->
  <path d="M73,57 L182,57 L185,63 L70,63Z" fill="#12121c"/>
  <path d="M226,57 L257,57 L262,62 L227,62Z" fill="#12121c"/><path d="M234,50 L254,52 L255,56 L236,56Z" fill="#12121c"/>
  <path d="M8,52 L29,55 L29,62 L14,62Z" fill="#12121c"/>
  <!-- mirror, lights -->
  <path d="M157,21 L166,19.5 L167,24 L159,25Z" fill="#c4182a"/>
  <path d="M214,33.5 L243,40.5 L247,44 L224,39.5Z" fill="#12121c"/><path d="M217,34.8 L243,41.2 L245,43 L226,38Z" fill="#fff6c2"/>
  <path d="M5,28 L22,27.5 L20,31 L6,32Z" fill="#ff3d5a"/><path d="M6,29 L16,28.7 L15,30 L6.4,30.5Z" fill="#ffd0d6"/>
  <use href="#wheel" x="51" y="50.5"/><use href="#wheel" x="204" y="50.5"/>
</g>"""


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
            name, color = e["node"]["name"], e["node"]["color"] or "#8b86a8"
            langs[name] = (langs.get(name, (0, color))[0] + e["size"], color)
    return weeks, cal["totalContributions"], langs


def fake(empty):
    """53 weeks ending today, either empty or random."""
    rnd, levels = random.Random(7), list(LEVEL_COLORS)
    today = dt.date.today()
    day = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    weeks, total = [], 0
    while day <= today:
        if day.weekday() == 6:
            weeks.append([])
        n = 0 if empty else rnd.choice([0, 0, 0, 1, 2, 3, 5, 8, 12])
        weeks[-1].append({
            "date": day.isoformat(), "contributionCount": n,
            "contributionLevel": levels[min(4, (n + 2) // 3)],
        })
        total += n
        day += dt.timedelta(days=1)
    langs = {} if empty else {"TypeScript": (50, "#3178c6"), "JavaScript": (30, "#f1e05a"), "CSS": (20, "#663399")}
    return weeks, total, langs


def streaks(weeks):
    """(current, longest) run of days with contributions."""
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
    return current, longest


def plural(n, word):
    return f"{n:,} {word}" + ("" if n == 1 else "s")


def build_track(weeks, total, note=""):
    cols = len(weeks)
    width = PAD_X * 2 + cols * STEP - GAP
    grid_bottom = PAD_TOP + 7 * STEP - GAP
    road_y, road_h = grid_bottom + 30, 34
    ground = road_y + 25
    height = road_y + road_h + 42
    start, end = -CAR_LEN - 30, width + 30
    travel = end - start

    def arrival(col):
        """Fraction of the lap at which the cockpit is under this week."""
        x = PAD_X + col * STEP + CELL / 2
        return (x - CAR_LEN * 0.5 - start) / travel * DRIVE

    current, _ = streaks(weeks)
    subtitle = note or f"{plural(total, 'contribution')} in the last year · {current}-day streak"
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        FONT, f"<defs>{CAR_DEFS}",
        f'<clipPath id="frame"><rect width="{width}" height="{height}" rx="14"/></clipPath></defs>',
        f'<g clip-path="url(#frame)"><rect width="{width}" height="{height}" fill="#0f0d1a"/>',
        f'<text x="{PAD_X}" y="34" font-size="18" font-weight="800" fill="#fff">CONTRIBUTION GRAND PRIX</text>',
        f'<text x="{PAD_X}" y="54" font-size="12" fill="#a99bd6">{escape(subtitle)}</text>',
    ]

    # month labels, skipping any that would collide
    last_month, last_x = None, -99
    for c, week in enumerate(weeks):
        month = week[0]["date"][:7]
        x = PAD_X + c * STEP
        if month != last_month:
            if last_month is not None and x - last_x >= 30 and x < width - PAD_X - 20:
                name = dt.date.fromisoformat(week[0]["date"]).strftime("%b")
                out.append(f'<text x="{x}" y="{PAD_TOP - 8}" font-size="10" fill="#8a80b3">{name}</text>')
                last_x = x
            last_month = month

    # grid: empty cells underneath, one animated group of fuel per week on top
    fuel, sums = [], []
    running = 0
    for c, week in enumerate(weeks):
        x = PAD_X + c * STEP
        offset = 7 - len(week) if c == 0 else 0  # a partial first week ends on Saturday
        cells = []
        for i, day in enumerate(week):
            y = PAD_TOP + (i + offset) * STEP
            out.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{LEVEL_COLORS["NONE"]}"/>')
            if day["contributionCount"]:
                color = LEVEL_COLORS.get(day["contributionLevel"], LEVEL_COLORS["FIRST_QUARTILE"])
                cells.append(f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>')
            running += day["contributionCount"]
        sums.append(running)
        if cells:
            t, t2 = arrival(c), arrival(c) + 0.03
            anim = f'dur="{LAP_SECONDS}s" repeatCount="indefinite"'
            fuel.append(
                f'<g>{"".join(cells)}'
                f'<animate attributeName="opacity" values="1;1;0;0;1" keyTimes="0;{t:.4f};{t2:.4f};0.96;1" {anim}/>'
                f'<animateTransform attributeName="transform" type="translate" values="0 0;0 0;0 46;0 0;0 0" '
                f'keyTimes="0;{t:.4f};{t2:.4f};{t2 + 0.001:.4f};1" {anim}/></g>'
            )

    # road
    out += [
        f'<rect y="{road_y}" width="{width}" height="{road_h}" fill="#1a1728"/>',
        f'<rect y="{road_y}" width="{width}" height="2" fill="#ff5e7e" opacity="0.8"/>',
        f'<rect y="{road_y + road_h - 2}" width="{width}" height="2" fill="#ff5e7e" opacity="0.35"/>',
        f'<path d="M0,{road_y + 17} H{width}" stroke="#ffd36b" stroke-width="2" stroke-dasharray="16 14" opacity="0.55"/>',
    ]
    for x0 in (PAD_X - 16, width - PAD_X + 4):  # start and finish lines
        for k in range(10):
            fill = "#fff" if (k // 2 + k) % 2 else "#0b0b11"
            out.append(f'<rect x="{x0 + k % 2 * 6}" y="{road_y + 2 + k // 2 * 6}" width="6" height="6" fill="{fill}"/>')

    out += fuel

    # the car always stays level and faces the way it drives
    mid = width / 2 - CAR_LEN / 2
    out.append(
        f'<g transform="translate({mid:.1f} 0)">'
        f'<ellipse cx="{CAR_LEN / 2:.1f}" cy="{ground}" rx="{CAR_LEN / 2:.1f}" ry="3.5" fill="#ff5e7e" opacity="0.3"/>'
        f'<g transform="translate(0 {ground - 70 * CAR_SCALE:.1f}) scale({CAR_SCALE})"><use href="#car"/></g>'
        f'<animateTransform attributeName="transform" type="translate" '
        f'values="{start:.1f} 0;{end:.1f} 0;{end:.1f} 0" keyTimes="0;{DRIVE};1" '
        f'dur="{LAP_SECONDS}s" repeatCount="indefinite"/></g>'
    )

    # fuel gauge fills with the running total
    gw, gx = 150, width - PAD_X - 150
    out.append(f'<text x="{gx - 10}" y="39" font-size="11" fill="#a99bd6" text-anchor="end">Fuel</text>'
               f'<rect x="{gx}" y="29" width="{gw}" height="12" rx="6" fill="#1e1b2e"/>')
    if total:
        values = [0] + [s / running * gw for s in sums] + [gw, 0]
        times = [0] + [arrival(c) + 0.03 for c in range(cols)] + [0.97, 1]
        out.append(
            f'<rect x="{gx}" y="29" width="{gw}" height="12" rx="6" fill="#ffd36b">'
            f'<animate attributeName="width" values="{";".join(f"{v:.1f}" for v in values)}" '
            f'keyTimes="{";".join(f"{t:.4f}" for t in times)}" dur="{LAP_SECONDS}s" repeatCount="indefinite"/></rect>'
        )

    # legend
    ly = height - 27
    out.append(f'<text x="{PAD_X}" y="{ly + 9.5}" font-size="11" fill="#a99bd6">Less</text>')
    for k, color in enumerate(LEVEL_COLORS.values()):
        out.append(f'<rect x="{PAD_X + 32 + k * 16}" y="{ly}" width="{CELL}" height="{CELL}" rx="2" fill="{color}"/>')
    out.append(f'<text x="{PAD_X + 118}" y="{ly + 9.5}" font-size="11" fill="#a99bd6">More</text>')
    if not note:
        today = dt.datetime.now(dt.timezone.utc).strftime("%b %d, %Y").replace(" 0", " ")
        out.append(f'<text x="{width - PAD_X}" y="{ly + 9.5}" font-size="11" fill="#8a80b3" text-anchor="end">Updated {today}</text>')
    out.append("</g></svg>")
    return "\n".join(out)


def build_dashboard(weeks, total, langs, note=""):
    width, height, inner = 851, 196, 851 - 2 * PAD_X
    current, longest = streaks(weeks)
    active = sum(1 for w in weeks for d in w if d["contributionCount"])
    blank = note and not total
    tiles = [("Contributions, last year", total), ("Active days", active),
             ("Current streak", current), ("Longest streak", longest)]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        FONT, f'<rect width="{width}" height="{height}" rx="14" fill="#0f0d1a"/>',
        f'<defs><clipPath id="bar"><rect x="{PAD_X}" y="116" width="{inner}" height="14" rx="7"/></clipPath></defs>',
    ]
    for k, (label, value) in enumerate(tiles):
        x = PAD_X + k * inner / 4
        text = "–" if blank else f"{value:,}"
        unit = " days" if "streak" in label and not blank and value != 1 else " day" if "streak" in label and not blank else ""
        out.append(f'<text x="{x:.0f}" y="56" font-size="30" font-weight="800" fill="#ffd36b">{text}'
                   f'<tspan font-size="14" font-weight="400" fill="#c9b8ff">{unit}</tspan></text>'
                   f'<text x="{x:.0f}" y="78" font-size="12" fill="#c9b8ff">{label}</text>')
    out.append(f'<rect x="{PAD_X}" y="116" width="{inner}" height="14" rx="7" fill="#1e1b2e"/>')

    ranked = sorted(((s, n, c) for n, (s, c) in langs.items()), reverse=True)
    top, rest = ranked[:5], sum(s for s, _, _ in ranked[5:])
    if rest:
        top.append((rest, "Other", "#6f6597"))
    whole = sum(s for s, _, _ in top)
    if whole:
        x = PAD_X
        for k, (size, name, color) in enumerate(top):
            w = size / whole * inner
            out.append(f'<rect x="{x:.1f}" y="116" width="{max(w - 2, 1):.1f}" height="14" fill="{color}" clip-path="url(#bar)"/>')
            lx = PAD_X + k * inner / 6
            out.append(f'<circle cx="{lx + 5:.0f}" cy="158" r="5" fill="{color}"/>'
                       f'<text x="{lx + 16:.0f}" y="162" font-size="12" fill="#fff">{escape(name)} '
                       f'<tspan fill="#a99bd6">{size / whole:.0%}</tspan></text>')
            x += w
    else:
        out.append(f'<text x="{PAD_X}" y="162" font-size="12" fill="#a99bd6">{escape(note or "No public code yet")}</text>')
    out.append("</svg>")
    return "\n".join(out)


def main():
    args = sys.argv[1:]
    if len(args) != 2:
        sys.exit(__doc__)
    who, dest = args
    note = ""
    if who == "--demo":
        weeks, total, langs = fake(empty=False)
        note = "Demo data, not real contributions"
    elif who == "--placeholder":
        weeks, total, langs = fake(empty=True)
        note = "Waiting for the first GitHub Action run"
    else:
        token = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN is not set")
        weeks, total, langs = fetch(who, token)
    os.makedirs(dest, exist_ok=True)
    for name, svg in (("race-track.svg", build_track(weeks, total, note)),
                      ("dashboard.svg", build_dashboard(weeks, total, langs, note))):
        with open(os.path.join(dest, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print(f"wrote {dest}/{name}")


if __name__ == "__main__":
    main()
