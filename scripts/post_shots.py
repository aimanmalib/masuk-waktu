"""Cut the write-up's Sentry screenshots from the full-size captures, number what matters, and stamp their addresses.

    python3 scripts/post_shots.py cut <captures-dir>   # writes public/post/<name>.png for every shot in the config
    python3 scripts/post_shots.py stamp                # ?v=<file hash> on every image address in the write-up

What to cut and mark lives in design/post-shots.json. The full-size captures are not in the repository: they show the
name of the machine the evaluation ran on. `cut` needs Pillow; `stamp` needs nothing. The stamp exists because the CDN
keeps an image for hours, so a changed picture needs a changed address.
"""

import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
POST = ROOT / "docs" / "submission" / "POST.md"
IMAGES = ROOT / "public" / "post"
FONT = ROOT / "public" / "fonts" / "figtree-latin.woff2"
LABEL_ROW, LEGEND_ROW, BADGE = 30, 34, 11


def load() -> dict[str, Any]:
    return json.loads((ROOT / "design" / "post-shots.json").read_text(encoding="utf-8"))


def per_strip(panel: dict[str, Any], key: str, default: str = "") -> list[str]:
    """`source` and `label` hold one value for the panel, or a list with one for each strip (two captures side by side)."""
    value = panel.get(key, default)
    if isinstance(value, str):
        return [value] * len(panel["strips"])
    if len(value) != len(panel["strips"]):
        raise ValueError(f"{key} has {len(value)} values for {len(panel['strips'])} strips")
    return value


def exposed(config: dict[str, Any]) -> list[str]:
    """Panels that would publish a row on the keep-out list, or one left out as unreadable."""
    found = []
    for name, shot in config["shots"].items():
        for index, panel in enumerate(shot["panels"]):
            top, bottom = panel["y"]
            rows = [row for source in set(per_strip(panel, "source", name))
                    for row in config["keep_out"].get(source, []) + config["left_out"].get(source, [])]
            if any(top < end and start < bottom for start, end in rows):
                found.append(f"{name} panel {index}")
    return found


def layout(config: dict[str, Any], shot: dict[str, Any]) -> dict[str, Any]:
    """Where every panel lands: canvas size and, per panel, its top and the left edge of each strip."""
    scale, pad = shot["scale"], config["pad"]
    y, right, places = pad, 0, []
    for index, panel in enumerate(shot["panels"]):
        y += (config["panel_gap"] if index else 0) + (LABEL_ROW if "label" in panel else 0)
        x, lefts = pad, []
        for x0, x1 in panel["strips"]:
            lefts.append(x)
            x += round((x1 - x0) * scale) + config["seam"]
        right = max(right, x - config["seam"])
        places.append({"top": y, "lefts": lefts})
        y += round((panel["y"][1] - panel["y"][0]) * scale)
    return {"size": (right + pad, y + LEGEND_ROW + pad), "places": places}


def text_px(config: dict[str, Any], shot: dict[str, Any]) -> float:
    """Height of the smallest Sentry text once the site has fitted the picture to its column."""
    width = layout(config, shot)["size"][0]
    return shot.get("smallest_text", 12) * shot["scale"] * min(1, config["column_px"] / width)


def mark_box(shot: dict[str, Any], places: list[dict[str, Any]], mark: dict[str, Any]) -> tuple[float, ...]:
    """The mark's box on the canvas. It must sit inside one strip of its panel; `strip` says which when two captures share x."""
    panel, place = shot["panels"][mark["panel"]], places[mark["panel"]]
    x0, y0, x1, y1 = mark["box"]
    top, bottom = panel["y"]
    for number, ((left, right), at) in enumerate(zip(panel["strips"], place["lefts"])):
        if mark.get("strip", number) == number and left <= x0 and x1 <= right and top <= y0 and y1 <= bottom:
            s = shot["scale"]
            return at + (x0 - left) * s, place["top"] + (y0 - top) * s, at + (x1 - left) * s, place["top"] + (y1 - top) * s
    raise ValueError(f"mark {mark['box']} is outside panel {mark['panel']}")


def badge_at(shot: dict[str, Any], places: list[dict[str, Any]], mark: dict[str, Any]) -> tuple[float, float]:
    """Centre of the mark's numbered circle on the canvas."""
    x0, y0, x1, y1 = mark_box(shot, places, mark)
    side = mark.get("badge", "right")
    return x0 - BADGE - 5 if side == "left" else x1 + BADGE + 5, y1 + 4 if side == "below" else (y0 + y1) / 2


def cut(captures: Path) -> None:
    from PIL import Image, ImageDraw, ImageFont

    config = load()
    if bad := exposed(config):
        sys.exit(f"these panels show a row the config keeps out: {', '.join(bad)}")
    colour = json.loads((ROOT / "design" / "tokens.json").read_text(encoding="utf-8"))["color"]
    accent, ink, rule = colour["accent"], colour["light"]["text"], colour["light"]["border"]

    def font(size: int, weight: int) -> Any:
        face = ImageFont.truetype(str(FONT), size)
        face.set_variation_by_axes([weight])
        return face

    for name, shot in config["shots"].items():
        plan = layout(config, shot)
        width, height = plan["size"]
        canvas = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(canvas)

        def badge(x: float, y: float, number: int) -> None:
            big = Image.new("L", (BADGE * 8, BADGE * 8), 0)
            ImageDraw.Draw(big).ellipse((0, 0, BADGE * 8 - 1, BADGE * 8 - 1), fill=255)
            canvas.paste(accent, (round(x - BADGE), round(y - BADGE)), big.resize((BADGE * 2, BADGE * 2), Image.LANCZOS))
            draw.text((x, y), str(number), font=font(15, 800), fill="white", anchor="mm")

        for index, (panel, place) in enumerate(zip(shot["panels"], plan["places"])):
            sources = per_strip(panel, "source", name)
            paired = isinstance(panel.get("source"), list)
            (y0, y1), top = panel["y"], place["top"]
            tall = round((y1 - y0) * shot["scale"])
            for number, ((x0, x1), left) in enumerate(zip(panel["strips"], place["lefts"])):
                source = Image.open(captures / sources[number]).convert("RGB")
                piece = source.crop((x0, y0, x1, y1)).resize((round((x1 - x0) * shot["scale"]), tall), Image.LANCZOS)
                canvas.paste(piece, (left, top))
                if number:
                    x = left - config["seam"] // 2
                    for y in range(top, top + tall, 8):
                        draw.line((x, y, x, min(y + 4, top + tall)), fill=rule if paired else accent)
            if index:
                y = top - (LABEL_ROW if "label" in panel else 0) - config["panel_gap"] // 2
                for x in range(0, width, 8):
                    draw.line((x, y, x + 4, y), fill=ink if "label" in panel else rule)
            if "label" in panel:
                labels = per_strip(panel, "label") if isinstance(panel["label"], list) else [panel["label"]]
                for words, left in zip(labels, place["lefts"]):
                    draw.text((left, top - LABEL_ROW / 2), words, font=font(17, 700), fill=ink, anchor="lm")

        for number, mark in enumerate(shot["marks"], 1):
            x0, y0, x1, y1 = mark_box(shot, plan["places"], mark)
            draw.rounded_rectangle((x0 - 2, y0 - 2, x1 + 2, y1 + 2), radius=5, outline=accent, width=2)
            badge(*badge_at(shot, plan["places"], mark), number)

        x, y, face = config["pad"], height - config["pad"] - LEGEND_ROW / 2 + 6, font(config["legend_px"], 600)
        for number, words in enumerate(shot["legend"], 1):
            badge(x + BADGE, y, number)
            draw.text((x + BADGE * 2 + 6, y), words, font=face, fill=ink, anchor="lm")
            x += BADGE * 2 + 6 + face.getlength(words) + 18
        if x - 18 > width - config["pad"]:
            sys.exit(f"{name}: the legend is {round(x - 18 - width + config['pad'])} px too long for one line")
        canvas.save(IMAGES / name, optimize=True)
        print(f"{name}: {width}x{height}, {(IMAGES / name).stat().st_size // 1024} KB, smallest text {text_px(config, shot):.1f} px")


def stamped(text: str) -> str:
    """The write-up with ?v=<first 10 of the file's sha256> on every image that is in public/post/."""
    def address(match: re.Match[str]) -> str:
        file = IMAGES / match[2]
        if not file.exists():
            return match[0]
        return f"{match[1]}{match[2]}?v={hashlib.sha256(file.read_bytes()).hexdigest()[:10]}"

    return re.sub(r"(https://[^\s/)]+/post/)([\w.-]+\.png)(\?v=[0-9a-f]*)?", address, text)


if __name__ == "__main__":
    if sys.argv[1:2] == ["cut"] and len(sys.argv) == 3:
        cut(Path(sys.argv[2]))
    elif sys.argv[1:] == ["stamp"]:
        POST.write_text(stamped(POST.read_text(encoding="utf-8")), encoding="utf-8")
    else:
        sys.exit(__doc__)
