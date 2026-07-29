# Artifact Tool Builder for Path B

This repository has one skill, `imagegen-scene-ppt`. Inside that skill, strict
Path B separates **asset production** from **deck construction**:

- Codex `imagegen` regenerates every semantic visual.
- `@oai/artifact-tool` is the default Codex builder for editable PPT text,
  native layout objects, and independently selectable PNG assets.
- `python-pptx` remains a portable fallback for environments that do not expose
  the Codex presentation runtime.

The builder choice never relaxes the asset provenance rules. A reference page
or a crop may guide image generation, but neither may be inserted into the final
PPTX.

## Default Codex Route

When running inside Codex:

1. Use the installed `Presentations` skill and read its Artifact Tool quick
   start and API reference.
2. Create a writable temporary workspace for the run.
3. Initialize that workspace with the setup helper supplied by the
   `Presentations` skill.
4. Write the builder as a JavaScript ES module (`.mjs`), with no TypeScript-only
   syntax.
5. Import `Presentation` and `PresentationFile` from `@oai/artifact-tool`.
6. Build from `visual_inventory.json`, `asset_manifest.json`, and
   `asset_anchors.json`.
7. Export one PNG and one layout JSON for every slide, a deck montage, and the
   final PPTX.

The repository template
[`templates/build-artifact-deck.example.mjs`](../templates/build-artifact-deck.example.mjs)
shows the minimum object mapping. Copy it into the prepared temporary
workspace and adapt it to the current inventory; do not treat it as a visual
template. Its generated `build_report.json` intentionally starts with
`layout_qa.status: REVIEW_REQUIRED`; set it to `PASS` only after the per-slide
full-size review and any layout findings are resolved. The report binds the
PPTX, inventory, and manifest by SHA-256 so a stale report cannot certify a
deck that was edited after QA.

## Object Mapping

| Inventory class | Artifact Tool object | Rule |
|---|---|---|
| `text` | native textbox | Readable text stays editable and visible |
| `layout_native` | native shape | Cards, panels, dividers, frames, and simple containers |
| `line_native` | native connector/line | Keep ordinary structural connectors behind nodes |
| `imagegen_asset` | byte-backed PNG image | One semantic unit per selectable image object |

Assign a stable `name` derived from each inventory `id`. Preserve `z_index`
ordering. Convert pixel bboxes to the presentation coordinate system once and
use uniform contain fitting for semantic PNGs. Never stretch an image on only
one axis.

## Natural Text Layout

The reference bitmap is not a license to hard-code awkward line breaks.
Reconstruct the intended reading:

- preserve explicit paragraph breaks;
- allow body text to wrap naturally at word or phrase boundaries;
- keep titles, chips, labels, and short callouts on one line when that is the
  original intent;
- shorten copy or widen the box before shrinking ordinary body text;
- reject one-character orphan lines and accidental title wrapping;
- keep 10%-15% spare height for PowerPoint font-metric differences.

Rendered output is the source of truth. Layout JSON and fit estimates help find
problems, but they do not replace full-size visual inspection.

## Per-Slide QA Gate

Do not wait until the entire deck is built. For every slide:

1. Confirm every semantic visual has a manifest entry with
   `source_type: imagegen_asset`, a prompt id, generated-output hash, final
   asset hash, and a matching anchor.
2. Run the strict input preflight.
3. Build and export that slide.
4. Inspect its PNG at full size for text wrapping, clipping, asset residue,
   incorrect z-order, and visual mismatch.
5. Compare against the reference page.
6. Fix the inventory, prompt, asset, or layout and repeat until the page passes.

After all pages pass, rebuild the complete deck and run:

```bash
make strict \
  INVENTORY=work/visual_inventory.json \
  MANIFEST=work/asset_manifest.json \
  ANCHORS=work/asset_anchors.json \
  GENERATION_RECORDS=work/generation_records.jsonl \
  FORBIDDEN_MEDIA_DIRS="work/reference work/reference_crops" \
  PPTX=output/reconstructed.pptx \
  BUILD_REPORT=reports/build_report.json \
  REPORT=reports/validation.md
```

`make strict` applies the `full-imagegen` profile, audits final PNG assets, runs
deck validation, and checks practical editability.

## Portable Fallback

Outside Codex, or when the Artifact Tool runtime is genuinely unavailable, use
the repository's Python builder:

```bash
make build-semantic \
  INVENTORY=work/visual_inventory.json \
  MANIFEST=work/asset_manifest.json \
  ANCHORS=work/asset_anchors.json \
  OUT_PPTX=output/reconstructed.pptx \
  LAYOUT_RULES=work/layout_rules.json \
  BUILD_REPORT=reports/build_report.json
```

Record the fallback in `conversion_report.md`. The output may still pass the
strict imagegen provenance gate, but the builder is reported as
`python-pptx portable fallback`, not as the Codex Artifact Tool route.

LibreOffice, PowerPoint, and similar applications are render-QA tools only.
They must not be used to create substitute image assets.
