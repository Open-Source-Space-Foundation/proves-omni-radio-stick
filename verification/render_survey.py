"""Draw the station survey's aggregate distributions as a static SVG.

Usage: python render_survey.py survey.json out.svg
"""

import json
import sys
from html import escape

BAR, UNKNOWN_BAR = "#257de0", "#9c9c9c"
INK, MUTED, GRID = "#191919", "#666666", "#e5e5e5"
PANELS = (
    ("Receiver radio, per station", ("fields", "radio", "stations")),
    ("Receiver radio, per detection", ("reception_weighted", "radio")),
    ("Antenna family, per station", ("fields", "antenna_family", "stations")),
)
LABEL_W, PLOT_W, ROW, GAP, TOP = 110, 300, 22, 36, 44


def panel(title, dist, y):
    out = [f'<text x="0" y="{y}" fill="{INK}" font-size="13" font-weight="600">{escape(title)}</text>']
    y += 10
    for x in (0, 25, 50, 75, 100):
        gx = LABEL_W + PLOT_W * x / 100
        out.append(
            f'<line x1="{gx}" x2="{gx}" y1="{y}" y2="{y + ROW * len(dist)}" stroke="{GRID}"/>'
        )
    for name, v in dist.items():
        w = max(2.0, PLOT_W * v["pct"] / 100)
        color = UNKNOWN_BAR if name == "unknown" else BAR
        out += [
            f'<text x="{LABEL_W - 8}" y="{y + 15}" fill="{INK}" font-size="12" text-anchor="end">{escape(name)}</text>',
            f'<rect x="{LABEL_W}" y="{y + 4}" width="{w:.1f}" height="14" rx="3" fill="{color}"/>',
            f'<text x="{LABEL_W + w + 6:.1f}" y="{y + 15}" fill="{MUTED}" font-size="11">'
            f'{v["pct"]:g}% ({v["n"]:,})</text>',
        ]
        y += ROW
    return out, y + GAP


def render(survey):
    body, y = [], TOP
    for title, path in PANELS:
        dist = survey
        for key in path:
            dist = dist[key]
        rows, y = panel(title, dist, y)
        body += rows
    head = (
        f'{survey["stations"]:,} TinyGS stations, {survey["detections"]:,} Electra detections, '
        f'{survey["window"][0]} to {survey["window"][1]}'
    )
    width = LABEL_W + PLOT_W + 110
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{y - GAP + 16}" '
        f'font-family="Helvetica, Arial, sans-serif" role="img">'
        f'<rect width="100%" height="100%" fill="#ffffff"/>'
        f'<text x="0" y="18" fill="{MUTED}" font-size="12">{escape(head)}</text>'
        + "".join(body)
        + "</svg>\n"
    )


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        svg = render(json.load(f))
    with open(sys.argv[2], "w") as f:
        f.write(svg)
