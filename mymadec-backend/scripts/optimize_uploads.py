"""Shrink the pictures already uploaded (new uploads are shrunk on arrival).

    python -m scripts.optimize_uploads           # only reports
    python -m scripts.optimize_uploads --apply   # rewrites the files

Back up the uploads folder before using --apply.
"""
import sys
from pathlib import Path

from app.core.config import settings
from app.services.storage import MAX_BANNER_SIDE, MAX_SIDE, shrink_image


def main(apply: bool) -> None:
    changed = saved = 0
    for path in Path(settings.UPLOAD_DIR).rglob("*"):
        if path.suffix.lower() not in {".jpg", ".jpeg", ".png", ".webp"}:
            continue
        before = path.read_bytes()
        after = shrink_image(before, MAX_BANNER_SIDE if path.parent.name == "banners" else MAX_SIDE)
        if after is before:
            continue
        changed += 1
        saved += len(before) - len(after)
        print(f"{path}: {len(before) // 1024} KB -> {len(after) // 1024} KB")
        if apply:
            path.write_bytes(after)
    verb = "shrunk" if apply else "would be shrunk"
    print(f"{changed} picture(s) {verb}, {saved // 1024} KB saved")


if __name__ == "__main__":
    main("--apply" in sys.argv[1:])
