"""Cut the demo film's Sentry pictures from the full-size captures, as video/cuts.json describes.

    python3 video/cuts.py <captures-dir>    # writes video/assets/<name>.png

The captures are not in the repository: some show the name of the machine the evaluation ran on. Needs Pillow.
"""

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def exposed(cuts: dict[str, Any], keep_out: dict[str, list[list[int]]]) -> list[str]:
    """Cuts that would show a row on the keep-out list."""
    return [
        name
        for name, cut in cuts.items()
        if any(a < end and start < b for a, b in cut["y"] for start, end in keep_out.get(cut["from"], []))
    ]


def main(captures: Path) -> None:
    from PIL import Image, ImageDraw

    config = json.loads((ROOT / "video" / "cuts.json").read_text(encoding="utf-8"))
    keep_out = json.loads((ROOT / "design" / "post-shots.json").read_text(encoding="utf-8"))["keep_out"]
    if bad := exposed(config["cuts"], keep_out):
        sys.exit(f"these cuts show the host name: {', '.join(bad)}")
    rule = json.loads((ROOT / "design" / "tokens.json").read_text(encoding="utf-8"))["color"]["light"]["text"]
    k, gap = config["smooth"], config["gap"]
    for name, cut in config["cuts"].items():
        source = Image.open(captures / cut["from"]).convert("RGB")
        x0, x1 = cut["x"]
        height = sum(b - a for a, b in cut["y"]) + gap * (len(cut["y"]) - 1)
        canvas = Image.new("RGB", ((x1 - x0) * k, height * k), "white")
        draw, top = ImageDraw.Draw(canvas), 0
        for a, b in cut["y"]:
            if top:
                y = (top + gap // 2) * k
                for x in range(0, canvas.width, 8 * k):
                    draw.line((x, y, x + 4 * k, y), fill=rule, width=k)
                top += gap
            canvas.paste(source.crop((x0, a, x1, b)).resize(((x1 - x0) * k, (b - a) * k), Image.LANCZOS), (0, top * k))
            top += b - a
        file = ROOT / "video" / "assets" / f"{name}.png"
        canvas.save(file, optimize=True)
        print(f"{name}: {x1 - x0}x{height}, {file.stat().st_size // 1024} KB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
