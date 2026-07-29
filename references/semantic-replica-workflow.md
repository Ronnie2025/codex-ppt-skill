# Semantic Editable Replica Workflow

Use this reference when an image-only slide, screenshot, rendered PPT page, or generated page must become a practical editable PPTX.

This is Path B of the single `imagegen-scene-ppt` skill. Production Path B is
always validated with the `full-imagegen` profile. The standard profile is for
fixtures and pipeline experiments and can only report `DRAFT_ONLY`.

## Contents

- [Required Flow](#required-flow)
- [Reusable Project Layout](#reusable-project-layout)
- [Object Classes](#object-classes)
- [Minimum Semantic Unit](#minimum-semantic-unit)
- [Asset Generation Rules](#asset-generation-rules)
- [Grid vs Standalone Assets](#grid-vs-standalone-assets)
- [Required Manifests](#required-manifests)
- [Text Fit, Collision, And Visual Regression](#text-fit-collision-and-visual-regression)
- [Build Rules](#build-rules)
- [v4/v5 Gates](#v4v5-gates)
- [QA Rules](#qa-rules)
- [Practical Limits](#practical-limits)

## Required Flow

Element rebuild is a reference-driven asset workflow:

```text
reference
-> visual_inventory
-> asset_anchors
-> layout_rules
-> reference crops / residual redboxes (context only)
-> Codex imagegen standalone assets or asset grid
-> grid_cut and alpha cleanup
-> generation_records
-> asset_manifest
-> full-imagegen semantic input preflight
-> Artifact Tool builder or python-pptx portable fallback
-> text-fit and layout QA report
-> per-slide render compare and full-size inspection
-> full-imagegen validation
```

If this flow is skipped, the result is only an editable draft or structure preview. Do not call it a completed element rebuild.

## Reusable Project Layout

Use the same artifact layout for every production reconstruction:

```text
reference/
reference_crops/
generated/
assets/
render/
compare/
reports/
prompts/assets_cycle_1.jsonl
generation_records.jsonl
visual_inventory.json
asset_anchors.json
asset_manifest.json
layout_rules.json
conversion_report.md
```

Run `scripts/init_semantic_project.py` to create the layout. The v4/v5 lesson is that project-local scripts can be temporary, but these ledgers must stay stable across pages:

- `visual_inventory.json`: every text, native layout object, and semantic visual placement.
- `asset_anchors.json`: target bboxes, z-order, fitted bboxes, and placement rules for semantic visuals.
- `asset_manifest.json`: one final transparent asset file per semantic unit, including source grid and cell.
- `layout_rules.json`: font policy, image-fit policy, forbidden media, source-type whitelist, and comparison thresholds.
- `generation_records.jsonl`: one record per imagegen call, including slide,
  semantic units, prompt id, reference context, generated output, and QA result.
  Strict records use `tool: image_gen.imagegen`, `output_path`,
  `output_sha256`, and `qa_status: PASS`; the prompt id and semantic unit ids
  must match the final manifest. The raw generated output must retain the
  OpenAI imagegen C2PA content-credential markers; background removal and
  trimming happen only in the separate final asset file.

These records and hashes make accidental substitution and stale-file reuse
detectable. The bundled check detects expected OpenAI C2PA markers but does not
perform full certificate-chain verification. The Codex run history and
full-size human QA remain part of the production evidence.

## Object Classes

Classify every visible element before building:

- `text`: editable PPT text boxes.
- `layout_native`: page background, panels, cards, dividers, frames, tables, simple containers, and ordinary straight connectors.
- `imagegen_asset`: semantic non-text visuals such as icons, pictograms, 3D objects, chart symbols, badges, decorative UI renders, screenshots, devices, network diagrams, illustrations, and stylized arrows.
- `provided_asset`: user-supplied or approved transparent assets with documented source.
- `unresolved`: anything that still needs a decision.

If a visual carries meaning beyond being a border, divider, plain container, or text box, classify it as `imagegen_asset`. Complex arrows with gradients, curves, shadows, dashed returns, 3D depth, or brand-like styling are semantic assets, not native PPT arrows.

## Minimum Semantic Unit

The final PPT should expose the smallest useful selectable unit:

- one icon = one asset;
- one badge or risk marker = one asset;
- one decorative UI render = one asset;
- one 3D object or illustration = one asset;
- one stylized arrow = one asset;
- one text block = one text box;
- one card, panel, table frame, divider, or simple connector = one native PPT object.

Generated grids are extraction sheets only. Cut them into one transparent asset file per semantic unit before inserting anything into PPT.

## Asset Generation Rules

Every production image asset must be generated with Codex's `imagegen` skill.
Use the full reference plus the relevant crop or residual crop only as visual
context. A crop must never be copied, cleaned, masked, embedded, or registered
as a generated or final asset.

Do not use LibreOffice, PowerPoint, SVG redraws, programmatic icon drawing, generic icon libraries, or browser screenshots as substitutes for image generation. LibreOffice / PowerPoint / soffice may be used only after the deck is built to render PPTX into PDF/PNG for QA. Label that step as render QA, not image generation.

`api_generated_asset` and `provided_asset` remain in the schema for compatibility
and standard-profile fixtures. Neither passes strict production Path B.

Prompt each grid like this:

```text
Create an isolated asset grid for a PowerPoint visual replica.
Use the full reference for style and the supplied crops/residuals for object identity.
Objects in order: {object list}.
Grid: {rows}x{cols}, generous margins and equal cells.
Background: uniform chroma key #00ff00 or clean white.
Style: {short style guide}.
Text: no readable text, no numbers, no labels, no watermark.
Do not include card frames, slide fragments, fake logos, QR codes, crop borders, or surrounding context.
```

After generation:

- cut with declared grid geometry;
- remove white/chroma background to alpha;
- trim transparent borders;
- reject assets with readable text, residual card frames, hard crop edges, neighboring objects, or one-axis distortion;
- reject any grid-cut asset whose visible alpha touches the cell boundary, contains green/chroma spill, is clipped, or includes multiple semantic objects;
- record every final asset in `asset_manifest.json`.
- record every imagegen call and full-size asset decision in
  `generation_records.jsonl`.

For standalone outputs, register immutable paths and hashes, then audit the
transparent PNGs:

```bash
make register-assets SPEC=prompts/generated_assets.json MANIFEST=asset_manifest.json
make asset-audit MANIFEST=asset_manifest.json ASSET_AUDIT_REPORT=reports/asset_audit.json
```

The generated grid is never a final slide asset. It is only an extraction sheet. A production-grade v4/v5-style page should normally have:

- `prompts/assets_cycle_*.jsonl`;
- one or more files under `generated/`;
- transparent files under `assets/`;
- `asset_manifest.json` records with `source_type: imagegen_asset` or `api_generated_asset`;
- `asset_anchors.json` records for every placement.

If the manifest contains only synthetic `provided_asset` entries, the run proves the build chain but not visual replica quality.

## Grid vs Standalone Assets

Asset grids are a convenience, not the default for every visual. Use grids only for small, similarly sized, low-risk icons where each object is unlikely to cross cell boundaries.

Use standalone Codex `imagegen` calls for:

- central hero visuals and large 3D objects;
- shields, devices, dashboards, platform bases, and decorated scenes;
- complex arrows with shadows or gradients;
- assets that must preserve exact silhouette or visual weight;
- any asset that failed grid cutting because it was clipped, attached to neighbors, or left chroma spill.

If a grid asset fails, do not "fix" it by resizing or hiding the problem in PPT. Regenerate that semantic unit as a standalone `imagegen_asset`, remove chroma to alpha, and update `asset_manifest.json`.

For public examples, keep object names generic, for example `domain_icon_01`, `workflow_arrow_01`, `decorative_asset_01`.

## Required Manifests

`visual_inventory.json` should describe the page-level decomposition:

```json
{
  "slide_size_px": [1920, 1080],
  "final_deck_type": "semantic_editable_replica",
  "source_image_policy": "reference only; do not embed the full source image in the final PPTX",
  "items": [
    {
      "id": "title_main",
      "class": "text",
      "text": "Example title",
      "bbox_px": [80, 60, 900, 80]
    },
    {
      "id": "domain_icon_01",
      "class": "imagegen_asset",
      "bbox_px": [120, 220, 120, 120],
      "semantic_unit_count": 1
    }
  ]
}
```

`asset_manifest.json` should record final asset files:

```json
[
  {
    "semantic_unit_id": "domain_icon_01",
    "source_type": "imagegen_asset",
    "asset_path": "assets/domain_icon_01.png",
    "semantic_unit_count": 1,
    "generated_grid": "generated/domain_icons_grid.png",
    "grid_cell": [0, 0],
    "placement_rule": "uniform contain scaling; no one-axis stretch"
  }
]
```

The schema recognizes `imagegen_asset`, `api_generated_asset`, and documented
`provided_asset`, but strict Path B accepts only `imagegen_asset`. `raw_crop`,
`reference_crop`, `screenshot_crop`, `placeholder`, and `prompt_only_asset` are
never acceptable final sources.

`asset_anchors.json` should record placements independently from asset provenance:

```json
[
  {
    "semantic_unit_id": "domain_icon_01",
    "slide": 1,
    "target_bbox_px": [120, 220, 120, 120],
    "z_index": 20,
    "placement_rule": "uniform contain scaling; no one-axis stretch"
  }
]
```

`layout_rules.json` should be executable enough for QA:

```json
{
  "slide_size_px": [1920, 1080],
  "font_policy": {
    "default_font_face": "Microsoft YaHei",
    "text_box_extra_room_pct": 12
  },
  "image_fit": "uniform_contain_only",
  "allowed_source_types": ["imagegen_asset", "api_generated_asset", "provided_asset"],
  "forbidden_media": ["full_slide_reference_image", "near_full_slide_reference_image", "svg_media", "raw_crop_asset"],
  "comparison": {
    "diff_threshold": 18,
    "changed_pixel_pct_target": 0.25
  }
}
```

## Text Fit, Collision, And Visual Regression

The builder must not only count editable objects. It must record layout facts
that can be inspected after the PPTX is built:

- every text box: `slide`, `id`, `bbox_in`, `font_size`,
  `effective_font_size`, `text_role`, `fit_mode`, `line_spacing_pt`,
  `overflow_height_ratio`, `overflow_width_ratio`, `estimated_text_bbox_in`,
  `parent_id`, and `z_index`;
- every image asset: semantic unit id, source path, placement slot, fitted bbox,
  and uniform contain rule;
- layout QA: text overflow, text-text collision, text on non-decorative images,
  out-of-slide bounds, and parent containment warnings.
- text-on-image is an error by default. Allow it only when the inventory item
  explicitly sets `text_overlay_allowed: true`, for example intentional white
  text on a clean shield, badge, or button asset.

Default text behavior:

- `fit_mode=shrink` unless explicitly disabled.
- Titles, subtitles, headers, pills, chips, tags, and badges default to
  no-wrap; they should shrink before accidental one-character wrapping.
- Body text must wrap naturally at word or phrase boundaries and report
  overflow when estimated content exceeds the inner text box.
- Preserve intentional paragraphs, but do not reproduce accidental OCR line
  breaks. Reject one-character orphan lines.
- Micro labels may go below the ordinary body font floor, but this must remain
  visible in the build report as a warning or consciously accepted exception.

Validation should pass `--build-report` to `validate_semantic_deck.py`. A deck
with a clean media check but missing build-report layout QA is only a structure
draft.

Visual regression is a per-slide gate, not decoration:

- render every slide to PNG/PDF and inspect each one at full size;
- run `compare_render.py` against the reference pages;
- inspect the contact sheet for title wrapping, card text overflow, icon/text
  collisions, lost decorative assets, and broken z-order;
- if the compare status is `REVIEW`, update the inventory/layout rules and
  rebuild rather than accepting the first PPTX.

A contact sheet checks deck-level rhythm, but it is not enough to catch small
wrapping, clipping, or chroma-residue defects.

## Build Rules

- Use native PPT text for all readable text.
- Keep line counts deliberate; do not let PowerPoint create accidental one-character wraps.
- Use `fit_mode=shrink` and role-aware font floors for dense pages; avoid
  solving overflow by silently shrinking ordinary body text into unreadability.
- Use native shapes for cards, panels, frames, shadows, tables, dividers, and simple connectors.
- Insert semantic visuals as independent PNG assets.
- Fit images with uniform contain scaling.
- Never stretch images on one axis.
- In Codex, use `@oai/artifact-tool` from a JavaScript ES module as the default
  manifest-driven builder. Follow
  [artifact-tool-builder.md](artifact-tool-builder.md).
- Use `scripts/build_semantic_deck.py` only as the portable `python-pptx`
  fallback when the Codex presentation runtime is unavailable, and record that
  fallback in the conversion report.
- Use `scripts/validate_semantic_inputs.py` before build; do not wait for PPTX validation to discover missing assets or raw crops.
- Use `build_report.json` as the source of truth for text fitting, collision
  checks, and fitted image positions. In strict mode it must contain matching
  SHA-256 values for the final PPTX, inventory, and manifest.
- Never insert SVG media in a path B final PPTX.
- Never insert the full reference image or near-full-slide reference media in the final deck.
- Do not use generic hand-drawn icons or low-fidelity native shapes as replacements for semantic visuals.

## v4/v5 Gates

The v4/v5 trial succeeded because it passed these gates:

- Generated visual assets were created from reference-aware grids, not drawn as generic placeholders.
- Grids were cut into one transparent PNG per semantic unit.
- Dirty assets were cleaned before insertion.
- Semantic placements were recorded separately from source provenance.
- Text/card/container layers were rebuilt as native PPT objects.
- Render comparison produced contact sheets and diff heatmaps.
- Validation rejected full-slide references, raw crops, SVG media, and manifest/object mismatches.

Do not certify a page as `semantic visual-replica` unless the same gates exist for the page being delivered.

## QA Rules

Validate before handoff:

- PPTX opens and renders.
- Slide count matches the reference.
- No full-slide or near-full-slide reference bitmap is embedded.
- Reference image hashes do not appear in PPTX media.
- No SVG media exists in the final path B PPTX.
- No unregistered or non-PNG file exists under `ppt/media/`.
- Every semantic image object has a manifest record.
- Every `imagegen_asset` or `provided_asset` in inventory has a real asset file.
- Picture objects in PPTX are at least enough to cover manifest placements.
- Text items have visible native PPT text boxes; hidden transparent text over a screenshot is not a completed element rebuild.
- Render previews, contact sheet, and diff heatmaps exist when reference render is available.
- Every slide preview was inspected individually at full size; titles and
  labels do not wrap unexpectedly, and body copy has no one-character orphans.
- Report lists unresolved regions, retained bitmap exceptions, and known limits.

Use the selected builder, `scripts/validate_semantic_deck.py`,
`scripts/compare_render.py`, `scripts/audit_generated_assets.py`, and
`scripts/audit_pptx_editability.py` together. Any failed gate means the result
is not a certified element rebuild.

For a reusable run, add:

```bash
python scripts/validate_semantic_inputs.py --profile full-imagegen --inventory visual_inventory.json --manifest asset_manifest.json --anchors asset_anchors.json --generation-records generation_records.jsonl --require-anchors --stage build
python scripts/audit_generated_assets.py --manifest asset_manifest.json --out reports/asset_audit.json
python scripts/validate_semantic_deck.py --profile full-imagegen --pptx output/reconstructed.pptx --reference reference/page-01.png --forbidden-media-dir reference --forbidden-media-dir reference_crops --manifest asset_manifest.json --inventory visual_inventory.json --generation-records generation_records.jsonl --build-report reports/build_report.json --out reports/validation_report.md
```

## Practical Limits

- Use native PPT shapes for text, cards, tables, lines, connectors, and simple arrows.
- Use independent transparent assets for complex icons, pictograms, illustrations, 3D visuals, UI renders, and stylized arrows.
- Do not promise that SVG imports will remain internally editable in PowerPoint.
- Avoid decomposing one complex icon into many ungrouped shapes unless the user explicitly needs that tradeoff and accepts fragility.
- Keep 10%-15% extra room inside text boxes to absorb PowerPoint font and line-height differences.
- Open the PPTX in the target PowerPoint environment when possible. LibreOffice render is useful for fast iteration, but it is not the final source of truth for Chinese font metrics.
