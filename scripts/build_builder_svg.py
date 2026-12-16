"""Build the contribution-graph animation (original pixel builder) as SVG.

Reads the last year of contributions from GitHub GraphQL, then writes
dist/builder-dark.svg and dist/builder-light.svg.
"""
import json
import math
import os
import pathlib
import random
import urllib.request

LOGIN = os.environ.get("LOGIN", "gal07")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = pathlib.Path(os.environ.get("OUT_DIR", "dist"))

QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        weeks { contributionDays { contributionCount } }
      }
    }
  }
}"""

CELL, GAP = 12, 4
PITCH = CELL + GAP
ROW = 3          # the row the builder walks along
DUR = 20.0       # seconds for one full pass
SAMPLES = 10     # frames per jump

THEMES = {
    "dark": {
        "bg": "#0D1117", "empty": "#161B22",
        "ramp": ["#0E4429", "#006D32", "#26A641", "#39D353"],
        "flash": "#FFFFFF", "body": "#3A6EA5", "skin": "#F4C7A1",
        "helmet": "#2EC4B6", "eye": "#0D1117",
    },
    "light": {
        "bg": "#FFFFFF", "empty": "#EBEDF0",
        "ramp": ["#9BE9A8", "#40C463", "#30A14E", "#216E39"],
        "flash": "#FFFFFF", "body": "#3A6EA5", "skin": "#F4C7A1",
        "helmet": "#2EC4B6", "eye": "#0D1117",
    },
}


def fetch_weeks():
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": LOGIN}}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if "errors" in body:
        raise SystemExit(f"GraphQL error: {body['errors']}")
    weeks = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    # grid[row][col]: row = weekday (0-6), col = week index
    cols = len(weeks)
    grid = [[0] * cols for _ in range(7)]
    for c, week in enumerate(weeks):
        for r, day in enumerate(week["contributionDays"][:7]):
            grid[r][c] = day["contributionCount"]
    return grid


def level(count, max_count):
    if count == 0 or max_count == 0:
        return -1
    return min(3, int(math.ceil(count / max_count * 4)) - 1)


def build(theme_name, grid):
    t = THEMES[theme_name]
    rows, cols = len(grid), len(grid[0])
    width = cols * PITCH + 24
    height = rows * PITCH + 24
    max_count = max(max(r) for r in grid) or 1
    rng = random.Random(7)  # stable jump-target choice between builds

    def col_x(c):
        return 12 + c * PITCH + CELL / 2

    ground = 12 + ROW * PITCH + CELL
    # landing targets: every other column that has contributions on the walk row
    candidates = [c for c in range(0, cols, 2) if grid[ROW][c] > 0]
    if not candidates:
        candidates = list(range(0, cols, 2))
    targets = candidates
    jumps = len(targets)
    total = jumps * SAMPLES

    pts_x = [col_x(-1)] + [col_x(c) for c in targets]
    kts, xs, ys = [], [], []
    for j in range(jumps):
        xa, xb = pts_x[j], pts_x[j + 1]
        for s in range(SAMPLES):
            f = s / SAMPLES
            kts.append((j * SAMPLES + s) / total)
            xs.append(xa + (xb - xa) * f)
            ys.append(ground - 26 * math.sin(math.pi * f))
    kts.append(1.0)
    xs.append(pts_x[-1])
    ys.append(ground)

    cells = []
    target_index = {c: j for j, c in enumerate(targets)}
    for r in range(rows):
        for c in range(cols):
            lvl = level(grid[r][c], max_count)
            color = t["ramp"][lvl] if lvl >= 0 else t["empty"]
            x, y = 12 + c * PITCH, 12 + r * PITCH
            anim = ""
            if r == ROW and c in target_index:
                landing = min(0.97, (target_index[c] * SAMPLES + SAMPLES - 1) / total)
                values = [color, color, t["flash"], t["empty"], t["empty"], color]
                keys = [0, max(0, landing - 0.004), landing, landing + 0.012, 0.98, 1]
                anim = (
                    f'<animate attributeName="fill" dur="{DUR}s" repeatCount="indefinite" '
                    f'values="{";".join(values)}" keyTimes="{";".join(f"{k:.4f}" for k in keys)}"/>'
                )
            cells.append(
                f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2" fill="{color}">{anim}</rect>'
            )

    kt = ";".join(f"{k:.4f}" for k in kts)
    vals = ";".join(f"{x:.1f} {y:.1f}" for x, y in zip(xs, ys))
    sprite = f'''
  <g>
    <animateTransform attributeName="transform" type="translate" dur="{DUR}s" repeatCount="indefinite"
      calcMode="linear" keyTimes="{kt}" values="{vals}"/>
    <g transform="translate(0,-7)">
      <rect x="-5" y="-1" width="10" height="8" rx="2" fill="{t['body']}"/>
      <circle cx="0" cy="-5" r="4.5" fill="{t['skin']}"/>
      <path d="M-5 -5.5 Q-5 -11 0 -11 Q5 -11 5 -5.5 Z" fill="{t['helmet']}"/>
      <rect x="-6.5" y="-6" width="13" height="1.6" rx="0.8" fill="{t['helmet']}"/>
      <circle cx="-1.6" cy="-4.8" r="0.7" fill="{t['eye']}"/>
      <circle cx="1.6" cy="-4.8" r="0.7" fill="{t['eye']}"/>
      <rect x="-4" y="7" width="3" height="2" fill="{t['eye']}"/>
      <rect x="1" y="7" width="3" height="2" fill="{t['eye']}"/>
    </g>
  </g>'''

    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-label="Contribution graph with a builder jumping across commits">
  <rect width="{width}" height="{height}" rx="12" fill="{t['bg']}"/>
  {''.join(cells)}
  {sprite}
</svg>
'''


def main():
    grid_file = os.environ.get("GRID_FILE")  # local preview only; CI reads GraphQL
    if grid_file:
        with open(grid_file, encoding="utf-8") as fh:
            grid = json.load(fh)
    else:
        grid = fetch_weeks()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in THEMES:
        (OUT / f"builder-{name}.svg").write_text(build(name, grid), encoding="utf-8")
        print(f"wrote {OUT / f'builder-{name}.svg'}")


if __name__ == "__main__":
    main()
