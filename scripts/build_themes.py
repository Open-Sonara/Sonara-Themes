"""Check, preview, release and export Sonara's official themes.

    python scripts/build_themes.py --check                       # validate every theme (format and contrast)
    python scripts/build_themes.py --preview midnight            # draw themes/midnight/preview.png (needs Pillow)
    python scripts/build_themes.py --release midnight            # freeze themes/midnight/theme.json as a release
    python scripts/build_themes.py --key PATH --export ../Sonara-Registry/official   # signed registry entries

A theme's source is ``themes/<name>/theme.json``; its images are files next to it (``"images": {"preview":
"preview.png"}``). Releasing freezes it as ``themes/<name>/releases/<version>/theme.json`` with each image replaced by
its address and SHA-256 checksum, the form Sonara installs. Releases are never changed afterwards.

The checks are Sonara's own (WCAG contrast): text on the background and surfaces at least 4.5:1, muted text 3:1,
text on the accent 4.5:1, the accent and focus ring against the background 3:1. Signing needs ``cryptography``.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
REPO = "https://github.com/Open-Sonara/Sonara-Themes"
RAW = "https://raw.githubusercontent.com/Open-Sonara/Sonara-Themes/main"
TOKENS = ("background", "surface", "surface_alt", "text", "text_muted", "accent", "accent_text", "border", "danger",
          "success", "warning", "focus")  # fmt: skip
CHECKS = (("text", "background", 4.5), ("text", "surface", 4.5), ("text", "surface_alt", 4.5),
          ("text_muted", "background", 3.0), ("accent_text", "accent", 4.5), ("accent", "background", 3.0),
          ("focus", "background", 3.0))  # fmt: skip
OPTIONAL_TOKENS = ("sidebar", "player", "panel", "glow", "waveform_played", "waveform_rest")
OPTIONAL_CHECKS = (("text", "sidebar", 4.5), ("text", "player", 4.5), ("text", "panel", 4.5),
                   ("waveform_played", "player", 3.0))  # fmt: skip
IMAGE_ROLES = {"preview", "background", "sidebar", "player", "panel", "login"}
COMPONENT_PARTS = {"seek_bar", "player_bar", "now_playing", "sidebar", "cards", "buttons", "track_rows", "headers",
                   "background", "typography", "effects", "icons"}  # fmt: skip
FONTS = {"system", "serif", "mono", "rounded"}
ID = re.compile(r"^[a-z0-9][a-z0-9-]*(\.[a-z0-9][a-z0-9-]*)+$")
HEX = re.compile(r"^#[0-9a-f]{6}$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")


def dump(data: Any) -> bytes:
    return (json.dumps(data, indent=2, ensure_ascii=False) + chr(10)).encode("utf-8")


def canonical(entry: dict[str, Any]) -> bytes:
    body = {k: v for k, v in entry.items() if k not in ("official", "official_signature")}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def luminance(color: str) -> float:
    value = int(color[1:], 16)

    def channel(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel((value >> 16) & 255) + 0.7152 * channel((value >> 8) & 255) + 0.0722 * channel(value & 255)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def problems_of(theme: dict[str, Any], where: str) -> list[str]:
    problems = []
    if not ID.fullmatch(str(theme.get("id", ""))):
        problems.append(f"{where}: id must be reverse-DNS, like io.github.open-sonara.midnight")
    if not SEMVER.fullmatch(str(theme.get("version", ""))):
        problems.append(f"{where}: version must look like 1.2.3")
    if theme.get("font", "system") not in FONTS:
        problems.append(f"{where}: font must be one of {', '.join(sorted(FONTS))}")
    if not 0 <= int(theme.get("radius", 10)) <= 24:
        problems.append(f"{where}: radius must be 0-24")
    modes = theme.get("modes") or {}
    if not modes or set(modes) - {"dark", "light"}:
        problems.append(f"{where}: modes must be dark and/or light")
    for mode, colors in modes.items():
        missing = set(TOKENS) - set(colors)
        if missing or set(colors) - set(TOKENS) - set(OPTIONAL_TOKENS):
            problems.append(f"{where}.{mode}: needs the tokens {', '.join(TOKENS)} (optional: {', '.join(OPTIONAL_TOKENS)})")
            continue
        bad = [t for t, c in colors.items() if not HEX.fullmatch(str(c))]
        if bad:
            problems.append(f"{where}.{mode}: lower-case #rrggbb colors ({', '.join(bad)})")
            continue
        checks = [*CHECKS, *((fg, bg, m) for fg, bg, m in OPTIONAL_CHECKS if fg in colors and bg in colors)]
        if "waveform_played" in colors and "player" not in colors:
            checks.append(("waveform_played", "background", 3.0))
        for fg, bg, minimum in checks:
            ratio = contrast(colors[fg], colors[bg])
            if ratio < minimum:
                problems.append(f"{where}.{mode}: {fg} on {bg} is {ratio}:1 (needs {minimum}:1)")
    unknown = set(theme.get("images") or {}) - IMAGE_ROLES
    if unknown:
        problems.append(f"{where}: images can be {', '.join(sorted(IMAGE_ROLES))} (not {', '.join(sorted(unknown))})")
    unknown = set(theme.get("components") or {}) - COMPONENT_PARTS
    if unknown:
        problems.append(f"{where}: unknown components {', '.join(sorted(unknown))} (Sonara checks the rest on install)")
    return problems


def themes() -> list[Path]:
    return sorted(p.parent for p in ROOT.glob("themes/*/theme.json"))


def preview(name: str) -> Path:
    from PIL import Image, ImageDraw

    folder = ROOT / "themes" / name
    theme = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    modes = list(theme["modes"].items())
    image = Image.new("RGB", (640, 360), "#000000")
    draw = ImageDraw.Draw(image)
    width = 640 // len(modes)
    radius = int(theme.get("radius", 10))
    for n, (_, c) in enumerate(modes):
        x = n * width
        draw.rectangle((x, 0, x + width, 360), fill=c["background"])
        draw.rounded_rectangle((x + 24, 32, x + width - 24, 220), radius=radius, fill=c["surface"], outline=c["border"])
        draw.rounded_rectangle((x + 44, 56, x + 120, 132), radius=max(2, radius // 2), fill=c["surface_alt"])
        draw.rectangle((x + 136, 64, x + width - 60, 76), fill=c["text"])
        draw.rectangle((x + 136, 92, x + width - 110, 100), fill=c["text_muted"])
        draw.rectangle((x + 136, 112, x + width - 140, 120), fill=c["text_muted"])
        draw.rounded_rectangle((x + 44, 160, x + 164, 196), radius=18, fill=c["accent"])
        draw.rectangle((x + 74, 175, x + 134, 181), fill=c["accent_text"])
        for i, token in enumerate(("success", "warning", "danger", "focus")):
            draw.ellipse((x + 44 + i * 40, 260, x + 72 + i * 40, 288), fill=c[token])
    target = folder / "preview.png"
    image.save(target, format="PNG", optimize=True)
    return target


def release(name: str) -> Path:
    folder = ROOT / "themes" / name
    theme = json.loads((folder / "theme.json").read_text(encoding="utf-8"))
    problems = problems_of(theme, f"themes/{name}")
    if problems:
        raise SystemExit("\n".join(problems))
    target = folder / "releases" / theme["version"] / "theme.json"
    if target.exists():
        raise SystemExit(f"{target.relative_to(ROOT)} exists; bump the version in theme.json first")
    images = {}
    for role, value in (theme.get("images") or {}).items():
        # "file.png", or {"file": "file.png", "fit": "top", "opacity": 0.8} for backgrounds
        spec = {"file": value} if isinstance(value, str) else dict(value)
        path = folder / spec.pop("file")
        if not path.is_file():
            raise SystemExit(f"themes/{name}: {path.name} is missing")
        images[role] = {"url": f"{RAW}/{path.relative_to(ROOT).as_posix()}",
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **spec}  # fmt: skip
    frozen = {**theme, "type": "theme"}
    if images:
        frozen["images"] = images
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(dump(frozen))
    return target


def load_key(path: Path | None) -> Any:
    if path is None:
        return None
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    key = serialization.load_pem_private_key(path.expanduser().read_bytes(), password=None)
    if not isinstance(key, Ed25519PrivateKey):
        raise SystemExit("not an Ed25519 private key")
    return key


def export(directory: Path, key: Any) -> list[Path]:
    """Signed registry entries (type theme) for Sonara-Registry's official/themes/."""
    written = []
    (directory / "themes").mkdir(parents=True, exist_ok=True)
    for folder in themes():
        paths = sorted(folder.glob("releases/*/theme.json"),
                       key=lambda p: tuple(int(x) for x in p.parent.name.split(".")), reverse=True)  # fmt: skip
        if not paths:
            continue
        latest = json.loads(paths[0].read_text(encoding="utf-8"))
        target = directory / "themes" / f"{latest['id']}.json"
        old = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
        kept = {(r["manifest_url"], r["manifest_sha256"]): r.get("manifest_signature") for r in old.get("releases", [])}
        releases = []
        for path in paths:
            raw = path.read_bytes()
            data = json.loads(raw)
            item = {"version": data["version"], "manifest_url": f"{RAW}/{path.relative_to(ROOT).as_posix()}",
                    "manifest_sha256": hashlib.sha256(raw).hexdigest(), "sonara_api_version": "1",
                    "minimum_sonara_version": data.get("minimum_sonara_version", "1.0.0")}  # fmt: skip
            signature = kept.get((item["manifest_url"], item["manifest_sha256"]))
            if signature is None and key is not None:
                signature = base64.b64encode(key.sign(raw)).decode()
            if signature is None:
                raise SystemExit(f"{path.relative_to(ROOT)} isn't signed yet: run again with --key")
            item["manifest_signature"] = signature
            releases.append(item)
        entry = {"type": "theme", "id": latest["id"], "name": latest["name"], "description": latest.get("description", ""),
                 "author": latest.get("author", ""), "license": latest.get("license", ""), "repository": REPO,
                 "documentation": f"{REPO}/tree/main/themes/{folder.name}",
                 "security_review": {"status": "reviewed", "reviewer": "Sonara maintainers"}, "releases": releases}  # fmt: skip
        if old and canonical(old) == canonical(entry) and old.get("official_signature"):
            entry["official_signature"] = old["official_signature"]
        elif key is not None:
            entry["official_signature"] = base64.b64encode(key.sign(canonical(entry))).decode()
        else:
            raise SystemExit(f"{latest['id']} changed: run again with --key to sign its registry entry")
        if not target.exists() or target.read_bytes() != dump(entry):
            target.write_bytes(dump(entry))
            written.append(target)
    return written


def check() -> list[str]:
    problems = []
    for folder in themes():
        problems += problems_of(
            json.loads((folder / "theme.json").read_text(encoding="utf-8")), str(folder.relative_to(ROOT))
        )
        for path in folder.glob("releases/*/theme.json"):
            data = json.loads(path.read_text(encoding="utf-8"))
            where = str(path.relative_to(ROOT))
            problems += problems_of(data, where)
            if data.get("version") != path.parent.name:
                problems.append(f"{where}: version {data.get('version')} doesn't match its folder")
            for role, image in (data.get("images") or {}).items():
                local = ROOT / image["url"].removeprefix(RAW + "/")
                if not local.is_file() or hashlib.sha256(local.read_bytes()).hexdigest() != image["sha256"]:
                    problems.append(f"{where}: the {role} image changed after the release; release a new version")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sonara's official themes.")
    parser.add_argument("--check", action="store_true", help="validate every theme")
    parser.add_argument("--preview", metavar="NAME", help="draw themes/NAME/preview.png")
    parser.add_argument("--release", metavar="NAME", help="freeze themes/NAME/theme.json as a release")
    parser.add_argument("--key", type=Path, help="Ed25519 private key (PEM) for signing")
    parser.add_argument("--export", type=Path, metavar="DIR", help="write signed registry entries to DIR/themes")
    args = parser.parse_args(argv)
    if args.preview:
        print(f"wrote {preview(args.preview).relative_to(ROOT)}")
    if args.release:
        print(f"wrote {release(args.release).relative_to(ROOT)}")
    if args.export:
        for path in export(args.export, load_key(args.key)):
            print(f"wrote {path}")
    problems = check()
    for problem in problems:
        print(problem, file=sys.stderr)
    if args.check or not (args.preview or args.release or args.export):
        print(f"{len(themes())} themes, {len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
