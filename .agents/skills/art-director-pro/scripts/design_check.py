"""Check observable layout and asset properties from a design manifest."""
import argparse
import hashlib
import json
import math
import re
import sys
from itertools import combinations
from pathlib import Path


KEY_ROLES = {"text", "logo", "qr"}
ROLES = KEY_ROLES | {"photo", "decoration"}


def number(value, field, minimum=None, positive=False):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError(f"{field}: expected a finite number")
    if (positive and value <= 0) or (minimum is not None and value < minimum):
        raise ValueError(f"{field}: out of range")
    return value


def flag(element, field):
    value = element.get(field, False)
    if type(value) is not bool:
        raise ValueError(f"{element['id']}.{field}: expected a boolean")
    return value


def luminance(color):
    if not isinstance(color, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise ValueError("fg and bg must use #RRGGBB")
    rgb = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
    return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722)))


def digest(path):
    sha256 = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.digest()

def review(data, folder):
    if not isinstance(data, dict):
        raise ValueError("manifest must be an object")
    width, height, viewport, margin, min_text = [
        number(data.get(field), field, minimum=0, positive=field != "safe_margin")
        for field in ("width", "height", "viewport_width", "safe_margin", "min_text_px")
    ]
    if margin * 2 >= min(width, height):
        raise ValueError("safe_margin must leave an interior region")

    elements = data.get("elements")
    cuts = data.get("cuts", [])
    if not isinstance(elements, list) or not elements or not isinstance(cuts, list):
        raise ValueError("elements must be a nonempty array and cuts must be an array")
    for cut in cuts:
        if number(cut, "cut", positive=True) >= height:
            raise ValueError("cut must be inside the canvas")

    issues = []
    seen = set()
    key_boxes = []

    def report(level, code, element, detail):
        issues.append(dict(level=level, code=code, element=element, detail=detail))

    for element in elements:
        if not isinstance(element, dict):
            raise ValueError("each element must be an object")
        name, role, box = (element.get(field) for field in ("id", "role", "box"))
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise ValueError("each element must have a unique nonempty id")
        if not isinstance(role, str) or role not in ROLES:
            raise ValueError(f"{name}: invalid role")
        if not isinstance(box, list) or len(box) != 4:
            raise ValueError(f"{name}: box must contain x, y, width and height")
        seen.add(name)
        x, y, w, h = [number(v, f"{name}.box[{i}]", positive=i >= 2) for i, v in enumerate(box)]
        right, bottom = x + w, y + h
        bleed = flag(element, "allow_bleed")
        if bleed and role in KEY_ROLES:
            raise ValueError(f"{name}: allow_bleed is only for photo or decoration")
        if right <= 0 or bottom <= 0 or x >= width or y >= height:
            report("error", "OFF_CANVAS", name, "Element is entirely outside the canvas.")
        elif not bleed and (min(x, y) < 0 or right > width or bottom > height):
            report("error", "OUT_OF_BOUNDS", name, "Element crosses the canvas edge.")
        if role in KEY_ROLES:
            key_boxes.append((name, x, y, right, bottom))
            if min(x, y, width - right, height - bottom) < margin:
                report("warning", "SAFE_MARGIN", name, "Element enters the safe margin.")
            for cut in cuts:
                if y < cut < bottom:
                    report("error", "CUT_CROSSES_ELEMENT", name, f"Slice at y={cut} crosses the element.")

        if role == "text":
            size = number(element.get("font_px"), f"{name}.font_px", positive=True) * viewport / width
            bold = flag(element, "bold")
            if size < min_text:
                report("warning", "SMALL_TEXT", name, f"Preview size {size:.1f}px is below {min_text}px.")
            colors = [luminance(element[field]) for field in ("fg", "bg") if field in element]
            if len(colors) == 2:
                dark, light = sorted(colors)
                contrast = (light + 0.05) / (dark + 0.05)
                target = 3 if size >= (18.67 if bold else 24) else 4.5
                if contrast < target:
                    report("warning", "LOW_CONTRAST", name, f"Contrast {contrast:.2f}:1 is below {target}:1.")
            else:
                report("warning", "CONTRAST_UNCHECKED", name, "Inspect contrast on the rendered artwork.")

        if role == "logo":
            if "source_ratio" in element:
                ratio = number(element["source_ratio"], f"{name}.source_ratio", positive=True)
                if abs(w / h / ratio - 1) > 0.02:
                    report("error", "LOGO_RATIO", name, "Logo placement differs from the source ratio by over 2%.")
            else:
                report("warning", "LOGO_RATIO_UNCHECKED", name, "Source ratio was not supplied.")
        if role in {"photo", "logo"}:
            paths = [element.get(field) for field in ("source_file", "used_file")]
            if any(path is not None and (not isinstance(path, str) or not path.strip()) for path in paths):
                raise ValueError(f"{name}: asset paths must be nonempty strings")
            if all(paths):
                try:
                    source, used = [digest(folder / path) for path in paths]
                except (OSError, ValueError) as exc:
                    report("warning", "ASSET_UNREADABLE", name, str(exc))
                else:
                    if source != used:
                        report("error", "ASSET_CHANGED", name, "Placed file differs from the declared source.")
            else:
                report("warning", "ASSET_UNCHECKED", name, "Both source_file and used_file are required for comparison.")

    for (a, ax, ay, ar, ab), (b, bx, by, br, bb) in combinations(key_boxes, 2):
        if min(ar, br) > max(ax, bx) and min(ab, bb) > max(ay, by):
            report("warning", "OVERLAP", a, f"Bounds overlap {b}. Verify the rendered artwork.")
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--strict", action="store_true", help="Return status 1 for warnings as well.")
    args = parser.parse_args()
    try:
        data = json.loads(args.manifest.read_text(encoding="utf-8-sig"))
        issues = review(data, args.manifest.resolve().parent)
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        print(json.dumps({"status": "invalid_input", "detail": str(exc)}))
        return 2

    errors = sum(issue["level"] == "error" for issue in issues)
    warnings = len(issues) - errors
    failed = bool(errors or (args.strict and warnings))
    status = "failed" if failed else "review" if warnings else "passed"
    print(json.dumps(dict(status=status, errors=errors, warnings=warnings, issues=issues), indent=2))
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
