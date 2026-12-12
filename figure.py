"""Gubbens form, ritad en gång och använd både för webben (SVG) och e-ink (Pillow).

Mått: mitten är x=0, fötterna y=0 och en full gubbe är ungefär 100 hög.
"""
from math import cos, pi, sin

WING = [(0, 0), (10, -18), (34, -24), (28, -13), (36, -9), (24, -1), (29, 4), (12, 10)]
SIZE = [1, 0.7, 0.8, 0.9, 0.95, 1]  # gubben växer med stadierna


def wing(x, y, scale, side, fill="white"):
    points = [(x + side * px * scale, y + py * scale) for px, py in WING]
    return ("poly", points, fill, "wl" if side < 0 else "wr", (x, y))


def arc(cx, cy, rx, ry, start, stop, steps=12):
    angles = [start + (stop - start) * n / steps for n in range(steps + 1)]
    return [(cx + rx * cos(a * pi / 180), cy + ry * sin(a * pi / 180)) for a in angles]


def shapes(stage, mood):
    """Lista med ("poly", punkter, färg, klass, ankare), ("oval", x, y, rx, ry, färg, klass)
    och ("line", punkter)."""
    if stage == 0:
        return [wing(30, -42, 0.7, 1), ("oval", 0, -40, 33, 40, "white", "")]
    result = []
    if stage >= 5:
        result += [("poly", [(-14, -46), (14, -46), (34, -6), (-34, -6)], "red", "", None),
                   ("line", [(-34, -60), (-34, -4)]),
                   ("oval", -34, -63, 7, 7, "yellow", "")]
    for side in (-1, 1):
        result.append(("oval", side * 10, -5.5, 9, 5.5, "yellow" if stage >= 4 else "white", ""))
        if stage >= 4:
            result.append(wing(side * 18, -8, 0.45, side))
    result.append(("poly", [(-12, -46), (12, -46), (22, -9), (-22, -9)], "white", "", None))
    result.append(("oval", 0, -65, 27, 27, "white", ""))
    for side in (-1, 1):
        x = side * 10
        if mood == "dead":
            result += [("line", [(x - 4, -65), (x + 4, -57)]), ("line", [(x + 4, -65), (x - 4, -57)])]
        else:
            result.append(("oval", x, -61.5, 3.5, 3.5, "black", "eye"))
        if mood == "sour":
            result.append(("line", [(x + side * 5, -71), (x - side * 4, -67)]))
    if mood in ("sour", "dead"):
        result.append(("line", arc(0, -48, 7, 5, 200, 340)))
    else:
        result.append(("line", arc(0, -53.5, 7, 5.5, 20, 160)))
    if stage >= 2:
        result.append(("poly", arc(0, -85, 17, 16, 180, 360), "yellow", "", None))
        result.append(("line", [(-30, -84), (30, -84)]))
        if stage >= 3:
            scale = {3: 0.55, 4: 0.7, 5: 0.95}[stage]
            result += [wing(side * 20, -90, scale, side) for side in (-1, 1)]
    return result


def svg(stage, mood):
    colors = {"white": "#fff", "black": "#111", "red": "#e5484d", "yellow": "#ffd23f"}

    def points(items):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in items)

    parts = []
    for shape in shapes(stage, mood):
        if shape[0] == "line":
            parts.append(f'<polyline points="{points(shape[1])}" fill="none"/>')
        elif shape[0] == "oval":
            _, x, y, rx, ry, fill, kind = shape
            parts.append(f'<ellipse class="{kind}" cx="{x}" cy="{y}" rx="{rx}" ry="{ry}" '
                         f'fill="{colors[fill]}"/>')
        else:
            _, items, fill, kind, anchor = shape
            origin = f' style="transform-origin:{anchor[0]}px {anchor[1]}px"' if anchor else ""
            parts.append(f'<polygon class="{kind}"{origin} points="{points(items)}" '
                         f'fill="{colors[fill]}"/>')
    scale = SIZE[stage]
    return (f'<svg class="figure {mood}" viewBox="-62 -120 124 122" stroke="#111" '
            f'stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" role="img" '
            f'aria-label="Hermes"><g transform="scale({scale})"><g class="body">'
            + "".join(parts) + "</g></g></svg>")


def paint(draw, cx, base, height, stage, mood, rgb):
    """Ritar på en Pillow-bild. rgb översätter färgnamnen till skärmens färger."""
    u = height / 100 * SIZE[stage]
    black = rgb["black"]

    def place(items):
        return [(cx + x * u, base + y * u) for x, y in items]

    for shape in shapes(stage, mood):
        if shape[0] == "line":
            draw.line(place(shape[1]), fill=black, width=4, joint="curve")
        elif shape[0] == "oval":
            _, x, y, rx, ry, fill, _ = shape
            box = place([(x - rx, y - ry), (x + rx, y + ry)])
            draw.ellipse(box, fill=rgb[fill], outline=black, width=1 if fill == "black" else 4)
        else:
            outline = place(shape[1])
            draw.polygon(outline, fill=rgb[shape[2]])
            draw.line(outline + outline[:2], fill=black, width=4, joint="curve")
