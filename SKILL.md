---
name: cad-vision-verify
description: |
  CAD 模型视觉验证与参数诊断。对比模型截图与参考图，输出偶合度评分 + 根因诊断 + 修复路由。
  三模式自动降级：Claude Vision -> OpenCV -> 人工并排。
  触发词：「视觉验证」「比对参考图」「检查模型」「Layer 2」
  「看起来对不对」「验证截图」「visual verify」「compare reference」
---

# CAD Vision Verify

CAD 模型视觉验证与参数诊断 skill。对比模型截图与参考图，输出偶合度评分、根因诊断和修复路由。

---

## When to Activate

- 用户说「视觉验证」「比对参考图」「检查模型」「看起来对不对」
- build123d-cad 的 Step R4 建模完成后自动调用
- 用户提供参考图 + 模型截图，要求比对
- 英文: "visual verify", "compare reference", "check model", "vision check"

---

## Dependencies

| Dependency | Required? | Purpose |
|---|:---:|---|
| PyYAML | Required | Parse contract.yaml |
| Anthropic SDK | Optional | ai_vision mode (highest accuracy) |
| OpenCV (cv2) | Optional | opencv mode (medium accuracy) |
| Pillow (PIL) | Optional | manual mode (side-by-side images) |
| OCP CAD Viewer | Optional | Auto-screenshot generation |

All optional deps missing -> degrades to skip mode.

---

## Workflow Protocol

```
Step 1: Input Check
  Standard-part mode (bearings, servos, etc.):
    - Have solid + YAML spec? -> standard-part mode (no reference images needed)
    - Call verify_standard_part(solid, slug, model, yaml_path, verify_temp)

  Classic mode (custom parts):
    - contract.yaml exists? -> Full mode (L1+L2+diagnosis)
    - No contract but reference images? -> Visual-only mode (L2 only)
    - Nothing available? -> Prompt user to provide inputs

Step 2: Environment Probe + Mode Decision
  - Probe Vision API -> ai_vision (best)
  - Check OpenCV -> opencv (fallback)
  - Check PIL -> manual (fallback)
  - Nothing -> skip
  Output: "Current mode: ai_vision / opencv / manual / skip / standard-part"

Step 3: Screenshot Capture
  - OCP running -> Auto-capture 7 standard views (STANDARD_VIEWS list)
    - Simple solid: 1.2s delay per view
    - Compound (10+ children): 2.5s delay per view
  - OCP not running -> SKIP screenshots (standard-part mode degrades gracefully)

Step 4: Run Comparison -> Output scored report

Step 5: Verdict
  - PASS (avg >= 80) -> Report result, done
  - WARN (avg 60-79) -> List issues, user decides
  - FAIL (avg < 60) -> Enter Step 6

Step 6: Root Cause Diagnosis -> max 3 issues, S-first
  - Root cause C (code error) -> "Suggest: modify code variable xxx"
  - Root cause B (contract error) -> "Suggest: modify contract.yaml xxx"
  - Root cause A (data source error) -> "Needs manual: params.md value xxx may be inaccurate"
  Fix order: S (<5min) > M (<30min) > L (>30min)
```

---

## Invocation Modes

### Mode 1: Standard-part (no reference images)
Triggered when solid is a standard component (bearing, servo, etc.) with a YAML spec.

```python
from verify_loop import verify_standard_part

result = verify_standard_part(
    solid=my_bearing,        # build123d Compound/Solid
    slug="ball_bearing",     # factory slug
    model="608ZZ",           # model key in YAML
    yaml_path="bearings.yaml",
    verify_temp="./verify_temp",
    cache_verify_result=None,  # optional: from verify_cache.py
)
```

Flow: YAML → auto_contract → compound_check → 7-view screenshots → AI Vision (spec-driven) → report

**verify_temp convention**: `./verify_temp/` at the caller project root; auto-gitignored.
Session dirs: `verify_temp/<YYYY-MM-DD_HHMMSS>_<slug>_<model>/`

### Mode 2: Classic (with reference images)
For custom parts. Pass solid + contract.yaml + ref_dir.

```python
result = verify(solid, contract, ref_dir, output_dir, mode="auto")
```

### Mode 3: CLI standard-part

```bash
python3 scripts/verify_loop.py \
  --mode standard-part \
  --slug ball_bearing \
  --model 608ZZ \
  --yaml path/to/bearings.yaml \
  --verify-temp ./verify_temp \
  [--cache-verify-result cache.json] \
  [--json]
```

---

## Comparison Modes

### standard-part (AI Vision + YAML spec — no reference images)
- Reads d/D/B dimensions and appearance from YAML spec via `auto_contract()`
- Sends 7-view screenshots + spec context to Claude Vision
- Evaluates whether model matches known dimensions and appearance
- Returns `{overall_score, issues[max 3], per_view}`
- Each issue has `fix_size` (S/M/L) and actionable `fix_action` (e.g. `"bearings.yaml: 608ZZ.D: 19.7→22.0"`)
- Also runs `check_compound()` to validate Compound sub-components

### ai_vision (Claude Vision API — needs reference images)
- Sends reference + model screenshot to Claude with structured prompt
- Claude outputs JSON with per-feature shape/position/size match scores
- Highest accuracy: understands semantics, detects missing features

### opencv (OpenCV contour matching)
- Weighted score: area_ratio(25%) + hu_moment(35%) + centroid(20%) + feature_count(20%)
- No API needed, fully local
- Limited: only compares outer contours

### manual (side-by-side images)
- Generates compare_{VIEW}.png with reference left, model right
- Returns MANUAL_REVIEW verdict for human inspection

---

## Root Cause Classification

| Root Cause | Meaning | Auto-fixable? | Fix Target |
|:---:|---|:---:|---|
| A | Data source error | No | params.md values |
| B | Contract error | Yes | contract.yaml constraints |
| C | Code error | Yes | Modeling code |

Key insight: Layer 2 FAIL but Layer 1 PASS -> likely root cause A or B.

---

## Fix Loop Limits

| Layer | Max Rounds |
|---|:---:|
| Layer 1 auto-fix | 3 |
| Layer 2 visual fix | 2 |
| Cross-layer feedback | 2 |
| **Total** | **<= 5** |

Exceeds limit -> output diagnosis report, hand to human.

---

## Issue Quantification

All verification issues are capped at **3 per cycle** and sorted **S-first**:

| fix_size | Time budget | Examples |
|:---:|---|---|
| S | < 5 min | Single YAML value change, constant tweak |
| M | < 30 min | Single function/logic change |
| L | > 30 min | Structural change, new module |

`fix_action` format: `"<file>: <param>: <old>→<new>"` e.g. `"bearings.yaml: 608ZZ.D: 19.7→22.0"`

### verify_cache integration

Pass optional `cache_verify_result` dict from `verify_cache.py`:

| Cache result | Effect |
|---|---|
| `L2 == "FAIL"` | Force FAIL (geometry authoritative) |
| `L2 == "PASS"` | +10 score bonus |
| `L3 == "PASS"` | +5 additional bonus |

---

## Scripts

| Script | Purpose | CLI Usage |
|---|---|---|
| `vision_probe.py` | Probe Vision API support | `python3 scripts/vision_probe.py` |
| `screenshot.py` | Generate 7-view screenshots | `python3 scripts/screenshot.py --output-dir out/` |
| `multi_view.py` | 7-view screenshots → verify_temp | `python3 scripts/multi_view.py --slug ball_bearing --model 608ZZ` |
| `compound_check.py` | Validate Compound sub-components | `python3 scripts/compound_check.py` (dev use) |
| `auto_contract.py` | Generate contract from YAML spec | `python3 scripts/auto_contract.py` (dev use) |
| `compare.py` | Run comparison (4 modes) | `python3 scripts/compare.py --contract c.yaml --ref-dir refs/ --output-dir out/` |
| `diagnose.py` | Diagnose failures | `python3 scripts/diagnose.py --l1-result l1.json --l2-result l2.json --contract c.yaml` |
| `verify_loop.py` | Full verification loop | `python3 scripts/verify_loop.py --contract c.yaml --ref-dir refs/ --output-dir out/` |
| `verify_loop.py` | Standard-part mode | `python3 scripts/verify_loop.py --mode standard-part --slug ball_bearing --model 608ZZ --yaml bearings.yaml` |

---

## Reference Documents

- Design spec: `docs/superpowers/specs/2026-04-16-cad-vision-verify-design.md`
- Layer 2 visual spec: `build123d-cad/references/verify/layer2-visual.md`
- Feedback diagnosis spec: `build123d-cad/references/verify/feedback-diagnosis.md`
- Constraint types: `references/constraint-types.md`
- Example report: `references/examples/k70-report.json`
