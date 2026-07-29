#!/usr/bin/env python3
"""Register standalone imagegen outputs as auditable semantic PPT assets."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any


SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
VALID_SOURCE_TYPES = {"imagegen_asset", "api_generated_asset", "provided_asset"}
FORBIDDEN_PATH_PARTS = {"reference", "reference_crops"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True, help="JSON file with an `assets` list.")
    parser.add_argument("--manifest-out", required=True, help="Manifest JSON to create or extend.")
    parser.add_argument("--replace", action="store_true", help="Replace existing records with the same semantic id.")
    return parser.parse_args()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_path(base: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else (base / path).resolve()


def ensure_generated_path(path: Path, field: str) -> None:
    lowered = {part.lower() for part in path.parts}
    if lowered & FORBIDDEN_PATH_PARTS:
        raise SystemExit(f"{field} must not point into reference/reference_crops: {path}")


def read_spec(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("assets") if isinstance(data, dict) else data
    if not isinstance(items, list) or not items:
        raise SystemExit("spec must contain a non-empty `assets` list")
    if not all(isinstance(item, dict) for item in items):
        raise SystemExit("every asset spec must be an object")
    return items


def relative_to_manifest(path: Path, manifest: Path) -> str:
    try:
        return str(path.relative_to(manifest.parent.resolve()))
    except ValueError:
        return str(path)


def normalize_record(item: dict[str, Any], spec_path: Path, manifest_path: Path) -> dict[str, Any]:
    sid = str(item.get("semantic_unit_id") or "")
    if not SAFE_ID.fullmatch(sid):
        raise SystemExit(f"invalid semantic_unit_id: {sid!r}")

    source_type = item.get("source_type")
    if source_type not in VALID_SOURCE_TYPES:
        raise SystemExit(f"{sid}: source_type must be one of {sorted(VALID_SOURCE_TYPES)}")

    generated_value = item.get("generated_output")
    asset_value = item.get("asset_path") or generated_value
    if not generated_value or not asset_value:
        raise SystemExit(f"{sid}: generated_output and asset_path are required")

    generated = resolve_path(spec_path.parent, str(generated_value))
    asset = resolve_path(spec_path.parent, str(asset_value))
    ensure_generated_path(generated, "generated_output")
    ensure_generated_path(asset, "asset_path")
    if not generated.is_file():
        raise SystemExit(f"{sid}: generated output missing: {generated}")
    if not asset.is_file():
        raise SystemExit(f"{sid}: final asset missing: {asset}")

    prompt_id = item.get("prompt_id")
    if source_type == "imagegen_asset" and not prompt_id:
        raise SystemExit(f"{sid}: prompt_id is required for imagegen_asset")

    record = dict(item)
    record.update(
        {
            "semantic_unit_id": sid,
            "source_type": source_type,
            "semantic_unit_count": 1,
            "generation_mode": item.get("generation_mode") or "standalone",
            "generated_output": relative_to_manifest(generated, manifest_path),
            "generated_output_sha256": sha256(generated),
            "asset_path": relative_to_manifest(asset, manifest_path),
            "asset_sha256": sha256(asset),
            "qa_status": item.get("qa_status") or "PENDING",
        }
    )
    return record


def atomic_write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def main() -> None:
    args = parse_args()
    spec_path = Path(args.spec).resolve()
    manifest_path = Path(args.manifest_out).resolve()
    records = [normalize_record(item, spec_path, manifest_path) for item in read_spec(spec_path)]

    existing: list[dict[str, Any]] = []
    if manifest_path.exists():
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        if not isinstance(loaded, list):
            raise SystemExit("existing manifest must be a JSON list")
        existing = loaded

    by_id = {str(item.get("semantic_unit_id")): item for item in existing}
    for record in records:
        sid = record["semantic_unit_id"]
        if sid in by_id and not args.replace:
            raise SystemExit(f"manifest already contains {sid}; pass --replace to update it")
        by_id[sid] = record

    ordered_ids = [str(item.get("semantic_unit_id")) for item in existing]
    ordered_ids.extend(record["semantic_unit_id"] for record in records if record["semantic_unit_id"] not in ordered_ids)
    merged = [by_id[sid] for sid in ordered_ids]
    atomic_write_json(manifest_path, merged)
    print(json.dumps({"manifest": str(manifest_path), "registered": len(records)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
