#!/usr/bin/env python3
"""Validate a semantic editable PPTX reconstruction."""

from __future__ import annotations

import argparse
import hashlib
import json
import posixpath
import re
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image


ALLOWED_SOURCE_TYPES = {"imagegen_asset", "api_generated_asset", "provided_asset"}
FORBIDDEN_SOURCE_TYPES = {"raw_crop", "reference_crop", "screenshot_crop", "placeholder", "prompt_only_asset"}
SEMANTIC_CLASSES = {"imagegen_asset", "api_generated_asset", "provided_asset"}
SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
FORBIDDEN_PROVENANCE_DIRS = {"reference", "reference_crops"}
PML_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
DML_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
OFFICE_REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pptx", required=True, help="PPTX to validate.")
    parser.add_argument("--reference", action="append", default=[], help="Reference image to hash-check. Repeat per slide.")
    parser.add_argument("--manifest", help="asset_manifest.json path.")
    parser.add_argument("--inventory", help="visual_inventory.json path.")
    parser.add_argument("--generation-records", help="generation_records.jsonl path.")
    parser.add_argument(
        "--forbidden-media-dir",
        action="append",
        default=[],
        help="Directory of reference/context images that must not reappear as final media. Repeat as needed.",
    )
    parser.add_argument(
        "--forbidden-media-dhash-distance",
        type=int,
        default=2,
        help="Reject media whose 64-bit perceptual dHash is this close to a forbidden image.",
    )
    parser.add_argument("--build-report", help="Optional build_report.json with text fitting and layout QA facts.")
    parser.add_argument("--out", required=True, help="Markdown validation report path.")
    parser.add_argument("--full-slide-size", default="", help="Optional WxH full-slide media size to reject, e.g. 1672x941.")
    parser.add_argument("--near-full-slide-ratio", type=float, default=0.85, help="Flag media covering at least this share of full-slide area.")
    parser.add_argument(
        "--profile",
        choices=["standard", "full-imagegen"],
        default="standard",
        help="standard produces draft-level evidence; full-imagegen enforces strict asset provenance.",
    )
    parser.add_argument("--max-zip-members", type=int, default=10000, help="Abort on unusually large PPTX member counts.")
    parser.add_argument(
        "--max-uncompressed-mb",
        type=float,
        default=512.0,
        help="Abort when total uncompressed PPTX size exceeds this limit.",
    )
    parser.add_argument(
        "--max-media-mb",
        type=float,
        default=64.0,
        help="Abort when an embedded or forbidden comparison asset exceeds this size.",
    )
    parser.add_argument(
        "--max-image-pixels",
        type=int,
        default=50000000,
        help="Reject embedded images above this decoded pixel count.",
    )
    return parser.parse_args()


def parse_size(value: str) -> tuple[int, int] | None:
    if not value:
        return None
    match = re.fullmatch(r"(\d+)x(\d+)", value)
    if not match:
        raise SystemExit("--full-slide-size must be WxH")
    return int(match.group(1)), int(match.group(2))


def count_slide_objects(zf: ZipFile) -> list[dict]:
    slides = sorted(
        [n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
        key=lambda n: int(re.search(r"slide(\d+)", n).group(1)),
    )
    rows = []
    for slide_name in slides:
        xml = zf.read(slide_name).decode("utf-8", errors="ignore")
        rows.append({
            "slide_xml": slide_name,
            "picture_objects": xml.count("<p:pic>"),
            "shape_objects": xml.count("<p:sp>"),
            "text_runs": xml.count("<a:t>"),
        })
    return rows


def picture_placements(zf: ZipFile) -> list[dict]:
    presentation = ET.fromstring(zf.read("ppt/presentation.xml"))
    slide_size = presentation.find(f"{{{PML_NS}}}sldSz")
    if slide_size is None:
        return []
    slide_cx = int(slide_size.attrib.get("cx", "0"))
    slide_cy = int(slide_size.attrib.get("cy", "0"))
    if slide_cx <= 0 or slide_cy <= 0:
        return []

    slides = sorted(
        [name for name in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)],
        key=lambda name: int(re.search(r"slide(\d+)", name).group(1)),
    )
    placements = []
    for slide_name in slides:
        rels_name = (
            f"{posixpath.dirname(slide_name)}/_rels/"
            f"{posixpath.basename(slide_name)}.rels"
        )
        relationships = {}
        if rels_name in zf.namelist():
            rels_root = ET.fromstring(zf.read(rels_name))
            for rel in rels_root.findall(f"{{{PACKAGE_REL_NS}}}Relationship"):
                rel_id = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if rel_id and target:
                    relationships[rel_id] = posixpath.normpath(
                        posixpath.join(posixpath.dirname(slide_name), target)
                    )

        slide_root = ET.fromstring(zf.read(slide_name))
        for pic in slide_root.findall(f".//{{{PML_NS}}}pic"):
            blip = pic.find(f".//{{{DML_NS}}}blip")
            ext = pic.find(f".//{{{PML_NS}}}spPr/{{{DML_NS}}}xfrm/{{{DML_NS}}}ext")
            if ext is None:
                ext = pic.find(f".//{{{DML_NS}}}xfrm/{{{DML_NS}}}ext")
            if ext is None:
                continue
            cx = int(ext.attrib.get("cx", "0"))
            cy = int(ext.attrib.get("cy", "0"))
            rel_id = blip.attrib.get(f"{{{OFFICE_REL_NS}}}embed") if blip is not None else None
            coverage = (cx * cy) / (slide_cx * slide_cy) if cx > 0 and cy > 0 else 0.0
            placements.append({
                "slide_xml": slide_name,
                "relationship_id": rel_id,
                "media_name": relationships.get(rel_id),
                "extent_emu": [cx, cy],
                "slide_extent_emu": [slide_cx, slide_cy],
                "coverage_ratio": coverage,
            })
    return placements


def inventory_items(inventory: object) -> list[dict]:
    if not isinstance(inventory, dict):
        return []
    if isinstance(inventory.get("slides"), list):
        items = []
        for slide in inventory["slides"]:
            if isinstance(slide, dict):
                items.extend([item for item in slide.get("items", []) if isinstance(item, dict)])
        return items
    if isinstance(inventory.get("semantic_assets"), list):
        items = []
        for item in inventory["semantic_assets"]:
            if not isinstance(item, dict):
                continue
            normalized = dict(item)
            normalized.setdefault("id", item.get("semantic_unit_id"))
            normalized.setdefault("class", item.get("source_type", "imagegen_asset"))
            items.append(normalized)
        return items
    return [item for item in inventory.get("items", []) if isinstance(item, dict)]


def manifest_items(manifest: object) -> list[dict]:
    if isinstance(manifest, list):
        return [item for item in manifest if isinstance(item, dict)]
    if isinstance(manifest, dict) and isinstance(manifest.get("items"), list):
        return [item for item in manifest["items"] if isinstance(item, dict)]
    return []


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


def generated_output_value(item: dict) -> object:
    return item.get("generated_output") or item.get("generated_grid")


def has_forbidden_provenance_dir(value: object) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    parts = [part.lower() for part in value.replace("\\", "/").split("/") if part]
    return any(part in FORBIDDEN_PROVENANCE_DIRS for part in parts)


def read_jsonl(path: Path) -> list[dict]:
    rows = []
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


def pixels(image: Image.Image):
    getter = getattr(image, "get_flattened_data", None)
    return getter() if getter else image.getdata()


def image_dhash(image: Image.Image) -> int:
    gray = image.convert("L").resize((9, 8))
    values = list(pixels(gray))
    result = 0
    for row in range(8):
        offset = row * 9
        for col in range(8):
            result = (result << 1) | int(values[offset + col] > values[offset + col + 1])
    return result


def hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def main() -> None:
    args = parse_args()
    pptx = Path(args.pptx)
    if not pptx.is_file():
        raise SystemExit(f"PPTX missing: {pptx}")
    if not 0 < args.near_full_slide_ratio <= 1:
        raise SystemExit("--near-full-slide-ratio must be in (0, 1]")
    if not 0 <= args.forbidden_media_dhash_distance <= 64:
        raise SystemExit("--forbidden-media-dhash-distance must be between 0 and 64")
    if args.max_zip_members <= 0 or args.max_uncompressed_mb <= 0 or args.max_media_mb <= 0:
        raise SystemExit("PPTX resource limits must be positive")
    if args.max_image_pixels <= 0:
        raise SystemExit("--max-image-pixels must be positive")
    max_uncompressed_bytes = int(args.max_uncompressed_mb * 1024 * 1024)
    max_media_bytes = int(args.max_media_mb * 1024 * 1024)
    reject_size = parse_size(args.full_slide_size)
    ref_hashes = {}
    for ref in args.reference:
        path = Path(ref)
        if not path.is_file():
            raise SystemExit(f"reference image missing: {path}")
        if path.stat().st_size > max_media_bytes:
            raise SystemExit(f"reference image exceeds --max-media-mb: {path}")
        ref_hashes[hashlib.sha256(path.read_bytes()).hexdigest()] = str(path)
    forbidden_dhashes: list[tuple[int, str]] = []
    for directory_value in args.forbidden_media_dir:
        directory = Path(directory_value)
        if not directory.is_dir():
            raise SystemExit(f"forbidden media directory missing: {directory}")
        for path in sorted(p for p in directory.rglob("*") if p.is_file()):
            try:
                if path.stat().st_size > max_media_bytes:
                    raise SystemExit(f"forbidden comparison media exceeds --max-media-mb: {path}")
                data = path.read_bytes()
                with Image.open(BytesIO(data)) as image:
                    if image.width * image.height > args.max_image_pixels:
                        raise SystemExit(f"forbidden comparison image exceeds --max-image-pixels: {path}")
                    forbidden_dhashes.append((image_dhash(image), str(path)))
                ref_hashes[hashlib.sha256(data).hexdigest()] = str(path)
            except Exception:
                continue

    errors = []
    media = []
    exact_ref_hits = []
    full_slide_hits = []
    near_full_slide_hits = []
    svg_media = []
    raster_media = []
    picture_placement_hits = []
    perceptual_forbidden_hits = []

    with ZipFile(pptx) as zf:
        members = zf.infolist()
        if len(members) > args.max_zip_members:
            raise SystemExit(
                f"PPTX has {len(members)} members, above --max-zip-members={args.max_zip_members}"
            )
        total_uncompressed = sum(info.file_size for info in members)
        if total_uncompressed > max_uncompressed_bytes:
            raise SystemExit(
                f"PPTX uncompressed size exceeds --max-uncompressed-mb={args.max_uncompressed_mb:g}"
            )
        for info in members:
            if info.filename.startswith("ppt/media/") and info.file_size > max_media_bytes:
                raise SystemExit(
                    f"embedded media exceeds --max-media-mb={args.max_media_mb:g}: {info.filename}"
                )
        bad_member = zf.testzip()
        if bad_member:
            errors.append(f"zip test failed at {bad_member}")
        for name in sorted(n for n in zf.namelist() if n.startswith("ppt/media/")):
            data = zf.read(name)
            sha = hashlib.sha256(data).hexdigest()
            dims = None
            try:
                with Image.open(BytesIO(data)) as img:
                    dims = img.size
                    if img.width * img.height > args.max_image_pixels:
                        errors.append(f"embedded image exceeds --max-image-pixels: {name}")
                    else:
                        media_dhash = image_dhash(img)
                        for forbidden_dhash, forbidden_path in forbidden_dhashes:
                            distance = hamming_distance(media_dhash, forbidden_dhash)
                            if distance <= args.forbidden_media_dhash_distance:
                                perceptual_forbidden_hits.append(
                                    {"name": name, "forbidden": forbidden_path, "dhash_distance": distance}
                                )
                                break
            except Exception:
                pass
            item = {"name": name, "bytes": len(data), "size": list(dims) if dims else None, "sha256": sha}
            media.append(item)
            if dims:
                raster_media.append(item)
            if Path(name).suffix.lower() == ".svg":
                svg_media.append(item)
            if sha in ref_hashes:
                exact_ref_hits.append({"name": name, "reference": ref_hashes[sha]})
            if reject_size and dims == reject_size:
                full_slide_hits.append(item)
            if reject_size and dims:
                media_area = dims[0] * dims[1]
                slide_area = reject_size[0] * reject_size[1]
                if media_area >= slide_area * args.near_full_slide_ratio:
                    near_full_slide_hits.append(item)
        slide_counts = count_slide_objects(zf)
        placements = picture_placements(zf)
        if args.profile == "full-imagegen":
            picture_placement_hits = [
                item for item in placements
                if item["coverage_ratio"] >= args.near_full_slide_ratio
            ]

    if exact_ref_hits:
        errors.append("reference image hash found in PPTX media")
    if full_slide_hits:
        errors.append(f"full-slide media size found: {reject_size[0]}x{reject_size[1]}")
    if near_full_slide_hits:
        errors.append("near-full-slide media found")
    if svg_media:
        errors.append("svg media found in semantic PPTX")
    if picture_placement_hits:
        errors.append("near-full-slide picture placement found")
    if perceptual_forbidden_hits:
        errors.append("PPTX raster media is perceptually near-identical to forbidden reference/context media")

    generation_records: list[dict] = []
    generation_by_prompt: dict[str, dict] = {}
    generation_base = Path(".")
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

    manifest = None
    manifest_path: Path | None = None
    manifest_rows: list[dict] = []
    manifest_by_id = {}
    manifest_asset_hashes: set[str] = set()
    missing_manifest_media = []
    unregistered_media = []
    non_png_media = []
    if args.manifest:
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
        manifest_rows = manifest_items(manifest)
        if not isinstance(manifest, (list, dict)):
            errors.append("manifest must be a list or an object containing items")
        manifest_path = Path(args.manifest)
        manifest_base = manifest_path.parent
        for idx, item in enumerate(manifest_rows):
            if item.get("semantic_unit_count") != 1:
                errors.append(f"manifest item {idx} is not semantic_unit_count=1")
            if item.get("source_type") not in ALLOWED_SOURCE_TYPES:
                errors.append(f"manifest item {idx} has invalid source_type")
            if item.get("source_type") in FORBIDDEN_SOURCE_TYPES:
                errors.append(f"manifest item {idx} has forbidden source_type")
            asset_path = item.get("asset_path")
            resolved_asset = None
            if asset_path:
                resolved_asset = rel_path(manifest_base, str(asset_path))
                if not resolved_asset.exists() or not resolved_asset.is_file():
                    errors.append(f"manifest item {idx} asset file missing: {asset_path}")
            if item.get("semantic_unit_id") in manifest_by_id:
                errors.append(f"duplicate manifest semantic_unit_id: {item.get('semantic_unit_id')}")
            manifest_by_id[item.get("semantic_unit_id")] = item

            if args.profile == "full-imagegen":
                sid = item.get("semantic_unit_id", idx)
                if item.get("source_type") != "imagegen_asset":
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
                        else:
                            resolved_record_output = rel_path(generation_base, record_output)
                            if not resolved_record_output.is_file():
                                errors.append(f"generation record {prompt_id} output file missing: {record_output}")
                            elif isinstance(record_hash, str) and SHA256_RE.fullmatch(record_hash):
                                if sha256_file(resolved_record_output) != record_hash.lower():
                                    errors.append(f"generation record {prompt_id} output_sha256 mismatch")

                generated_output = generated_output_value(item)
                resolved_generated = None
                if not isinstance(generated_output, str) or not generated_output.strip():
                    errors.append(f"manifest item {sid} missing generated output in full-imagegen profile")
                else:
                    resolved_generated = rel_path(manifest_base, generated_output)
                    if not resolved_generated.exists() or not resolved_generated.is_file():
                        errors.append(f"manifest item {sid} generated output file missing: {generated_output}")
                    elif not has_openai_imagegen_content_credentials(resolved_generated):
                        errors.append(
                            f"manifest item {sid} generated output missing OpenAI imagegen C2PA markers"
                        )

                if has_forbidden_provenance_dir(asset_path):
                    errors.append(f"manifest item {sid} asset_path uses forbidden reference/reference_crops directory")
                if has_forbidden_provenance_dir(generated_output):
                    errors.append(f"manifest item {sid} generated output uses forbidden reference/reference_crops directory")

                asset_sha = item.get("asset_sha256")
                if not isinstance(asset_sha, str) or not SHA256_RE.fullmatch(asset_sha):
                    errors.append(f"manifest item {sid} missing valid asset_sha256")
                else:
                    asset_sha = asset_sha.lower()
                    manifest_asset_hashes.add(asset_sha)
                    if resolved_asset is not None and resolved_asset.exists() and resolved_asset.is_file():
                        if sha256_file(resolved_asset) != asset_sha:
                            errors.append(f"manifest item {sid} asset_sha256 mismatch")

                generated_sha = item.get("generated_output_sha256")
                if not isinstance(generated_sha, str) or not SHA256_RE.fullmatch(generated_sha):
                    errors.append(f"manifest item {sid} missing valid generated_output_sha256")
                elif resolved_generated is not None and resolved_generated.exists() and resolved_generated.is_file():
                    if sha256_file(resolved_generated) != generated_sha.lower():
                        errors.append(f"manifest item {sid} generated_output_sha256 mismatch")

    inventory = None
    inventory_path: Path | None = None
    semantic_inventory_items = []
    if args.inventory:
        inventory_path = Path(args.inventory)
        inventory = json.loads(inventory_path.read_text(encoding="utf-8"))
        semantic_inventory_items = [
            item for item in inventory_items(inventory)
            if item.get("class") in SEMANTIC_CLASSES
            or item.get("type") in SEMANTIC_CLASSES
        ]
        if args.profile == "full-imagegen":
            for item in semantic_inventory_items:
                item_id = item.get("id")
                item_class = item.get("class") or item.get("type")
                if item_class != "imagegen_asset":
                    errors.append(f"inventory item {item_id} must use class imagegen_asset in full-imagegen profile")
        if manifest is not None:
            for item in semantic_inventory_items:
                item_id = item.get("id")
                if item_id not in manifest_by_id:
                    errors.append(f"inventory semantic item missing manifest entry: {item_id}")
            if args.profile == "full-imagegen":
                inventory_ids = {item.get("id") for item in semantic_inventory_items}
                for sid in manifest_by_id:
                    if sid not in inventory_ids:
                        errors.append(f"manifest entry missing semantic inventory item: {sid}")

    if args.profile == "full-imagegen":
        if manifest is None:
            errors.append("manifest is required in full-imagegen profile")
        if inventory is None:
            errors.append("inventory is required in full-imagegen profile")
        media_hashes = {item["sha256"] for item in media}
        for asset_sha in sorted(manifest_asset_hashes):
            if asset_sha not in media_hashes:
                missing_manifest_media.append(asset_sha)
        if missing_manifest_media:
            errors.append("manifest asset hash not found in PPTX media")
        unregistered_media = [
            item for item in media if item["sha256"] not in manifest_asset_hashes
        ]
        if unregistered_media:
            errors.append("unregistered media found in PPTX")
        non_png_media = [
            item for item in media if Path(item["name"]).suffix.lower() != ".png"
        ]
        if non_png_media:
            errors.append("non-PNG media found in full-imagegen PPTX")

    total_picture_objects = sum(row["picture_objects"] for row in slide_counts)
    if manifest is not None and total_picture_objects < len(manifest_rows):
        errors.append("pptx picture object count is lower than manifest entries")
    total_text_runs = sum(row["text_runs"] for row in slide_counts)

    build_report = None
    layout_qa = None
    text_fit_rows = []
    if args.build_report:
        build_report = json.loads(Path(args.build_report).read_text(encoding="utf-8"))
        layout_qa = build_report.get("layout_qa") if isinstance(build_report, dict) else None
        if isinstance(layout_qa, dict) and layout_qa.get("error_count", 0):
            errors.append("build report layout QA contains errors")
        if isinstance(build_report, dict):
            text_fit_rows = build_report.get("text_placements", [])[:]
    elif args.profile == "full-imagegen":
        errors.append("build report is required in full-imagegen profile")
    if args.profile == "full-imagegen":
        if not isinstance(layout_qa, dict):
            errors.append("build report layout_qa is required in full-imagegen profile")
        elif layout_qa.get("status") != "PASS":
            errors.append("build report layout_qa status must be PASS in full-imagegen profile")
        if isinstance(build_report, dict):
            bound_files = {
                "pptx_sha256": pptx,
                "inventory_sha256": inventory_path,
                "manifest_sha256": manifest_path,
            }
            for field, path in bound_files.items():
                declared = build_report.get(field)
                if not isinstance(declared, str) or not SHA256_RE.fullmatch(declared):
                    errors.append(f"build report missing valid {field}")
                elif path is None or not path.is_file():
                    errors.append(f"cannot verify build report {field}")
                elif sha256_file(path) != declared.lower():
                    errors.append(f"build report {field} mismatch")

    status = "PASS"
    if errors:
        status = "FAIL"
    elif args.profile == "standard":
        status = "DRAFT_ONLY"
    elif inventory is None or manifest is None or not semantic_inventory_items or total_text_runs == 0:
        status = "DRAFT_ONLY"

    report = [
        "# Semantic PPTX Validation Report",
        "",
        f"- PPTX: `{pptx}`",
        f"- Validation profile: {args.profile}",
        f"- Zip integrity: {'PASS' if not any(e.startswith('zip test') for e in errors) else 'FAIL'}",
        f"- Result status: {status}",
        f"- Slide count: {len(slide_counts)}",
        f"- Media object count: {len(media)}",
        f"- Exact reference image hash check: {'PASS' if not exact_ref_hits else 'FAIL'}",
        f"- Forbidden reference/context perceptual check: {'PASS' if not perceptual_forbidden_hits else 'FAIL'}",
        f"- Full-slide media check: {'PASS' if not full_slide_hits else 'FAIL'}",
        f"- Near-full-slide media check: {'PASS' if not near_full_slide_hits else 'FAIL'}",
        f"- Near-full-slide picture placement check: {'PASS' if not picture_placement_hits else 'FAIL'}",
        f"- SVG media check: {'PASS' if not svg_media else 'FAIL'}",
        f"- Manifest entries: {len(manifest_rows) if manifest is not None else 'not provided'}",
        f"- Inventory provided: {'yes' if inventory is not None else 'no'}",
        f"- Build report provided: {'yes' if build_report is not None else 'no'}",
        f"- Inventory semantic asset items: {len(semantic_inventory_items)}",
        f"- PPT picture objects: {total_picture_objects}",
        f"- PPT text runs: {total_text_runs}",
        f"- Manifest asset hashes embedded: {'PASS' if not missing_manifest_media else 'FAIL'}",
        f"- Registered media check: {'PASS' if not unregistered_media else 'FAIL'}",
        f"- PNG-only media check: {'PASS' if not non_png_media else 'FAIL'}",
        f"- Generation record entries: {len(generation_records) if args.generation_records else 'not provided'}",
        "",
        "## Slide Object Counts",
    ]
    for row in slide_counts:
        report.append(
            f"- {row['slide_xml']}: pictures {row['picture_objects']}, shapes {row['shape_objects']}, text runs {row['text_runs']}"
        )
    if picture_placement_hits:
        report += ["", "## Rejected Picture Placements"]
        for item in picture_placement_hits:
            report.append(
                f"- {item['slide_xml']} / {item['media_name']}: "
                f"extent {item['extent_emu']}, slide {item['slide_extent_emu']}, "
                f"coverage {item['coverage_ratio']:.4f}"
            )
    if perceptual_forbidden_hits:
        report += ["", "## Rejected Reference/Context Similarity"]
        for item in perceptual_forbidden_hits:
            report.append(
                f"- {item['name']} ~ {item['forbidden']}: dHash distance {item['dhash_distance']}"
            )
    report += ["", "## Largest Embedded Media"]
    for item in sorted(media, key=lambda m: (m["size"] or [0, 0])[0] * (m["size"] or [0, 0])[1], reverse=True)[:10]:
        report.append(f"- {item['name']}: size {item['size']}, bytes {item['bytes']}")
    report += ["", "## Text Layout QA"]
    if layout_qa:
        report.append(f"- Status: {layout_qa.get('status')}")
        report.append(f"- Errors: {layout_qa.get('error_count', 0)}")
        report.append(f"- Warnings: {layout_qa.get('warning_count', 0)}")
        for err in layout_qa.get("errors", [])[:20]:
            report.append(f"- ERROR {err.get('type')}: {err}")
        for warn in layout_qa.get("warnings", [])[:30]:
            report.append(f"- WARN {warn.get('type')}: {warn}")
    else:
        report.append("- Not provided. Pass `--build-report` to validate text fitting, collisions, z-order, and layout QA.")
    if text_fit_rows:
        fitted = [row for row in text_fit_rows if row.get("effective_font_size") != row.get("font_size")]
        min_font = min((float(row.get("effective_font_size", 999)) for row in text_fit_rows), default=0)
        max_overflow = max((
            max(float(row.get("overflow_height_ratio", 0)), float(row.get("overflow_width_ratio", 0)))
            for row in text_fit_rows
        ), default=0)
        report.append(f"- Native text objects in build report: {len(text_fit_rows)}")
        report.append(f"- Auto-fitted text objects: {len(fitted)}")
        report.append(f"- Minimum effective font size: {round(min_font, 2)} pt")
        report.append(f"- Maximum estimated overflow ratio: {round(max_overflow, 4)}")
    report += ["", "## Result"]
    if status == "FAIL":
        report.extend([f"- FAIL: {err}" for err in errors])
    elif status == "DRAFT_ONLY":
        report.append("- DRAFT_ONLY: the standard profile checks structural/media safety but does not certify full imagegen provenance.")
    else:
        report.append("- PASS: no reference image hash, rejected full-slide media, SVG media, invalid manifest entries, or manifest/object mismatch found.")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(json.dumps({"report": str(out), "status": status, "errors": errors}, ensure_ascii=False))
    if errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
