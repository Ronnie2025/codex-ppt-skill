PYTHON ?= python3
NODE ?= node
SKILL_ROOT := $(abspath $(dir $(lastword $(MAKEFILE_LIST))))
SCRIPTS_DIR := $(SKILL_ROOT)/scripts
DEMO_ROOT := $(SKILL_ROOT)/output/demo

.PHONY: help check release-check metadata-check artifact-template-check pycheck deps-check audit asset-audit fixture-asset-audit pack cut register-assets compare validate semantic-init semantic-preflight strict-preflight build-semantic semantic-test strict strict-validate demo pack-demo cut-demo compare-demo semantic-demo clean-demo

help:
	@echo "Codex PPT Skill shortcuts"
	@echo ""
	@echo "Quality:"
	@echo "  make check"
	@echo "  make pycheck"
	@echo "  make deps-check"
	@echo "  make audit"
	@echo "  make artifact-template-check"
	@echo "  make release-check"
	@echo ""
	@echo "Image deck packaging:"
	@echo "  make pack IMAGES_DIR=./slides OUT_PPTX=./output/deck.pptx PACK_ARGS=\"--contact-sheet ./output/contact-sheet.jpg --export-pdf\""
	@echo ""
	@echo "Semantic asset tools:"
	@echo "  make semantic-init OUT_DIR=./work/semantic REF=./slides/page-01.png"
	@echo "  make semantic-preflight INVENTORY=./visual_inventory.json MANIFEST=./asset_manifest.json ANCHORS=./asset_anchors.json"
	@echo "  make register-assets SPEC=./prompts/generated_assets.json MANIFEST=./asset_manifest.json"
	@echo "  make asset-audit MANIFEST=./asset_manifest.json ASSET_AUDIT_REPORT=./reports/asset_audit.json"
	@echo "  make build-semantic INVENTORY=./visual_inventory.json MANIFEST=./asset_manifest.json OUT_PPTX=./output/reconstructed.pptx LAYOUT_RULES=./layout_rules.json BUILD_REPORT=./reports/build_report.json"
	@echo "  make cut GRID=./output/generated/icons_grid.png ROWS=3 COLS=4 NAMES=a,b,c,d SOURCE_TYPE=imagegen_asset OUT_DIR=./output/assets MANIFEST=./output/asset_manifest.json"
	@echo "  make cut GRID_MANIFEST=./prompts/assets_cycle_1.json OUT_DIR=./assets MANIFEST=./asset_manifest.json"
	@echo "  make compare REF=./output/reference/page-01.png RENDER=./output/render/page-01.png COMPARE_DIR=./output/compare"
	@echo "  make validate PPTX=./output/reconstructed.pptx REF=./output/reference/page-01.png MANIFEST=./output/asset_manifest.json INVENTORY=./output/visual_inventory.json BUILD_REPORT=./reports/build_report.json REPORT=./output/validation_report.md"
	@echo "  make strict INVENTORY=./visual_inventory.json MANIFEST=./asset_manifest.json ANCHORS=./asset_anchors.json GENERATION_RECORDS=./generation_records.jsonl FORBIDDEN_MEDIA_DIRS='./reference ./reference_crops' PPTX=./output/reconstructed.pptx BUILD_REPORT=./reports/build_report.json REPORT=./reports/validation.md"
	@echo ""
	@echo "Local demos:"
	@echo "  make demo"
	@echo "  make pack-demo"
	@echo "  make cut-demo"
	@echo "  make compare-demo"
	@echo "  make semantic-test"

pycheck:
	$(PYTHON) -m py_compile $(wildcard $(SCRIPTS_DIR)/*.py)

deps-check:
	$(PYTHON) -c "import PIL, pptx, yaml; print('Runtime dependencies available.')"

metadata-check:
	$(PYTHON) -c "from pathlib import Path; import yaml; p=Path('$(SKILL_ROOT)/agents/openai.yaml'); d=yaml.safe_load(p.read_text(encoding='utf-8')); i=d.get('interface', {}); required=('display_name','short_description','default_prompt'); missing=[k for k in required if not isinstance(i.get(k), str) or not i[k].strip()]; assert not missing, f'openai.yaml missing interface fields: {missing}'; assert 'imagegen-scene-ppt' in i['default_prompt'], 'default_prompt must invoke the single skill'; print('OpenAI interface metadata passed.')"

artifact-template-check:
	$(NODE) --check $(SKILL_ROOT)/templates/build-artifact-deck.example.mjs

audit:
	$(PYTHON) $(SCRIPTS_DIR)/audit_public_skill.py --root "$(SKILL_ROOT)"

check: pycheck deps-check metadata-check audit

release-check: check artifact-template-check semantic-test fixture-asset-audit

fixture-asset-audit:
	$(PYTHON) $(SCRIPTS_DIR)/audit_generated_assets.py --manifest "$(SKILL_ROOT)/tests/fixtures/full_imagegen/asset_manifest.json"

pack:
	@test -n "$(IMAGES_DIR)" || (echo "IMAGES_DIR is required" && exit 2)
	@test -n "$(OUT_PPTX)" || (echo "OUT_PPTX is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/package_image_deck.py --images-dir "$(IMAGES_DIR)" --out-pptx "$(OUT_PPTX)" $(PACK_ARGS)

semantic-init:
	@test -n "$(OUT_DIR)" || (echo "OUT_DIR is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/init_semantic_project.py --out-dir "$(OUT_DIR)" $(if $(REF),--reference "$(REF)",) $(if $(FORCE),--force,)

semantic-preflight:
	@test -n "$(INVENTORY)" || (echo "INVENTORY is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/validate_semantic_inputs.py --inventory "$(INVENTORY)" $(if $(MANIFEST),--manifest "$(MANIFEST)",) $(if $(ANCHORS),--anchors "$(ANCHORS)",) $(if $(GENERATION_RECORDS),--generation-records "$(GENERATION_RECORDS)",) $(if $(REQUIRE_ANCHORS),--require-anchors,) $(if $(STAGE),--stage "$(STAGE)",--stage build) $(if $(PREFLIGHT_REPORT),--out "$(PREFLIGHT_REPORT)",)

strict-preflight:
	@test -n "$(INVENTORY)" || (echo "INVENTORY is required" && exit 2)
	@test -n "$(MANIFEST)" || (echo "MANIFEST is required" && exit 2)
	@test -n "$(ANCHORS)" || (echo "ANCHORS is required" && exit 2)
	@test -n "$(GENERATION_RECORDS)" || (echo "GENERATION_RECORDS is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/validate_semantic_inputs.py --profile full-imagegen --inventory "$(INVENTORY)" --manifest "$(MANIFEST)" --anchors "$(ANCHORS)" --generation-records "$(GENERATION_RECORDS)" --require-anchors --stage build $(if $(PREFLIGHT_REPORT),--out "$(PREFLIGHT_REPORT)",)

build-semantic:
	@test -n "$(INVENTORY)" || (echo "INVENTORY is required" && exit 2)
	@test -n "$(MANIFEST)" || (echo "MANIFEST is required" && exit 2)
	@test -n "$(OUT_PPTX)" || (echo "OUT_PPTX is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/build_semantic_deck.py --inventory "$(INVENTORY)" --manifest "$(MANIFEST)" --out-pptx "$(OUT_PPTX)" $(if $(BASE_DIR),--base-dir "$(BASE_DIR)",) $(if $(LAYOUT_RULES),--layout-rules "$(LAYOUT_RULES)",) $(if $(BUILD_REPORT),--report "$(BUILD_REPORT)",)

cut:
	@test -n "$(OUT_DIR)" || (echo "OUT_DIR is required" && exit 2)
	@if [ -n "$(GRID_MANIFEST)" ]; then \
		$(PYTHON) $(SCRIPTS_DIR)/grid_cut.py --grid-manifest "$(GRID_MANIFEST)" --out-dir "$(OUT_DIR)" $(if $(MANIFEST),--manifest-out "$(MANIFEST)",); \
	else \
		test -n "$(GRID)" || (echo "GRID is required" && exit 2); \
		test -n "$(ROWS)" || (echo "ROWS is required" && exit 2); \
		test -n "$(COLS)" || (echo "COLS is required" && exit 2); \
		test -n "$(NAMES)" || (echo "NAMES is required" && exit 2); \
		test -n "$(SOURCE_TYPE)" || (echo "SOURCE_TYPE is required for direct grid mode" && exit 2); \
		$(PYTHON) $(SCRIPTS_DIR)/grid_cut.py --grid "$(GRID)" --rows "$(ROWS)" --cols "$(COLS)" --names "$(NAMES)" --source-type "$(SOURCE_TYPE)" --out-dir "$(OUT_DIR)" $(if $(MANIFEST),--manifest-out "$(MANIFEST)",); \
	fi

register-assets:
	@test -n "$(SPEC)" || (echo "SPEC is required" && exit 2)
	@test -n "$(MANIFEST)" || (echo "MANIFEST is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/register_generated_assets.py --spec "$(SPEC)" --manifest-out "$(MANIFEST)" $(if $(REPLACE),--replace,)

asset-audit:
	@test -n "$(MANIFEST)" || (echo "MANIFEST is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/audit_generated_assets.py --manifest "$(MANIFEST)" $(if $(ASSET_AUDIT_REPORT),--out "$(ASSET_AUDIT_REPORT)",)

compare:
	@test -n "$(REF)" || (echo "REF is required" && exit 2)
	@test -n "$(RENDER)" || (echo "RENDER is required" && exit 2)
	@test -n "$(COMPARE_DIR)" || (echo "COMPARE_DIR is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/compare_render.py --reference "$(REF)" --render "$(RENDER)" --out-dir "$(COMPARE_DIR)"

validate:
	@test -n "$(PPTX)" || (echo "PPTX is required" && exit 2)
	@test -n "$(REPORT)" || (echo "REPORT is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/validate_semantic_deck.py --pptx "$(PPTX)" $(if $(REF),--reference "$(REF)",) $(if $(MANIFEST),--manifest "$(MANIFEST)",) $(if $(INVENTORY),--inventory "$(INVENTORY)",) $(if $(GENERATION_RECORDS),--generation-records "$(GENERATION_RECORDS)",) $(if $(BUILD_REPORT),--build-report "$(BUILD_REPORT)",) $(if $(FULL_SLIDE_SIZE),--full-slide-size "$(FULL_SLIDE_SIZE)",) --out "$(REPORT)"

strict-validate:
	@test -n "$(PPTX)" || (echo "PPTX is required" && exit 2)
	@test -n "$(MANIFEST)" || (echo "MANIFEST is required" && exit 2)
	@test -n "$(INVENTORY)" || (echo "INVENTORY is required" && exit 2)
	@test -n "$(GENERATION_RECORDS)" || (echo "GENERATION_RECORDS is required" && exit 2)
	@test -n "$(BUILD_REPORT)" || (echo "BUILD_REPORT is required" && exit 2)
	@test -n "$(REPORT)" || (echo "REPORT is required" && exit 2)
	$(PYTHON) $(SCRIPTS_DIR)/validate_semantic_deck.py --profile full-imagegen --pptx "$(PPTX)" $(if $(REF),--reference "$(REF)",) $(foreach dir,$(FORBIDDEN_MEDIA_DIRS),--forbidden-media-dir "$(dir)") --manifest "$(MANIFEST)" --inventory "$(INVENTORY)" --generation-records "$(GENERATION_RECORDS)" --build-report "$(BUILD_REPORT)" $(if $(FULL_SLIDE_SIZE),--full-slide-size "$(FULL_SLIDE_SIZE)",) --out "$(REPORT)"
	$(PYTHON) $(SCRIPTS_DIR)/audit_pptx_editability.py "$(PPTX)" $(if $(EDITABILITY_REPORT),--json "$(EDITABILITY_REPORT)",)

strict: strict-preflight asset-audit strict-validate

semantic-test:
	$(PYTHON) $(SKILL_ROOT)/tests/test_semantic_workflow.py

demo: pack-demo cut-demo compare-demo semantic-demo

pack-demo:
	$(PYTHON) -c "from pathlib import Path; import shutil; p=Path('$(DEMO_ROOT)/pack'); shutil.rmtree(p) if p.exists() else None"
	mkdir -p "$(DEMO_ROOT)/pack/input"
	cp "$(SKILL_ROOT)/assets/examples/01-risk-evolution.png" "$(DEMO_ROOT)/pack/input/slide-01.png"
	cp "$(SKILL_ROOT)/assets/examples/04-evaluation-system.png" "$(DEMO_ROOT)/pack/input/slide-02.png"
	$(PYTHON) $(SCRIPTS_DIR)/package_image_deck.py --images-dir "$(DEMO_ROOT)/pack/input" --out-pptx "$(DEMO_ROOT)/pack/demo-image-deck.pptx" --contact-sheet "$(DEMO_ROOT)/pack/contact-sheet.jpg" --slide-count 2

cut-demo:
	$(PYTHON) -c "from pathlib import Path; import shutil; p=Path('$(DEMO_ROOT)/cut'); shutil.rmtree(p) if p.exists() else None"
	mkdir -p "$(DEMO_ROOT)/cut"
	$(PYTHON) -c "from PIL import Image, ImageDraw; p='$(DEMO_ROOT)/cut/demo-grid.png'; img=Image.new('RGBA',(800,400),(0,255,0,255)); d=ImageDraw.Draw(img); d.ellipse((90,70,250,230),fill=(25,112,210,255)); d.rounded_rectangle((500,70,660,230),radius=28,fill=(235,64,52,255)); d.polygon([(180,305),(255,345),(180,385)],fill=(25,112,210,255)); d.rounded_rectangle((510,300,650,380),radius=18,fill=(35,190,120,255)); img.save(p)"
	$(PYTHON) $(SCRIPTS_DIR)/grid_cut.py --grid "$(DEMO_ROOT)/cut/demo-grid.png" --rows 2 --cols 2 --names demo_circle,demo_square,demo_arrow,demo_pill --source-type provided_asset --out-dir "$(DEMO_ROOT)/cut/assets" --manifest-out "$(DEMO_ROOT)/cut/asset_manifest.json"

compare-demo:
	$(PYTHON) -c "from pathlib import Path; import shutil; p=Path('$(DEMO_ROOT)/compare'); shutil.rmtree(p) if p.exists() else None"
	$(PYTHON) $(SCRIPTS_DIR)/compare_render.py --reference "$(SKILL_ROOT)/assets/examples/01-risk-evolution.png" --render "$(SKILL_ROOT)/assets/examples/01-risk-evolution.png" --out-dir "$(DEMO_ROOT)/compare"

semantic-demo:
	$(PYTHON) -c "from pathlib import Path; import shutil; p=Path('$(DEMO_ROOT)/semantic'); shutil.rmtree(p) if p.exists() else None"
	mkdir -p "$(DEMO_ROOT)/semantic"
	$(PYTHON) $(SCRIPTS_DIR)/validate_semantic_inputs.py --inventory "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/visual_inventory.json" --manifest "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/asset_manifest.json" --stage build --out "$(DEMO_ROOT)/semantic/preflight.json"
	$(PYTHON) $(SCRIPTS_DIR)/build_semantic_deck.py --inventory "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/visual_inventory.json" --manifest "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/asset_manifest.json" --base-dir "$(SKILL_ROOT)/tests/fixtures/semantic_minimal" --out-pptx "$(DEMO_ROOT)/semantic/reconstructed.pptx" --report "$(DEMO_ROOT)/semantic/build_report.json"
	$(PYTHON) $(SCRIPTS_DIR)/audit_pptx_editability.py "$(DEMO_ROOT)/semantic/reconstructed.pptx" --json "$(DEMO_ROOT)/semantic/editability_audit.json"
	$(PYTHON) $(SCRIPTS_DIR)/validate_semantic_deck.py --pptx "$(DEMO_ROOT)/semantic/reconstructed.pptx" --reference "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/reference/page-01.png" --manifest "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/asset_manifest.json" --inventory "$(SKILL_ROOT)/tests/fixtures/semantic_minimal/visual_inventory.json" --full-slide-size 1920x1080 --out "$(DEMO_ROOT)/semantic/validation_report.md"

clean-demo:
	$(PYTHON) -c "from pathlib import Path; import shutil; p=Path('$(DEMO_ROOT)'); shutil.rmtree(p) if p.exists() else None"
