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


def oval(x, y, rx, ry, fill="white", kind=""):
    return ("oval", x, y, rx, ry, fill, kind)


def poly(points, fill="white"):
    return ("poly", points, fill, "", None)


def line(*points):
    return ("line", list(points))


def feet(fill="white"):
    return [oval(side * 10, -5.5, 9, 5.5, fill) for side in (-1, 1)]


def body():
    return poly([(-12, -46), (12, -46), (22, -9), (-22, -9)])


def head():
    return oval(0, -65, 27, 27)


def face(mood, eye=-61.5):
    """Ögon och mun efter humör."""
    result = []
    for side in (-1, 1):
        x = side * 10
        if mood == "dead":
            result += [line((x - 4, eye - 3.5), (x + 4, eye + 4.5)),
                       line((x + 4, eye - 3.5), (x - 4, eye + 4.5))]
        else:
            result.append(oval(x, eye, 3.5, 3.5, "black", "eye"))
        if mood == "sour":
            result.append(line((x + side * 5, eye - 9.5), (x - side * 4, eye - 5.5)))
    if mood in ("sour", "dead"):
        result.append(line(*arc(0, eye + 13.5, 7, 5, 200, 340)))
    else:
        result.append(line(*arc(0, eye + 8, 7, 5.5, 20, 160)))
    return result


def hermes(stage, mood):
    if stage == 0:
        return [wing(30, -42, 0.7, 1), oval(0, -40, 33, 40)]
    result = []
    if stage >= 5:
        result += [poly([(-14, -46), (14, -46), (34, -6), (-34, -6)], "red"),
                   line((-34, -60), (-34, -4)), oval(-34, -63, 7, 7, "yellow")]
    for side in (-1, 1):
        result.append(oval(side * 10, -5.5, 9, 5.5, "yellow" if stage >= 4 else "white"))
        if stage >= 4:
            result.append(wing(side * 18, -8, 0.45, side))
    result += [body(), head()] + face(mood)
    if stage >= 2:
        result.append(poly(arc(0, -85, 17, 16, 180, 360), "yellow"))
        result.append(line((-30, -84), (30, -84)))
        if stage >= 3:
            scale = {3: 0.55, 4: 0.7, 5: 0.95}[stage]
            result += [wing(side * 20, -90, scale, side) for side in (-1, 1)]
    return result


def viking(stage, mood):
    if stage == 0:  # ägg med två horn
        return [poly([(side * x, y) for x, y in
                      [(24, -60), (44, -74), (42, -92), (34, -78), (18, -72)]], "yellow")
                for side in (-1, 1)] + [
            oval(0, -40, 31, 40),
            line((-30, -42), (-18, -34), (-6, -42), (6, -34), (18, -42), (30, -36))]
    result = []
    if stage >= 5:  # mantel
        result.append(poly([(-14, -46), (14, -46), (34, -6), (-34, -6)], "red"))
    result += feet() + [body(), head()]
    if stage >= 4:  # skägg
        result.append(poly([(-22, -56), (-10, -52), (0, -55), (10, -52), (22, -56), (18, -38),
                            (9, -42), (0, -26), (-9, -42), (-18, -38)], "yellow"))
    result += face(mood, -63)
    if stage >= 3:  # horn
        k = {3: 0.7, 4: 0.85, 5: 1.1}[stage]
        result += [poly([(side * (18 + x * k), -84 + y * k) for x, y in
                         [(0, 0), (16, -6), (18, -24), (8, -14), (-2, -10)]], "yellow")
                   for side in (-1, 1)]
    if stage >= 2:  # hjälm
        result += [poly(arc(0, -77, 25, 20, 180, 360)), line((-27, -77), (27, -77)),
                   line((0, -77), (0, -97))]
    if stage >= 5:  # sköld
        result += [oval(-28, -27, 17, 17, "red"), oval(-28, -27, 5, 5, "yellow"),
                   line((-28, -44), (-28, -33)), line((-28, -21), (-28, -10))]
    return result


def woman_head(mood, hair, fringe):
    """Hår bakom huvudet, lugg och ögonfransar."""
    result = hair + [head(), poly(arc(0, -74, 25, 19, 195, 345)
                                  + [(14, -84), (2, -76), (-8, -83)], fringe)]
    result += face(mood)
    if mood != "dead":
        result += [line((side * 13, -65), (side * 16, -68)) for side in (-1, 1)]
    return result


def coffee(stage, mood):
    if stage == 0:  # en kaffeböna
        return [oval(0, -40, 31, 40), line((3, -77), (-8, -58), (8, -36), (-6, -4))]
    result = feet() + [body()]
    if stage >= 4:  # förkläde
        result += [poly([(-11, -36), (11, -36), (16, -11), (-16, -11)], "yellow"),
                   line((-11, -36), (-8, -46)), line((11, -36), (8, -46))]
    braids = [oval(side * 27, -52, 9, 19, "yellow") for side in (-1, 1)]
    result += woman_head(mood, braids, "yellow")
    if stage >= 3:  # mössa
        result += [poly(arc(0, -80, 23, 17, 180, 360), "red"), line((-25, -80), (25, -80)),
                   oval(0, -99, 5, 5, "yellow")]
    if stage >= 2:  # mugg som växer
        width, height = {2: (13, 14), 3: (16, 17), 4: (18, 20), 5: (28, 30)}[stage]
        x, y = 23, -27
        left, top = x - width / 2, y - height / 2
        result += [line(*arc(x + width / 2, y, 6, 6, -90, 90)),
                   poly([(left, top), (x + width / 2, top), (x + width / 2 - 1, y + height / 2),
                         (left + 1, y + height / 2)], "red"),
                   oval(left, -26, 5, 5)]
        for dx in {2: [0], 3: [-7, 1], 4: [-7, 1], 5: [-7, 1, 9]}[stage]:
            low = top - 3
            result.append(line((x + dx, low), (x + dx + 3, low - 5), (x + dx - 1, low - 10),
                               (x + dx + 2, low - 15)))
    return result


def artist(stage, mood):
    if stage == 0:  # ägg med färgklickar
        return [oval(0, -40, 31, 40), oval(-10, -54, 8, 7, "red"), oval(12, -38, 9, 8, "yellow"),
                oval(-8, -20, 7, 6, "black")]
    result = feet() + [body()]
    if stage >= 4:  # målarrock
        result.append(poly([(-13, -38), (13, -38), (19, -10), (-19, -10)], "red"))
    bob = [poly([(-20, -84), (20, -84), (33, -66), (34, -44), (20, -40), (-20, -40),
                 (-34, -44), (-33, -66)], "black")]
    result += woman_head(mood, bob, "black")
    if stage >= 3:  # basker
        result += [oval(4, -91, 24, 9, "red"), line((4, -100), (7, -106))]
    if stage >= 2:  # pensel
        k = 1.4 if stage >= 5 else 1
        tip_x, tip_y = 21 + 12 * k, -24 - 26 * k
        result += [line((21, -24), (tip_x, tip_y)),
                   poly([(tip_x - 4, tip_y), (tip_x + 6, tip_y - 12), (tip_x + 4, tip_y + 3)], "yellow"),
                   oval(21, -25, 5, 5)]
    if stage >= 5:  # palett
        result += [oval(-27, -28, 19, 14, "yellow"), oval(-35, -32, 4, 4, "red"),
                   oval(-25, -35, 4, 4, "black"), oval(-18, -28, 4, 4), oval(-30, -22, 4, 4, "red")]
    return result


FIGURES = {"hermes": ("Hermes", hermes), "viking": ("Vikingen", viking),
           "coffee": ("Kaffeälskaren", coffee), "artist": ("Konstnären", artist)}


def shapes(stage, mood, who="hermes"):
    """Lista med ("poly", punkter, färg, klass, ankare), ("oval", x, y, rx, ry, färg, klass)
    och ("line", punkter)."""
    return FIGURES[who][1](stage, mood)


def svg(stage, mood, who="hermes"):
    colors = {"white": "#fff", "black": "#111", "red": "#e5484d", "yellow": "#ffd23f"}

    def points(items):
        return " ".join(f"{x:.1f},{y:.1f}" for x, y in items)

    parts = []
    for shape in shapes(stage, mood, who):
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
            f'aria-label="{FIGURES[who][0]}"><g transform="scale({scale})"><g class="body">'
            + "".join(parts) + "</g></g></svg>")


def paint(draw, cx, base, height, stage, mood, rgb, who="hermes"):
    """Ritar på en Pillow-bild. rgb översätter färgnamnen till skärmens färger."""
    u = height / 100 * SIZE[stage]
    black = rgb["black"]

    def place(items):
        return [(cx + x * u, base + y * u) for x, y in items]

    for shape in shapes(stage, mood, who):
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
