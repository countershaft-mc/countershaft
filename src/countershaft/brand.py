"""Draw the logo, title texture, title panorama and logo studies as SVG, and export PNGs.

Needs rsvg-convert. Everything except the panorama also needs fonttools (the `brand` dependency group).
"""

import math
import random
import shutil
import subprocess

from .project import ROOT, PackError

BRAND = ROOT / "assets/brand"
INK = "#191c20"
PAPER = "#f0e9df"
AMBER = "#ed9b45"


def svg(body, width=256, height=256):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'width="{width}" height="{height}"><title>Countershaft</title>{body}</svg>\n'
    )


def belt(color=AMBER, hub=PAPER):
    # Unequal pulleys make the mark a drive system rather than a chain link.
    first, second = (83, 176, 34), (159, 90, 48)
    angle = math.atan2(second[1] - first[1], second[0] - first[0])
    spread = math.acos((first[2] - second[2]) / math.dist(first[:2], second[:2]))

    def point(circle, direction):
        return f"{circle[0] + circle[2] * math.cos(direction):.1f} {circle[1] + circle[2] * math.sin(direction):.1f}"

    a, b = point(first, angle - spread), point(second, angle - spread)
    c, d = point(second, angle + spread), point(first, angle + spread)
    return (
        f'<path d="M{a} {b} A48 48 0 1 1 {c} L{d} A34 34 0 0 1 {a}Z" '
        f'fill="none" stroke="{color}" stroke-width="14" stroke-linejoin="round"/>'
        f'<g fill="none" stroke="{hub}">'
        '<circle cx="83" cy="176" r="12" stroke-width="8"/>'
        '<circle cx="159" cy="90" r="24" stroke-width="10"/></g>'
    )


def transfer():
    return (
        f'<path fill="{AMBER}" d="M196 48H88L44 92v72l44 44h108v-40h-92l-20-20v-40l20-20h92Z"/>'
        f'<path fill="{PAPER}" d="M128 112h84v32h-84Z"/>'
        f'<circle fill="{INK}" cx="180" cy="128" r="7"/>'
    )


def coupling():
    return (
        f'<path d="M190 74a78 78 0 1 0 0 108" fill="none" stroke="{AMBER}" '
        'stroke-width="32" stroke-linecap="square"/>'
        f'<path fill="{PAPER}" d="M112 112h108v32H112Z"/>'
        f'<circle cx="128" cy="128" r="23" fill="{PAPER}"/>'
        f'<circle cx="128" cy="128" r="9" fill="{INK}"/>'
    )


def wordmark(color, text="COUNTERSHAFT"):
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.ttLib import TTFont

    font = TTFont(BRAND / "font/BarlowSemiCondensed-Bold.ttf")
    glyphs = font.getGlyphSet()
    cmap = font.getBestCmap()
    advance = 0
    paths = []
    for letter in text:
        glyph_name = cmap[ord(letter)]
        pen = SVGPathPen(glyphs)
        glyphs[glyph_name].draw(pen)
        paths.append(f'<path transform="translate({advance} 0)" d="{pen.getCommands()}"/>')
        advance += font["hmtx"][glyph_name][0] + 18
    return f'<g fill="{color}" transform="translate(0 112) scale(.16 -.16)">' + "".join(paths) + "</g>", round(
        advance * 0.16
    )


def stone(seed, width, height, step):
    # Square stone tiles with aligned seams, so the six faces read as one quiet tiled room.
    rng = random.Random(seed)
    body = [f'<rect width="{width}" height="{height}" fill="#0e1013"/>']
    for row in range(math.ceil(height / step)):
        for column in range(math.ceil(width / step)):
            x, y = column * step + 3, row * step + 3
            side = step - 6
            shade = 0x1D + rng.randint(-4, 4)
            fill = f"#{shade:02x}{shade + 2:02x}{shade + 5:02x}"
            body.append(
                f'<rect x="{x:.0f}" y="{y:.0f}" width="{side:.0f}" height="{side:.0f}" fill="{fill}"/>'
                f'<path d="M{x:.0f} {y + side:.0f}V{y:.0f}H{x + side:.0f}" fill="none" '
                'stroke="#ffffff" stroke-opacity=".045" stroke-width="4"/>'
                f'<path d="M{x + side:.0f} {y:.0f}V{y + side:.0f}H{x:.0f}" fill="none" '
                'stroke="#000000" stroke-opacity=".28" stroke-width="4"/>'
            )
            for _ in range(rng.randint(0, 3)):
                # Sparse flecks keep large flat tiles from looking like a UI grid.
                fx, fy = x + rng.uniform(10, side - 10), y + rng.uniform(10, side - 10)
                body.append(f'<rect x="{fx:.0f}" y="{fy:.0f}" width="4" height="4" fill="#000000" fill-opacity=".22"/>')
    return "".join(body)


def panorama_face(seed, size=1024, tiles=8):
    return svg(stone(seed, size, size, size / tiles), size, size)


def caption(color, text, cap_height, x, y):
    """Text in the brand face, drawn as paths, with its cap line at y."""
    letters, width = wordmark(color, text)
    scale = cap_height / 112
    return f'<g transform="translate({x} {y}) scale({scale:.4f})">{letters}</g>', width * scale


def shade(width, height, start=0.92, end=0.25):
    return (
        '<defs><linearGradient id="shade"><stop offset="0" stop-color="#191c20" '
        f'stop-opacity="{start}"/><stop offset="1" stop-color="#191c20" stop-opacity="{end}"/>'
        f'</linearGradient></defs><rect width="{width}" height="{height}" fill="url(#shade)"/>'
    )


MODRINTH_SECTIONS = {
    "industry": "THE INDUSTRY",
    "world": "THE WORLD",
    "removed": "WHAT'S GONE",
    "start": "GETTING STARTED",
    "install": "INSTALL",
}


def modrinth():
    """The Modrinth page banner and section headers, in assets/modrinth/."""
    folder = ROOT / "assets/modrinth"
    folder.mkdir(parents=True, exist_ok=True)
    width, height = 1600, 500
    tile = f'<rect width="256" height="256" rx="48" fill="{INK}"/>'
    letters, _ = wordmark(PAPER)
    tagline, _ = caption(AMBER, "FROM THE FIRST WATER WHEEL TO A NUCLEAR REACTOR", 31, 420, 300)
    details, _ = caption(PAPER, "A CREATE INDUSTRY PACK  /  MINECRAFT 1.21.1  /  NEOFORGE", 22, 422, 362)
    banner = (
        stone(7, width, height, 125)
        + shade(width, height)
        + f'<g transform="translate(110 122)">{tile}{belt()}</g>'
        + f'<g transform="translate(420 120)">{letters}</g>'
        + tagline
        + f'<g opacity=".75">{details}</g>'
        + f'<rect x="422" y="404" width="120" height="6" fill="{AMBER}"/>'
    )
    outputs = {"banner": svg(banner, width, height)}
    for name, title in MODRINTH_SECTIONS.items():
        text, _ = caption(PAPER, title, 50, 76, 45)
        outputs[f"section-{name}"] = svg(
            stone(len(name), width, 140, 70)
            + shade(width, 140, 0.9, 0.55)
            + f'<rect x="40" y="35" width="8" height="70" fill="{AMBER}"/>'
            + text,
            width,
            140,
        )
    for name, content in outputs.items():
        (folder / f"{name}.svg").write_text(content)
        subprocess.run(["rsvg-convert", str(folder / f"{name}.svg"), "-o", str(folder / f"{name}.png")], check=True)
    return sorted(outputs)


def panorama():
    folder = BRAND / "panorama"
    folder.mkdir(parents=True, exist_ok=True)
    for face in range(6):
        source = folder / f"panorama_{face}.svg"
        source.write_text(panorama_face(face))
        subprocess.run(["rsvg-convert", str(source), "-o", str(folder / f"panorama_{face}.png")], check=True)


def export(panorama_only=False):
    if not shutil.which("rsvg-convert"):
        raise PackError("Install rsvg-convert (librsvg) to export brand images.")
    panorama()
    if panorama_only:
        return {"exported": "panorama"}
    try:
        import fontTools  # noqa: F401
    except ImportError as error:
        raise PackError("Install the brand tools first: uv run --group brand ./countershaft brand") from error
    BRAND.mkdir(parents=True, exist_ok=True)
    tile = f'<rect width="256" height="256" rx="48" fill="{INK}"/>'
    (BRAND / "icon.svg").write_text(svg(tile + belt()))
    (BRAND / "mark.svg").write_text(svg(belt(INK, INK)))
    (BRAND / "mark-light.svg").write_text(svg(belt()))
    for appearance, color in [("dark", PAPER), ("light", INK)]:
        letters, width = wordmark(color)
        (BRAND / f"wordmark-{appearance}.svg").write_text(svg(letters, width, 120))
        body = tile + belt() + f'<g transform="translate(300 68)">{letters}</g>'
        (BRAND / f"lockup-{appearance}.svg").write_text(svg(body, width + 308, 256))
    letters, width = wordmark(PAPER)
    # Minecraft 1.21.1 samples only 44/64 texture rows: 176 of this 256px export.
    scale = min(1024 / (width + 308), 168 / 256)
    offset_x = (1024 - (width + 308) * scale) / 2
    subtitle, subtitle_width = wordmark(AMBER, "CREATE AUTOMATION")
    subtitle_scale = width * 0.68 / subtitle_width
    title = (
        f'<g transform="translate({offset_x:.2f} 4) scale({scale:.6f})">'
        + tile
        + belt()
        + f'<g transform="translate(300 32)" stroke="{INK}" '
        'stroke-width="12" paint-order="stroke">' + letters + "</g>"
        f'<g transform="translate(300 168) scale({subtitle_scale:.6f})" stroke="{INK}" '
        'stroke-width="12" paint-order="stroke">' + subtitle + "</g></g>"
    )
    (BRAND / "title.svg").write_text(svg(title, 1024, 256))
    # Both lines live in one title texture. Suppress the separately positioned edition overlay.
    (BRAND / "edition.svg").write_text(svg("", 512, 64))
    for number, (name, mark) in enumerate([("belt", belt()), ("transfer", transfer()), ("coupling", coupling())], 1):
        (BRAND / f"explorations/{number:02}-{name}.svg").write_text(svg(tile + mark))
    for size in [32, 64, 128, 256, 512, 1024]:
        subprocess.run(
            [
                "rsvg-convert",
                "-w",
                str(size),
                "-h",
                str(size),
                str(BRAND / "icon.svg"),
                "-o",
                str(BRAND / f"icon-{size}.png"),
            ],
            check=True,
        )
    subprocess.run(
        ["rsvg-convert", "--background-color", PAPER, str(BRAND / "lockup-light.svg"), "-o", str(BRAND / "lockup.png")],
        check=True,
    )
    for name in ["title", "edition"]:
        subprocess.run(["rsvg-convert", str(BRAND / f"{name}.svg"), "-o", str(BRAND / f"{name}.png")], check=True)
    modrinth()
    return {"exported": "all"}
