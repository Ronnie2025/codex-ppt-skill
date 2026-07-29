import fs from "node:fs/promises";
import path from "node:path";
import { createHash } from "node:crypto";
import { Presentation, PresentationFile } from "@oai/artifact-tool";

const [inventoryArg, manifestArg, outArg, renderArg = "render", reportArg] =
  process.argv.slice(2);

if (!inventoryArg || !manifestArg || !outArg) {
  throw new Error(
    "usage: node build-artifact-deck.example.mjs INVENTORY MANIFEST OUT_PPTX [RENDER_DIR] [BUILD_REPORT]",
  );
}

const inventoryPath = path.resolve(inventoryArg);
const manifestPath = path.resolve(manifestArg);
const outPath = path.resolve(outArg);
const renderDir = path.resolve(renderArg);
const reportPath = path.resolve(
  reportArg ?? path.join(path.dirname(outPath), "build_report.json"),
);
const inventory = JSON.parse(await fs.readFile(inventoryPath, "utf8"));
const manifest = JSON.parse(await fs.readFile(manifestPath, "utf8"));
const manifestById = new Map(
  manifest.map((item) => [item.semantic_unit_id, item]),
);
const [slideWidth, slideHeight] = inventory.slide_size_px ?? [1920, 1080];
const presentation = Presentation.create({
  slideSize: { width: slideWidth, height: slideHeight },
});
const textPlacements = [];
const nativeLayoutPlacements = [];
const assetPlacements = [];
const layoutExports = [];

function color(value, fallback = "none") {
  if (!value) return fallback;
  return value.startsWith("#") ? value : `#${value}`;
}

function position(item) {
  const [left, top, width, height] = item.bbox_px;
  return { left, top, width, height };
}

function shapeGeometry(item) {
  const value = item.geometry ?? item.shape ?? "rect";
  return (
    {
      rectangle: "rect",
      round_rect: "roundRect",
      rounded_rectangle: "roundRect",
    }[value] ?? value
  );
}

async function imageBytes(filePath) {
  const bytes = await fs.readFile(filePath);
  return bytes.buffer.slice(
    bytes.byteOffset,
    bytes.byteOffset + bytes.byteLength,
  );
}

async function sha256File(filePath) {
  const bytes = await fs.readFile(filePath);
  return createHash("sha256").update(bytes).digest("hex");
}

const sourceSlides = inventory.slides ?? [
  { slide: 1, items: inventory.items ?? [] },
];

for (const [slideIndex, sourceSlide] of sourceSlides.entries()) {
  const slide = presentation.slides.add();
  slide.background.fill = color(sourceSlide.background, "#FFFFFF");
  const items = [...(sourceSlide.items ?? [])].sort(
    (a, b) => (a.z_index ?? 0) - (b.z_index ?? 0),
  );

  for (const item of items) {
    if (item.class === "text") {
      const shape = slide.shapes.add({
        geometry: "textbox",
        name: item.id,
        position: position(item),
        fill: "none",
        line: { style: "solid", fill: "none", width: 0 },
      });
      shape.text = Array.isArray(item.manual_lines)
        ? item.manual_lines.join("\n")
        : item.text ?? "";
      shape.text.style = {
        fontSize: item.font_size ?? 20,
        fontFamily: item.font_face ?? inventory.font_face,
        bold: Boolean(item.bold),
        color: color(item.color, "#111827"),
        alignment: item.align ?? "left",
      };
      textPlacements.push({
        id: item.id,
        slide: sourceSlide.slide ?? slideIndex + 1,
        text: item.text ?? "",
        bbox_px: item.bbox_px,
        font_size: item.font_size ?? 20,
        effective_font_size: item.font_size ?? 20,
        fit_mode: item.fit_mode ?? "natural-wrap",
        parent_id: item.parent_id ?? null,
        z_index: item.z_index ?? 0,
      });
      continue;
    }

    if (item.class === "layout_native") {
      slide.shapes.add({
        geometry: shapeGeometry(item),
        name: item.id,
        position: position(item),
        fill: color(item.fill, "none"),
        line: {
          style: "solid",
          fill: color(item.line, "none"),
          width: item.line_width ?? 0,
        },
      });
      nativeLayoutPlacements.push({
        id: item.id,
        slide: sourceSlide.slide ?? slideIndex + 1,
        bbox_px: item.bbox_px,
        z_index: item.z_index ?? 0,
      });
      continue;
    }

    if (
      item.class === "line_native" ||
      item.class === "connector_native"
    ) {
      slide.shapes.add({
        geometry: "line",
        name: item.id,
        position: position(item),
        fill: "none",
        line: {
          style: item.line_style ?? "solid",
          fill: color(item.line, "#64748B"),
          width: item.line_width ?? 2,
        },
      });
      nativeLayoutPlacements.push({
        id: item.id,
        slide: sourceSlide.slide ?? slideIndex + 1,
        bbox_px: item.bbox_px,
        z_index: item.z_index ?? 0,
        shape: "line",
      });
      continue;
    }

    if (item.class === "imagegen_asset") {
      const record = manifestById.get(item.id);
      if (!record) throw new Error(`missing manifest entry: ${item.id}`);
      if (record.source_type !== "imagegen_asset") {
        throw new Error(`non-imagegen source in strict build: ${item.id}`);
      }
      const assetPath = path.resolve(
        path.dirname(manifestPath),
        record.asset_path,
      );
      slide.images.add({
        name: item.id,
        blob: await imageBytes(assetPath),
        contentType: "image/png",
        alt: item.alt ?? item.id,
        fit: "contain",
        position: position(item),
      });
      assetPlacements.push({
        semantic_unit_id: item.id,
        slide: sourceSlide.slide ?? slideIndex + 1,
        asset_path: assetPath,
        slot_px: item.bbox_px,
        z_index: item.z_index ?? 0,
      });
      continue;
    }

    throw new Error(`unsupported inventory class for ${item.id}: ${item.class}`);
  }
}

await fs.mkdir(path.dirname(outPath), { recursive: true });
await fs.mkdir(renderDir, { recursive: true });

for (const [index, slide] of presentation.slides.items.entries()) {
  const stem = `slide-${String(index + 1).padStart(2, "0")}`;
  const png = await presentation.export({ slide, format: "png", scale: 1 });
  await fs.writeFile(
    path.join(renderDir, `${stem}.png`),
    new Uint8Array(await png.arrayBuffer()),
  );
  const layout = await slide.export({ format: "layout" });
  layoutExports.push(path.join(renderDir, `${stem}.layout.json`));
  await fs.writeFile(
    path.join(renderDir, `${stem}.layout.json`),
    await layout.text(),
  );
}

const montage = await presentation.export({
  format: "webp",
  montage: true,
  scale: 1,
});
await fs.writeFile(
  path.join(renderDir, "deck-montage.webp"),
  new Uint8Array(await montage.arrayBuffer()),
);

const pptx = await PresentationFile.exportPptx(presentation);
await pptx.save(outPath);

const buildReport = {
  builder: "@oai/artifact-tool",
  pptx: outPath,
  pptx_sha256: await sha256File(outPath),
  inventory_sha256: await sha256File(inventoryPath),
  manifest_sha256: await sha256File(manifestPath),
  slide_count: sourceSlides.length,
  text_objects: textPlacements.length,
  native_layout_objects: nativeLayoutPlacements.length,
  asset_objects: assetPlacements.length,
  text_placements: textPlacements,
  native_layout_placements: nativeLayoutPlacements,
  asset_placements: assetPlacements,
  layout_exports: layoutExports,
  layout_qa: {
    status: "REVIEW_REQUIRED",
    error_count: 0,
    warning_count: 1,
    errors: [],
    warnings: [
      {
        type: "manual_full_size_review_required",
        message:
          "Inspect every rendered PNG and layout JSON, then set layout_qa.status to PASS only after resolving all issues.",
      },
    ],
  },
};
await fs.mkdir(path.dirname(reportPath), { recursive: true });
await fs.writeFile(reportPath, `${JSON.stringify(buildReport, null, 2)}\n`);
