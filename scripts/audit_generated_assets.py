#!/usr/bin/env python3
"""Audit final semantic PNG assets for transparency, clipping, and chroma spill."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from PIL import Image


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, help="asset_manifest.json path.")
    parser.add_argument("--out", help="Optional JSON report path.")
    parser.add_argument("--edge-margin-px", type=int, default=1, help="Transparent margin required around visible pixels.")
    parser.add_argument("--max-chroma-spill-pct", type=float, default=0.15, help="Maximum suspicious chroma pixels as percent of visible pixels.")
    parser.add_argument("--allow-opaque", action="store_true", help="Allow final PNG files without any transparent pixels.")
    return parser.parse_args()


def resolve_asset(manifest: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (manifest.parent / path).resolve()


def pixels(image: Image.Image):
    getter = getattr(image, "get_flattened_data", None)
    return getter() if getter else image.getdata()


def inspect_asset(path: Path, edge_margin: int) -> dict[str, Any]:
    with Image.open(path) as source:
        image = source.convert("RGBA")
    width, height = image.size
    alpha = image.getchannel("A")
    bbox = alpha.getbbox()
    alpha_values = list(pixels(alpha))
    visible_count = sum(1 for value in alpha_values if value > 8)
    transparent_count = sum(1 for value in alpha_values if value == 0)
    touches_edge = False
    if bbox:
        left, top, right, bottom = bbox
        touches_edge = (
            left <= edge_margin
            or top <= edge_margin
            or right >= width - edge_margin
            or bottom >= height - edge_margin
        )

    suspicious_green = 0
    suspicious_magenta = 0
    for red, green, blue, opacity in pixels(image):
        if opacity <= 8:
            continue
        if green >= 150 and red <= 145 and blue <= 145 and green - max(red, blue) >= 55:
            suspicious_green += 1
        if red >= 175 and blue >= 175 and green <= 130 and min(red, blue) - green >= 45:
            suspicious_magenta += 1
    spill_count = suspicious_green + suspicious_magenta
    spill_pct = 100.0 * spill_count / max(visible_count, 1)

    return {
        "path": str(path),
        "size": [width, height],
        "mode": "RGBA",
        "alpha_bbox": list(bbox) if bbox else None,
        "visible_pixels": visible_count,
        "transparent_pixels": transparent_count,
        "touches_edge": touches_edge,
        "green_spill_pixels": suspicious_green,
        "magenta_spill_pixels": suspicious_magenta,
        "chroma_spill_pct": round(spill_pct, 6),
    }


def main() -> None:
    args = parse_args()
    manifest_path = Path(args.manifest).resolve()
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, list):
        raise SystemExit("manifest must be a JSON list")

    rows = []
    errors = []
    for index, item in enumerate(manifest):
        sid = item.get("semantic_unit_id") or f"item-{index}"
        asset_value = item.get("asset_path")
        if not asset_value:
            errors.append(f"{sid}: missing asset_path")
            continue
        asset_path = resolve_asset(manifest_path, str(asset_value))
        if not asset_path.is_file():
            errors.append(f"{sid}: asset missing: {asset_path}")
            continue
        if asset_path.suffix.lower() != ".png":
            errors.append(f"{sid}: final semantic asset must be PNG")
            continue
        row = {"semantic_unit_id": sid, **inspect_asset(asset_path, args.edge_margin_px)}
        rows.append(row)
        if row["visible_pixels"] == 0:
            errors.append(f"{sid}: asset is fully transparent")
        if not args.allow_opaque and row["transparent_pixels"] == 0:
            errors.append(f"{sid}: asset has no transparent pixels")
        if row["touches_edge"]:
            errors.append(f"{sid}: visible alpha touches the extraction edge")
        if row["chroma_spill_pct"] > args.max_chroma_spill_pct:
            errors.append(
                f"{sid}: chroma spill {row['chroma_spill_pct']:.4f}% exceeds {args.max_chroma_spill_pct:.4f}%"
            )

    report = {
        "status": "FAIL" if errors else "PASS",
        "manifest": str(manifest_path),
        "asset_count": len(rows),
        "errors": errors,
        "assets": rows,
    }
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], "asset_count": len(rows), "errors": errors}, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
