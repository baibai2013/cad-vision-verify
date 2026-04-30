English | [中文](README.md)

# cad-vision-verify

CAD model visual verification and parameter diagnosis. Compares model screenshots against reference images, outputs a match score, root-cause diagnosis, and repair routing.

## Features

- **Visual comparison**: CAD model screenshot vs reference image (product photo) — outputs a structured deviation report
- **Root-cause diagnosis**: determines whether the deviation originates from the data source (A), the contract (B), or the code (C), and provides a repair route
- **Auto-fallback**: automatically selects the best comparison backend based on the environment

## Comparison Modes (auto-fallback chain)

| Priority | Mode | Dependency | Precision |
|:---:|------|------|:---:|
| 1 | `ai_vision` | Anthropic Vision API | High |
| 2 | `opencv` | OpenCV (cv2) | Medium |
| 3 | `manual` | Pillow (PIL) | Manual |
| 4 | `skip` | None | — |

## File Structure

```
cad-vision-verify/
├── SKILL.md                    # Skill definition + workflow protocol
├── scripts/
│   ├── vision_probe.py         # Vision API probe + 24h cache
│   ├── screenshot.py           # OCP 7-angle auto screenshot
│   ├── compare.py              # Three-mode comparison engine
│   ├── diagnose.py             # Root-cause diagnosis A/B/C + repair routing
│   └── verify_loop.py          # Full verification loop + CLI entry
├── references/
│   ├── constraint-types.md     # Constraint type quick reference
│   └── examples/
│       └── k70-report.json     # Example verification report
└── tests/
    ├── test_vision_probe.py    # 7 tests
    ├── test_compare.py         # 7 tests
    ├── test_diagnose.py        # 9 tests
    └── fixtures/               # Test contracts + images
```

## Quick Start

### Environment probe

```bash
python3 scripts/vision_probe.py
```

### Full verification flow (CLI)

```bash
python3 scripts/verify_loop.py \
  --contract contract.yaml \
  --ref-dir references/product/images/ \
  --output-dir output/visual \
  --json
```

### Standalone diagnosis

```bash
python3 scripts/diagnose.py \
  --l1-result layer1_result.json \
  --l2-result layer2_result.json \
  --contract contract.yaml
```

## Scoring & Verdict

| Average Score | Verdict | Action |
|---------------|---------|--------|
| >= 80 | PASS | Proceed to next step |
| 60–79 | WARN | List issues, user decides |
| < 60 | FAIL | Enter root-cause diagnosis |

## Root-Cause Classification

| Root Cause | Meaning | Auto-fixable? | Repair Target |
|:---:|------|:---:|---------|
| A | Data source error | No | `params.md` values |
| B | Contract error | Yes | `contract.yaml` constraints |
| C | Code error | Yes | Modelling code |

Repair loop cap: L1×3 + L2×2 + cross-layer×2 = total ≤ 5 rounds.

## Relationship with build123d-cad

This skill is verification-only — it does not model. build123d-cad calls this skill after Step R4 modelling is complete:

```
build123d-cad (modelling) → Layer 1 PASS → cad-vision-verify (visual verification)
                                                 ↓
                                        PASS / WARN / FAIL + diagnosis
                                                 ↓
                             ← result returned, build123d-cad repairs based on diagnosis
```

## Dependencies

| Dependency | Required? | Purpose |
|------------|:---:|-------|
| PyYAML | Required | Parse `contract.yaml` |
| Anthropic SDK | Optional | `ai_vision` mode |
| OpenCV (cv2) | Optional | `opencv` mode |
| Pillow (PIL) | Optional | `manual` mode |
| OCP CAD Viewer | Optional | Auto screenshot |

## Run Tests

```bash
uv run --with pytest --with pyyaml --with opencv-python --with Pillow pytest tests/ -v
```

## Disclaimer

This tool is intended for development assistance. AI vision analysis results are for reference — please combine with human judgment for a comprehensive assessment. The auto-screenshot feature depends on the runtime environment and may behave differently across configurations. Acceptance criteria in `contract.yaml` are user-defined and maintained; this tool is provided as-is, without warranty of verification effectiveness for any particular scenario.

---

## License

Apache License 2.0 — Commercial use allowed, with explicit patent grant. See [LICENSE](LICENSE).
