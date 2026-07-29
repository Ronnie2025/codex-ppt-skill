#!/usr/bin/env python3
"""Preflight semantic visual-replica inventory, manifest, and anchors."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path
from typing import Any


ALLOWED_CLASSES = {
    "text",
    "layout_native",
    "line_native",
    "connector_native",
    "imagegen_asset",
    "api_generated_asset",
    "provided_asset",
    "unresolved",
}
SEMANTIC_CLASSES = {"imagegen_asset", "api_generated_asset", "provided_asset"}
ALLOWED_SOURCE_TYPES = {"imagegen_asset", "api_generated_asset", "provided_asset"}
FORBIDDEN_SOURCE_TYPES = {"raw_crop", "reference_crop", "screenshot_crop", "placeholder", "prompt_only_asset"}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
FORBIDDEN_PROVENANCE_DIRS = {"reference", "reference_crops"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", required=True, help="visual_inventory.json path.")
    parser.add_argument("--manifest", help="asset_manifest.json path.")
    parser.add_argument("--anchors", help="asset_anchors.json path.")
    parser.add_argument("--generation-records", help="generation_records.jsonl path.")
    parser.add_argument("--stage", choices=["plan", "build"], default="build", help="Validation strictness.")
    parser.add_argument(
        "--profile",
        choices=["standard", "full-imagegen"],
        default="standard",
        help="standard validates the general workflow; full-imagegen enforces strict imagegen provenance.",
    )
    parser.add_argument("--require-anchors", action="store_true", help="Require every semantic placement to have an anchor.")
    parser.add_argument("--out", help="Optional JSON report path.")
    return parser.parse_args()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def as_items(inventory: dict[str, Any]) -> list[dict[str, Any]]:
    if isinstance(inventory.get("slides"), list):
        items: list[dict[str, Any]] = []
        for idx, slide in enumerate(inventory["slides"], start=1):
            if not isinstance(slide, dict):
                continue
            slide_no = slide.get("slide", idx)
            for item in slide.get("items", []):
                if isinstance(item, dict):
                    item = dict(item)
                    item.setdefault("slide", slide_no)
                    items.append(item)
        return items
    return [item for item in inventory.get("items", []) if isinstance(item, dict)]


def read_optional_list(path_value: str | None) -> list[dict[str, Any]] | None:
    if not path_value:
        return None
    data = read_json(Path(path_value))
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("items"), list):
        return [item for item in data["items"] if isinstance(item, dict)]
    if isinstance(data, dict) and isinstance(data.get("anchors"), list):
        return [item for item in data["anchors"] if isinstance(item, dict)]
    return []


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SystemExit(f"{path}:{line_no}: invalid JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise SystemExit(f"{path}:{line_no}: generation record must be an object")
        rows.append(value)
    return rows


def valid_bbox(value: Any, allow_zero_axis: bool = False) -> bool:
    if not (
        isinstance(value, list)
        and len(value) == 4
        and all(isinstance(v, (int, float)) for v in value)
    ):
        return False
    if allow_zero_axis:
        return value[2] >= 0 and value[3] >= 0 and (value[2] > 0 or value[3] > 0)
    return value[2] > 0 and value[3] > 0


def rel_path(base: Path, value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else base / path


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def has_openai_imagegen_content_credentials(path: Path) -> bool:
    data = path.read_bytes().lower()
    return (
        b"c2pa" in data
        and b"trainedalgorithmicmedia" in data
        and (b"openai media service api" in data or b"gpt-imageg" in data)
    )


def generated_output_value(item: dict[str, Any]) -> Any:
    return item.get("generated_output") or item.get("generated_grid")


def has_forbidden_provenance_dir(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parts = [part.lower() for part in value.replace("\\", "/").split("/") if part]
    return any(part in FORBIDDEN_PROVENANCE_DIRS for part in parts)


def validate_declared_hash(
    *,
    label: str,
    declared: Any,
    path: Path | None,
    errors: list[str],
) -> None:
    if not isinstance(declared, str) or not SHA256_RE.fullmatch(declared):
        errors.append(f"{label} missing valid SHA-256")
        return
    if path is not None and path.exists() and path.is_file():
        actual = sha256_file(path)
        if actual.lower() != declared.lower():
            errors.append(f"{label} SHA-256 mismatch")


def main() -> None:
    args = parse_args()
    inventory_path = Path(args.inventory)
    inventory = read_json(inventory_path)
    base_dir = inventory_path.parent
    errors: list[str] = []
    warnings: list[str] = []
    generation_records: list[dict[str, Any]] = []
    generation_by_prompt: dict[str, dict[str, Any]] = {}
    generation_base = base_dir
    if args.generation_records:
        generation_path = Path(args.generation_records)
        if not generation_path.is_file():
            errors.append(f"generation records file missing: {generation_path}")
        else:
            generation_records = read_jsonl(generation_path)
            generation_base = generation_path.parent
            for idx, record in enumerate(generation_records):
                prompt_id = record.get("prompt_id")
                if not isinstance(prompt_id, str) or not prompt_id.strip():
                    errors.append(f"generation record {idx} missing prompt_id")
                    continue
                if prompt_id in generation_by_prompt:
                    errors.append(f"duplicate generation record prompt_id: {prompt_id}")
                generation_by_prompt[prompt_id] = record
    elif args.profile == "full-imagegen":
        errors.append("generation records are required in full-imagegen profile")

    slide_size = inventory.get("slide_size_px") or inventory.get("canvas_px")
    if not (
        isinstance(slide_size, list)
        and len(slide_size) == 2
        and all(isinstance(v, (int, float)) and v > 0 for v in slide_size)
    ):
        errors.append("inventory missing valid slide_size_px")
        slide_size = [1, 1]

    items = as_items(inventory)
    seen_ids: set[str] = set()
    semantic_ids: list[str] = []
    for idx, item in enumerate(items):
        item_id = item.get("id")
        if not item_id:
            errors.append(f"inventory item {idx} missing id")
            continue
        if item_id in seen_ids:
            errors.append(f"duplicate inventory item id: {item_id}")
        seen_ids.add(str(item_id))

        cls = item.get("class") or item.get("type")
        if cls not in ALLOWED_CLASSES:
            errors.append(f"{item_id} has invalid class: {cls}")
        if cls == "unresolved" and args.stage == "build":
            errors.append(f"{item_id} is unresolved during build stage")
        bbox = item.get("bbox_px") or item.get("bbox")
        if not valid_bbox(bbox, allow_zero_axis=cls in {"line_native", "connector_native"}):
            errors.append(f"{item_id} missing valid bbox_px")
        elif slide_size != [1, 1]:
            x, y, w, h = bbox
            if x < -2 or y < -2 or x + w > float(slide_size[0]) + 2 or y + h > float(slide_size[1]) + 2:
                warnings.append(f"{item_id} bbox extends outside slide bounds")
        if cls in SEMANTIC_CLASSES:
            semantic_ids.append(str(item_id))
            if item.get("semantic_unit_count") not in {None, 1}:
                errors.append(f"{item_id} semantic_unit_count must be 1")
            if args.profile == "full-imagegen" and cls != "imagegen_asset":
                errors.append(f"{item_id} must use class imagegen_asset in full-imagegen profile")

    manifest_items = read_optional_list(args.manifest)
    manifest_by_id: dict[str, dict[str, Any]] = {}
    if manifest_items is None:
        if args.stage == "build" and semantic_ids:
            errors.append("manifest is required for build stage")
    else:
        manifest_base = Path(args.manifest).parent if args.manifest else base_dir
        for idx, item in enumerate(manifest_items):
            sid = item.get("semantic_unit_id")
            if not sid:
                errors.append(f"manifest item {idx} missing semantic_unit_id")
                continue
            if sid in manifest_by_id:
                errors.append(f"duplicate manifest semantic_unit_id: {sid}")
            manifest_by_id[str(sid)] = item
            source_type = item.get("source_type")
            if source_type in FORBIDDEN_SOURCE_TYPES:
                errors.append(f"manifest item {sid} uses forbidden source_type: {source_type}")
            if source_type not in ALLOWED_SOURCE_TYPES:
                errors.append(f"manifest item {sid} has invalid source_type: {source_type}")
            if item.get("semantic_unit_count") != 1:
                errors.append(f"manifest item {sid} semantic_unit_count must be 1")
            asset_path = item.get("asset_path")
            resolved_asset: Path | None = None
            if args.stage == "build":
                if not asset_path:
                    errors.append(f"manifest item {sid} missing asset_path")
                else:
                    resolved_asset = rel_path(manifest_base, str(asset_path))
                    if not resolved_asset.is_file():
                        errors.append(f"manifest item {sid} asset file missing: {asset_path}")

            if args.profile == "full-imagegen":
                if source_type != "imagegen_asset":
                    errors.append(f"manifest item {sid} must use source_type imagegen_asset in full-imagegen profile")
                if item.get("qa_status") != "PASS":
                    errors.append(f"manifest item {sid} qa_status must be PASS in full-imagegen profile")
                prompt_id = item.get("prompt_id")
                if not isinstance(prompt_id, str) or not prompt_id.strip():
                    errors.append(f"manifest item {sid} missing prompt_id in full-imagegen profile")
                else:
                    record = generation_by_prompt.get(prompt_id)
                    if record is None:
                        errors.append(f"manifest item {sid} missing generation record for prompt_id {prompt_id}")
                    else:
                        if record.get("tool") != "image_gen.imagegen":
                            errors.append(f"generation record {prompt_id} must use tool image_gen.imagegen")
                        unit_ids = record.get("semantic_unit_ids")
                        if not isinstance(unit_ids, list) or str(sid) not in {str(value) for value in unit_ids}:
                            errors.append(f"generation record {prompt_id} does not include semantic unit {sid}")
                        if record.get("qa_status") != "PASS":
                            errors.append(f"generation record {prompt_id} qa_status must be PASS")
                        record_hash = record.get("output_sha256")
                        manifest_hash = item.get("generated_output_sha256")
                        if not isinstance(record_hash, str) or not SHA256_RE.fullmatch(record_hash):
                            errors.append(f"generation record {prompt_id} missing valid output_sha256")
                        elif isinstance(manifest_hash, str) and record_hash.lower() != manifest_hash.lower():
                            errors.append(f"generation record {prompt_id} output_sha256 does not match manifest")
                        record_output = record.get("output_path")
                        if not isinstance(record_output, str) or not record_output.strip():
                            errors.append(f"generation record {prompt_id} missing output_path")
                        elif args.stage == "build":
                            resolved_record_output = rel_path(generation_base, record_output)
                            if not resolved_record_output.is_file():
                                errors.append(f"generation record {prompt_id} output file missing: {record_output}")
                            elif isinstance(record_hash, str) and SHA256_RE.fullmatch(record_hash):
                                if sha256_file(resolved_record_output) != record_hash.lower():
                                    errors.append(f"generation record {prompt_id} output_sha256 mismatch")

                generated_output = generated_output_value(item)
                resolved_generated: Path | None = None
                if not isinstance(generated_output, str) or not generated_output.strip():
                    errors.append(f"manifest item {sid} missing generated output in full-imagegen profile")
                else:
                    resolved_generated = rel_path(manifest_base, generated_output)
                    if args.stage == "build" and not resolved_generated.is_file():
                        errors.append(f"manifest item {sid} generated output file missing: {generated_output}")
                    elif (
                        args.stage == "build"
                        and not has_openai_imagegen_content_credentials(resolved_generated)
                    ):
                        errors.append(
                            f"manifest item {sid} generated output missing OpenAI imagegen C2PA markers"
                        )

                if has_forbidden_provenance_dir(asset_path):
                    errors.append(f"manifest item {sid} asset_path uses forbidden reference/reference_crops directory")
                if has_forbidden_provenance_dir(generated_output):
                    errors.append(f"manifest item {sid} generated output uses forbidden reference/reference_crops directory")

                validate_declared_hash(
                    label=f"manifest item {sid} asset_sha256",
                    declared=item.get("asset_sha256"),
                    path=resolved_asset if args.stage == "build" else None,
                    errors=errors,
                )
                validate_declared_hash(
                    label=f"manifest item {sid} generated_output_sha256",
                    declared=item.get("generated_output_sha256"),
                    path=resolved_generated if args.stage == "build" else None,
                    errors=errors,
                )

    if manifest_items is not None:
        for sid in semantic_ids:
            if sid not in manifest_by_id:
                errors.append(f"semantic inventory item missing manifest entry: {sid}")
        if args.profile == "full-imagegen":
            for sid in manifest_by_id:
                if sid not in semantic_ids:
                    errors.append(f"manifest entry missing semantic inventory item: {sid}")

    anchors = read_optional_list(args.anchors)
    anchor_ids: set[str] = set()
    if anchors is not None:
        for idx, anchor in enumerate(anchors):
            sid = anchor.get("semantic_unit_id") or anchor.get("id")
            if not sid:
                errors.append(f"anchor {idx} missing semantic_unit_id")
                continue
            anchor_ids.add(str(sid))
            bbox = anchor.get("target_bbox_px") or anchor.get("bbox_px") or anchor.get("bbox")
            if not valid_bbox(bbox):
                errors.append(f"anchor {sid} missing valid target bbox")
            if anchor.get("placement_rule") and "stretch" in str(anchor.get("placement_rule")).lower() and "no one-axis" not in str(anchor.get("placement_rule")).lower():
                errors.append(f"anchor {sid} placement_rule appears to allow image stretch")
    elif args.require_anchors:
        errors.append("anchors file is required")

    if args.require_anchors and anchors is not None:
        for sid in semantic_ids:
            if sid not in anchor_ids:
                errors.append(f"semantic inventory item missing anchor: {sid}")

    report = {
        "status": "FAIL" if errors else "PASS",
        "stage": args.stage,
        "profile": args.profile,
        "inventory_items": len(items),
        "semantic_items": len(semantic_ids),
        "manifest_entries": len(manifest_items) if manifest_items is not None else None,
        "anchor_entries": len(anchors) if anchors is not None else None,
        "generation_record_entries": len(generation_records) if args.generation_records else None,
        "errors": errors,
        "warnings": warnings,
    }
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
