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
  - contract.yaml exists? -> Full mode (L1+L2+diagnosis)
  - No contract but reference images? -> Visual-only mode (L2 only)
  - Nothing available? -> Prompt user to provide inputs

Step 2: Environment Probe + Mode Decision
  - Probe Vision API -> ai_vision (best)
  - Check OpenCV -> opencv (fallback)
  - Check PIL -> manual (fallback)
  - Nothing -> skip
  Output: "Current mode: ai_vision / opencv / manual / skip"

Step 3: Screenshot Capture
  - OCP running -> Auto-capture 7 standard views
  - OCP not running -> Ask user for screenshot paths

Step 4: Run Comparison -> Output scored report

Step 5: Verdict
  - PASS (avg >= 80) -> Report result, done
  - WARN (avg 60-79) -> List issues, user decides
  - FAIL (avg < 60) -> Enter Step 6

Step 6: Root Cause Diagnosis -> Output diagnosis report
  - Root cause C (code error) -> "Suggest: modify code variable xxx"
  - Root cause B (contract error) -> "Suggest: modify contract.yaml xxx"
  - Root cause A (data source error) -> "Needs manual: params.md value xxx may be inaccurate"
```

---

## Two Invocation Modes

### Mode 1: Called by build123d-cad (embedded in workflow)

build123d-cad Step R4 passes: solid object, contract.yaml, ref_dir.
Skill returns: verdict + diagnoses list.
build123d-cad routes fix based on root cause.

### Mode 2: User triggers directly (standalone)

User provides: model screenshots + reference images + contract.yaml (optional).
Skill runs comparison independently.
Without contract, degrades to visual-only (no root cause diagnosis).

---

## Comparison Modes

### ai_vision (Claude Vision API)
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

## Scripts

| Script | Purpose | CLI Usage |
|---|---|---|
| `vision_probe.py` | Probe Vision API support | `python3 scripts/vision_probe.py` |
| `screenshot.py` | Generate 7-view screenshots | `python3 scripts/screenshot.py --output-dir out/` |
| `compare.py` | Run comparison (3 modes) | `python3 scripts/compare.py --contract c.yaml --ref-dir refs/ --output-dir out/` |
| `diagnose.py` | Diagnose failures | `python3 scripts/diagnose.py --l1-result l1.json --l2-result l2.json --contract c.yaml` |
| `verify_loop.py` | Full verification loop | `python3 scripts/verify_loop.py --contract c.yaml --ref-dir refs/ --output-dir out/` |

---

## Reference Documents

- Design spec: `docs/superpowers/specs/2026-04-16-cad-vision-verify-design.md`
- Layer 2 visual spec: `build123d-cad/references/verify/layer2-visual.md`
- Feedback diagnosis spec: `build123d-cad/references/verify/feedback-diagnosis.md`
- Constraint types: `references/constraint-types.md`
- Example report: `references/examples/k70-report.json`
