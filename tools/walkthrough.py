"""Package the real, key-free Playwright captures for the repository."""

import argparse
from pathlib import Path

from PIL import Image, ImageOps


def main():
    parser = argparse.ArgumentParser(description="Publish recorded UI states as a short GIF")
    parser.add_argument("--source", type=Path, default=Path("artifacts/shots"))
    parser.add_argument("--out", type=Path, default=Path("docs/images"))
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    steps = ["setup", "double", "comparison"]
    screens = []
    for name in [*steps, "dark", "mobile", "review"]:
        with Image.open(args.source / f"{name}.png") as page:
            width = 780 if name == "mobile" else 1440
            preview = ImageOps.contain(page, (width, 5000), Image.Resampling.LANCZOS)
            if name in ("comparison", "dark", "mobile", "review"):
                preview.save(args.out / f"{name}.png", optimize=True)
            if name in steps:
                screens.append(ImageOps.contain(preview, (1100, 1150), Image.Resampling.LANCZOS))
    size = (max(frame.width for frame in screens), max(frame.height for frame in screens))
    frames = []
    for screen in screens:
        frame = Image.new("RGB", size, screen.getpixel((0, screen.height - 1)))
        frame.paste(screen, (0, 0))
        frames.append(frame.quantize(256, dither=Image.Dither.NONE))
    frames[0].save(
        args.out / "replay.gif",
        save_all=True,
        append_images=frames[1:],
        duration=[1800, 2900, 5200],
        loop=0,
        disposal=2,
    )


if __name__ == "__main__":
    main()
