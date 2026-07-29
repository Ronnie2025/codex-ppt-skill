#!/usr/bin/env python3
"""Regression tests for the reusable semantic visual-replica workflow."""

from __future__ import annotations

import json
import hashlib
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw
from pptx import Presentation


ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "output" / "tests" / "semantic_workflow"


def run_cmd(*args: str, expect_ok: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        [sys.executable, *args],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if expect_ok and result.returncode != 0:
        raise AssertionError(f"command failed: {args}\nSTDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}")
    if not expect_ok and result.returncode == 0:
        raise AssertionError(f"command unexpectedly passed: {args}\nSTDOUT:\n{result.stdout}")
    return result


def make_grid(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGBA", (800, 400), (0, 255, 0, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((80, 70, 250, 240), fill=(18, 100, 220, 255))
    draw.rounded_rectangle((500, 70, 660, 240), radius=28, fill=(255, 74, 74, 255))
    draw.polygon([(130, 305), (250, 345), (130, 385)], fill=(80, 145, 235, 255))
    draw.rounded_rectangle((500, 300, 660, 380), radius=22, fill=(35, 190, 120, 255))
    img.save(path)


def make_reference(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1920, 1080), "white")
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((90, 80, 1830, 990), radius=40, fill=(248, 251, 255), outline=(190, 216, 250), width=4)
    draw.rectangle((120, 900, 1800, 960), fill=(2, 64, 148))
    img.save(path)


class SemanticWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        if WORK.exists():
            shutil.rmtree(WORK)
        WORK.mkdir(parents=True)

    def test_positive_multislide_standard_workflow(self) -> None:
        make_grid(WORK / "generated" / "semantic_grid.png")
        make_reference(WORK / "reference" / "page-01.png")
        make_reference(WORK / "reference" / "page-02.png")

        grid_manifest = {
            "grids": [
                {
                    "prompt_id": "fixture_grid_01",
                    "source_type": "provided_asset",
                    "output": "generated/semantic_grid.png",
                    "grid": {"rows": 2, "cols": 2},
                    "objects": [
                        {"semantic_unit_id": "domain_icon_01"},
                        {"semantic_unit_id": "risk_badge_01"},
                        {"semantic_unit_id": "workflow_arrow_01"},
                        {"semantic_unit_id": "status_pill_01"},
                    ],
                    "background": "chroma",
                }
            ]
        }
        (WORK / "grid_manifest.json").write_text(json.dumps(grid_manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        run_cmd(
            "scripts/grid_cut.py",
            "--grid-manifest",
            str(WORK / "grid_manifest.json"),
            "--out-dir",
            str(WORK / "assets"),
            "--manifest-out",
            str(WORK / "asset_manifest.json"),
        )

        inventory = {
            "slide_size_px": [1920, 1080],
            "final_deck_type": "semantic_editable_replica",
            "source_image_policy": "reference only; do not embed the full source image in the final PPTX",
            "font_face": "Microsoft YaHei",
            "slides": [
                {
                    "slide": 1,
                    "reference": "reference/page-01.png",
                    "items": [
                        {"id": "s1_bg", "class": "layout_native", "bbox_px": [90, 80, 1740, 910], "fill": "F8FBFF", "line": "C8DBF6", "z_index": 0},
                        {"id": "s1_title", "class": "text", "text": "Semantic replica fixture", "bbox_px": [130, 110, 920, 70], "font_size": 28, "bold": True, "z_index": 5},
                        {"id": "domain_icon_01", "class": "imagegen_asset", "bbox_px": [180, 240, 180, 180], "semantic_unit_count": 1, "z_index": 10},
                        {"id": "workflow_arrow_01", "class": "imagegen_asset", "bbox_px": [430, 300, 260, 80], "semantic_unit_count": 1, "z_index": 10},
                        {"id": "s1_footer", "class": "layout_native", "bbox_px": [120, 900, 1680, 60], "fill": "024094", "line": "024094", "z_index": 2},
                        {"id": "s1_footer_text", "class": "text", "text": "Native text + generated semantic assets", "bbox_px": [180, 912, 1500, 34], "font_size": 16, "bold": True, "color": "FFFFFF", "align": "center", "z_index": 6},
                    ],
                },
                {
                    "slide": 2,
                    "reference": "reference/page-02.png",
                    "items": [
                        {"id": "s2_bg", "class": "layout_native", "bbox_px": [90, 80, 1740, 910], "fill": "F8FBFF", "line": "C8DBF6", "z_index": 0},
                        {"id": "s2_title", "class": "text", "text": "Second slide", "bbox_px": [130, 110, 920, 70], "font_size": 28, "bold": True, "z_index": 5},
                        {"id": "risk_badge_01", "class": "imagegen_asset", "bbox_px": [180, 260, 160, 160], "semantic_unit_count": 1, "z_index": 10},
                        {"id": "status_pill_01", "class": "imagegen_asset", "bbox_px": [430, 260, 180, 120], "semantic_unit_count": 1, "z_index": 10},
                        {"id": "s2_line", "class": "line_native", "bbox_px": [700, 340, 420, 0], "line": "5A93EA", "line_width": 2, "z_index": 7},
                    ],
                },
            ],
        }
        anchors = [
            {"semantic_unit_id": "domain_icon_01", "slide": 1, "target_bbox_px": [180, 240, 180, 180], "placement_rule": "uniform contain scaling; no one-axis stretch"},
            {"semantic_unit_id": "workflow_arrow_01", "slide": 1, "target_bbox_px": [430, 300, 260, 80], "placement_rule": "uniform contain scaling; no one-axis stretch"},
            {"semantic_unit_id": "risk_badge_01", "slide": 2, "target_bbox_px": [180, 260, 160, 160], "placement_rule": "uniform contain scaling; no one-axis stretch"},
            {"semantic_unit_id": "status_pill_01", "slide": 2, "target_bbox_px": [430, 260, 180, 120], "placement_rule": "uniform contain scaling; no one-axis stretch"},
        ]
        (WORK / "visual_inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2), encoding="utf-8")
        (WORK / "asset_anchors.json").write_text(json.dumps(anchors, ensure_ascii=False, indent=2), encoding="utf-8")

        run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--anchors",
            str(WORK / "asset_anchors.json"),
            "--require-anchors",
            "--stage",
            "build",
            "--profile",
            "standard",
            "--out",
            str(WORK / "reports" / "preflight.json"),
        )
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--base-dir",
            str(WORK),
            "--out-pptx",
            str(WORK / "reconstructed.pptx"),
            "--report",
            str(WORK / "reports" / "build_report.json"),
        )
        build_report = json.loads((WORK / "reports" / "build_report.json").read_text(encoding="utf-8"))
        self.assertIn("layout_qa", build_report)
        self.assertEqual(build_report["layout_qa"]["error_count"], 0)
        self.assertEqual(build_report["text_objects"], len(build_report["text_placements"]))
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "reconstructed.pptx"),
            "--reference",
            str(WORK / "reference" / "page-01.png"),
            "--reference",
            str(WORK / "reference" / "page-02.png"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--build-report",
            str(WORK / "reports" / "build_report.json"),
            "--full-slide-size",
            "1920x1080",
            "--profile",
            "standard",
            "--out",
            str(WORK / "reports" / "validation_report.md"),
        )
        self.assertIn('"status": "DRAFT_ONLY"', result.stdout)
        generated_manifest = json.loads((WORK / "asset_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(generated_manifest), 4)
        for item in generated_manifest:
            self.assertRegex(item["asset_sha256"], r"^[0-9a-f]{64}$")
            self.assertRegex(item["generated_output_sha256"], r"^[0-9a-f]{64}$")
            asset = Path(item["asset_path"])
            if not asset.is_absolute():
                asset = (WORK / asset).resolve()
            self.assertEqual(hashlib.sha256(asset.read_bytes()).hexdigest(), item["asset_sha256"])
            self.assertEqual(
                hashlib.sha256((WORK / "generated" / "semantic_grid.png").read_bytes()).hexdigest(),
                item["generated_output_sha256"],
            )

    def test_raw_crop_manifest_fails_preflight(self) -> None:
        inventory = {
            "slide_size_px": [1920, 1080],
            "items": [{"id": "bad_asset", "class": "imagegen_asset", "bbox_px": [10, 10, 100, 100], "semantic_unit_count": 1}],
        }
        manifest = [{"semantic_unit_id": "bad_asset", "source_type": "raw_crop", "asset_path": "assets/bad.png", "semantic_unit_count": 1}]
        (WORK / "visual_inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        (WORK / "asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--stage",
            "build",
            expect_ok=False,
        )

    def test_missing_manifest_entry_fails_preflight(self) -> None:
        inventory = {
            "slide_size_px": [1920, 1080],
            "items": [{"id": "missing_asset", "class": "imagegen_asset", "bbox_px": [10, 10, 100, 100], "semantic_unit_count": 1}],
        }
        (WORK / "visual_inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        (WORK / "asset_manifest.json").write_text("[]\n", encoding="utf-8")
        run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--stage",
            "build",
            expect_ok=False,
        )

    def test_grid_cut_requires_explicit_source_type(self) -> None:
        make_grid(WORK / "generated" / "semantic_grid.png")
        run_cmd(
            "scripts/grid_cut.py",
            "--grid",
            str(WORK / "generated" / "semantic_grid.png"),
            "--rows",
            "2",
            "--cols",
            "2",
            "--names",
            "one,two,three,four",
            "--out-dir",
            str(WORK / "assets"),
            expect_ok=False,
        )

    def test_grid_cut_rejects_path_traversal_name(self) -> None:
        make_grid(WORK / "generated" / "semantic_grid.png")
        escaped = WORK / "escaped.png"
        run_cmd(
            "scripts/grid_cut.py",
            "--grid",
            str(WORK / "generated" / "semantic_grid.png"),
            "--rows",
            "2",
            "--cols",
            "2",
            "--names",
            "safe,../../escaped,three,four",
            "--source-type",
            "imagegen_asset",
            "--out-dir",
            str(WORK / "assets"),
            expect_ok=False,
        )
        self.assertFalse(escaped.exists())

    def test_full_imagegen_preflight_requires_provenance(self) -> None:
        asset = WORK / "assets" / "generated.png"
        asset.parent.mkdir(parents=True)
        Image.new("RGBA", (20, 20), (20, 80, 160, 255)).save(asset)
        inventory = {
            "slide_size_px": [1920, 1080],
            "items": [
                {
                    "id": "generated_asset",
                    "class": "imagegen_asset",
                    "bbox_px": [10, 10, 100, 100],
                    "semantic_unit_count": 1,
                }
            ],
        }
        manifest = [
            {
                "semantic_unit_id": "generated_asset",
                "source_type": "imagegen_asset",
                "asset_path": "assets/generated.png",
                "semantic_unit_count": 1,
            }
        ]
        (WORK / "visual_inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        (WORK / "asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        result = run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--stage",
            "build",
            "--profile",
            "full-imagegen",
            expect_ok=False,
        )
        self.assertIn("missing prompt_id", result.stdout)
        self.assertIn("missing generated output", result.stdout)
        self.assertIn("asset_sha256 missing valid SHA-256", result.stdout)
        self.assertIn("missing valid SHA-256", result.stdout)
        self.assertIn("qa_status must be PASS", result.stdout)

    def test_full_imagegen_preflight_rejects_reference_asset_path(self) -> None:
        reference_dir = WORK / "reference_crops"
        reference_dir.mkdir(parents=True)
        asset = reference_dir / "copied.png"
        Image.new("RGBA", (20, 20), (20, 80, 160, 255)).save(asset)
        generated = WORK / "generated" / "output.png"
        generated.parent.mkdir(parents=True)
        Image.new("RGBA", (40, 40), (0, 255, 0, 255)).save(generated)
        inventory = {
            "slide_size_px": [1920, 1080],
            "items": [
                {
                    "id": "copied_asset",
                    "class": "imagegen_asset",
                    "bbox_px": [10, 10, 100, 100],
                    "semantic_unit_count": 1,
                }
            ],
        }
        manifest = [
            {
                "semantic_unit_id": "copied_asset",
                "source_type": "imagegen_asset",
                "asset_path": "reference_crops/copied.png",
                "asset_sha256": hashlib.sha256(asset.read_bytes()).hexdigest(),
                "semantic_unit_count": 1,
                "generated_output": "generated/output.png",
                "generated_output_sha256": hashlib.sha256(generated.read_bytes()).hexdigest(),
                "prompt_id": "copied_asset_01",
            }
        ]
        (WORK / "visual_inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        (WORK / "asset_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        result = run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--stage",
            "build",
            "--profile",
            "full-imagegen",
            expect_ok=False,
        )
        self.assertIn("forbidden reference/reference_crops", result.stdout)

    def test_standard_fixture_is_draft_only(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "semantic_minimal"
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--base-dir",
            str(fixture),
            "--out-pptx",
            str(WORK / "fixture.pptx"),
        )
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "fixture.pptx"),
            "--reference",
            str(fixture / "reference" / "page-01.png"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--full-slide-size",
            "1920x1080",
            "--profile",
            "standard",
            "--out",
            str(WORK / "fixture-validation.md"),
        )
        self.assertIn('"status": "DRAFT_ONLY"', result.stdout)

    def test_real_imagegen_fixture_passes_strict_provenance(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "full_imagegen"
        run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--generation-records",
            str(fixture / "generation_records.jsonl"),
            "--stage",
            "build",
            "--profile",
            "full-imagegen",
            "--out",
            str(WORK / "full-imagegen-preflight.json"),
        )
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--base-dir",
            str(fixture),
            "--out-pptx",
            str(WORK / "full-imagegen.pptx"),
            "--report",
            str(WORK / "full-imagegen-build-report.json"),
        )
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "full-imagegen.pptx"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--generation-records",
            str(fixture / "generation_records.jsonl"),
            "--build-report",
            str(WORK / "full-imagegen-build-report.json"),
            "--profile",
            "full-imagegen",
            "--out",
            str(WORK / "full-imagegen-validation.md"),
        )
        self.assertIn('"status": "PASS"', result.stdout)

    def test_full_imagegen_preflight_rejects_generated_output_without_c2pa(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "full_imagegen"
        generated = WORK / "generated" / "stripped.png"
        asset = WORK / "assets" / "audio-waveform.png"
        generated.parent.mkdir(parents=True)
        asset.parent.mkdir(parents=True)
        shutil.copy2(fixture / "assets" / "audio-waveform.png", generated)
        shutil.copy2(fixture / "assets" / "audio-waveform.png", asset)
        generated_hash = hashlib.sha256(generated.read_bytes()).hexdigest()
        asset_hash = hashlib.sha256(asset.read_bytes()).hexdigest()
        manifest = [
            {
                "semantic_unit_id": "audio_waveform_01",
                "source_type": "imagegen_asset",
                "generation_mode": "standalone",
                "prompt_id": "stripped_imagegen_output_v1",
                "generated_output": "generated/stripped.png",
                "generated_output_sha256": generated_hash,
                "asset_path": "assets/audio-waveform.png",
                "asset_sha256": asset_hash,
                "semantic_unit_count": 1,
                "qa_status": "PASS",
            }
        ]
        generation_record = {
            "prompt_id": "stripped_imagegen_output_v1",
            "tool": "image_gen.imagegen",
            "mode": "standalone",
            "semantic_unit_ids": ["audio_waveform_01"],
            "output_path": "generated/stripped.png",
            "output_sha256": generated_hash,
            "qa_status": "PASS",
        }
        (WORK / "visual_inventory.json").write_text(
            (fixture / "visual_inventory.json").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        (WORK / "asset_manifest.json").write_text(
            json.dumps(manifest),
            encoding="utf-8",
        )
        (WORK / "generation_records.jsonl").write_text(
            json.dumps(generation_record) + "\n",
            encoding="utf-8",
        )
        result = run_cmd(
            "scripts/validate_semantic_inputs.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--generation-records",
            str(WORK / "generation_records.jsonl"),
            "--stage",
            "build",
            "--profile",
            "full-imagegen",
            expect_ok=False,
        )
        self.assertIn("missing OpenAI imagegen C2PA markers", result.stdout)

    def test_full_imagegen_deck_rejects_unregistered_raster_media(self) -> None:
        make_grid(WORK / "generated" / "semantic_grid.png")
        grid_manifest = {
            "prompt_id": "fixture_grid_01",
            "source_type": "imagegen_asset",
            "output": "generated/semantic_grid.png",
            "rows": 1,
            "cols": 1,
            "objects": [{"semantic_unit_id": "domain_icon_01"}],
            "background": "chroma",
        }
        (WORK / "grid_manifest.json").write_text(json.dumps(grid_manifest), encoding="utf-8")
        # Use a one-cell image so the generated asset hash is deterministic and
        # distinct from the adversarial undeclared raster added below.
        Image.new("RGBA", (100, 100), (20, 80, 160, 255)).save(WORK / "generated" / "semantic_grid.png")
        run_cmd(
            "scripts/grid_cut.py",
            "--grid-manifest",
            str(WORK / "grid_manifest.json"),
            "--out-dir",
            str(WORK / "assets"),
            "--manifest-out",
            str(WORK / "asset_manifest.json"),
        )
        inventory = {
            "slide_size_px": [1920, 1080],
            "items": [
                {"id": "title", "class": "text", "text": "Strict", "bbox_px": [100, 100, 600, 80]},
                {
                    "id": "domain_icon_01",
                    "class": "imagegen_asset",
                    "bbox_px": [100, 220, 200, 200],
                    "semantic_unit_count": 1,
                },
            ],
        }
        (WORK / "visual_inventory.json").write_text(json.dumps(inventory), encoding="utf-8")
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--base-dir",
            str(WORK),
            "--out-pptx",
            str(WORK / "strict.pptx"),
        )
        undeclared = WORK / "undeclared.png"
        Image.new("RGBA", (25, 25), (255, 0, 0, 255)).save(undeclared)
        with ZipFile(WORK / "strict.pptx", "a", compression=ZIP_DEFLATED) as zf:
            zf.writestr("ppt/media/undeclared.png", undeclared.read_bytes())
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "strict.pptx"),
            "--manifest",
            str(WORK / "asset_manifest.json"),
            "--inventory",
            str(WORK / "visual_inventory.json"),
            "--profile",
            "full-imagegen",
            "--out",
            str(WORK / "strict-validation.md"),
            expect_ok=False,
        )
        self.assertIn("unregistered media found", result.stdout)

    def test_full_imagegen_deck_rejects_unregistered_non_png_media(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "full_imagegen"
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--base-dir",
            str(fixture),
            "--out-pptx",
            str(WORK / "non-png.pptx"),
            "--report",
            str(WORK / "non-png-build-report.json"),
        )
        with ZipFile(WORK / "non-png.pptx", "a", compression=ZIP_DEFLATED) as zf:
            zf.writestr("ppt/media/undeclared.emf", b"synthetic-emf-placeholder")
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "non-png.pptx"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--generation-records",
            str(fixture / "generation_records.jsonl"),
            "--build-report",
            str(WORK / "non-png-build-report.json"),
            "--profile",
            "full-imagegen",
            "--out",
            str(WORK / "non-png-validation.md"),
            expect_ok=False,
        )
        self.assertIn("unregistered media found", result.stdout)
        self.assertIn("non-PNG media found", result.stdout)

    def test_deck_validator_enforces_zip_resource_limits(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "full_imagegen"
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--base-dir",
            str(fixture),
            "--out-pptx",
            str(WORK / "resource-limit.pptx"),
        )
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "resource-limit.pptx"),
            "--max-zip-members",
            "1",
            "--out",
            str(WORK / "resource-limit-validation.md"),
            expect_ok=False,
        )
        self.assertIn("above --max-zip-members=1", result.stderr)

    def test_full_imagegen_deck_rejects_near_full_slide_picture_placement(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "full_imagegen"
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--base-dir",
            str(fixture),
            "--out-pptx",
            str(WORK / "near-full.pptx"),
            "--report",
            str(WORK / "near-full-build-report.json"),
        )
        presentation = Presentation(WORK / "near-full.pptx")
        picture = next(shape for shape in presentation.slides[0].shapes if shape.shape_type == 13)
        picture.left = 0
        picture.top = 0
        picture.width = presentation.slide_width
        picture.height = presentation.slide_height
        presentation.save(WORK / "near-full.pptx")
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "near-full.pptx"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--generation-records",
            str(fixture / "generation_records.jsonl"),
            "--build-report",
            str(WORK / "near-full-build-report.json"),
            "--profile",
            "full-imagegen",
            "--out",
            str(WORK / "near-full-validation.md"),
            expect_ok=False,
        )
        self.assertIn("near-full-slide picture placement found", result.stdout)
        self.assertIn("build report pptx_sha256 mismatch", result.stdout)

    def test_full_imagegen_deck_rejects_reencoded_reference_context_asset(self) -> None:
        fixture = ROOT / "tests" / "fixtures" / "full_imagegen"
        forbidden_dir = WORK / "reference_crops"
        forbidden_dir.mkdir(parents=True)
        with Image.open(fixture / "assets" / "audio-waveform.png") as image:
            image.convert("RGB").save(forbidden_dir / "reencoded.jpg", quality=92)
        run_cmd(
            "scripts/build_semantic_deck.py",
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--base-dir",
            str(fixture),
            "--out-pptx",
            str(WORK / "forbidden-context.pptx"),
            "--report",
            str(WORK / "forbidden-context-build-report.json"),
        )
        result = run_cmd(
            "scripts/validate_semantic_deck.py",
            "--pptx",
            str(WORK / "forbidden-context.pptx"),
            "--manifest",
            str(fixture / "asset_manifest.json"),
            "--inventory",
            str(fixture / "visual_inventory.json"),
            "--generation-records",
            str(fixture / "generation_records.jsonl"),
            "--build-report",
            str(WORK / "forbidden-context-build-report.json"),
            "--forbidden-media-dir",
            str(forbidden_dir),
            "--profile",
            "full-imagegen",
            "--out",
            str(WORK / "forbidden-context-validation.md"),
            expect_ok=False,
        )
        self.assertIn("perceptually near-identical", result.stdout)

    def test_public_audit_allows_github_token_reference_but_rejects_literal(self) -> None:
        public_root = WORK / "public-skill"
        workflow = public_root / ".github" / "workflows" / "release.yml"
        workflow.parent.mkdir(parents=True)
        workflow.write_text("env:\n  GH_" + "TOK" + "EN: ${{ github.token }}\n", encoding="utf-8")
        run_cmd("scripts/audit_public_skill.py", "--root", str(public_root))

        workflow.write_text("env:\n  GH_" + "TOK" + "EN: ghp_this_is_a_literal_secret\n", encoding="utf-8")
        result = run_cmd(
            "scripts/audit_public_skill.py",
            "--root",
            str(public_root),
            expect_ok=False,
        )
        self.assertIn(".github/workflows/release.yml:2", result.stdout)


if __name__ == "__main__":
    unittest.main()
