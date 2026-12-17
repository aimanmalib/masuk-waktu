"""Turn the home-page demo frames from scripts/readme_media.mjs into the README GIF.

    python3 scripts/frames_to_gif.py <frames-dir> <out.gif> [width]

Needs Pillow. Each frame is named by its capture time in milliseconds; a frame shows until the next one was taken,
and the last is held so the closing state can be read.
"""

import sys
from pathlib import Path

from PIL import Image

HOLD_LAST_MS = 2500
COLOURS = 96


def main(frames_dir: str, out: str, width: int = 960) -> None:
    files = sorted(Path(frames_dir).glob("*.png"))
    if not files:
        sys.exit(f"no frames in {frames_dir}")
    frames = []
    for f in files:
        im = Image.open(f).convert("RGB")
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        frames.append(im.quantize(colors=COLOURS, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    times = [int(f.stem) for f in files]
    durations = [b - a for a, b in zip(times, times[1:])] + [HOLD_LAST_MS]
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
    print(f"{out}: {len(frames)} frames, {Path(out).stat().st_size // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], *(int(a) for a in sys.argv[3:4]))
