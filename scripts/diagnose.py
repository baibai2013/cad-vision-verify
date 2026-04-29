#!/usr/bin/env python3
"""
Root Cause Diagnosis Engine
根因诊断引擎

Classifies verification failures into three root causes:
  A — Data source error (params.md values wrong)
  B — Contract error (constraints wrong/missing/loose)
  C — Code error (implementation doesn't match contract)

Spec: build123d-cad/references/verify/feedback-diagnosis.md
"""

import json

MAX_ISSUES = 3  # max issues returned per call; fix smallest (S) first

# ── Fix Loop Limits ──

MAX_FIX_ROUNDS = {
    "layer1": 3,
    "layer2": 2,
    "cross_layer": 2,
    "total": 5,
}

# Fix size classification:
#   S — single value change (YAML/constant), < 5 min
#   M — single function/logic change, < 30 min
#   L — structural change / new module, > 30 min

_FIX_SIZE_ORDER = {"S": 0, "M": 1, "L": 2}


def _fix_size_for(fix_action_key):
    """Infer fix_size from fix_action keyword.
    根据 fix_action 关键词推断修复规模。"""
    s = fix_action_key.lower()
    if any(k in s for k in ("yaml", "constant", "color", "value", "→")):
        return "S"
    if any(k in s for k in ("structural", "refactor", "redesign", "new_module")):
        return "L"
    return "M"


def _enrich(diag):
    """Add fix_size field if missing.
    补充 fix_size 字段（如不存在）。"""
    if "fix_size" not in diag:
        diag["fix_size"] = _fix_size_for(diag.get("fix_action", ""))
    return diag


# ── Diagnosis ──

def diagnose_failure(layer1_result, layer2_result, contract, code_params):
    """
    Diagnose root cause from Layer 1/2 failure symptoms.
    根据 Layer 1/2 失败症状，判断根因。

    Returns: [{root_cause, target, detail, fix_action, severity}]
    """
    diagnoses = []

    # ── Layer 1 failure analysis ──
    if layer1_result and layer1_result.get("verdict") == "FAIL":
        stage = layer1_result.get("stage", "")

        if stage == "A":
            diagnoses.append({
                "root_cause": "C",
                "target": "modeling code",
                "detail": "BRep build failed — check boolean ops and geometry",
                "fix_action": "fix_code",
                "fix_size": "M",
                "severity": "HIGH"
            })

        elif stage == "B":
            for f in layer1_result.get("failures", []):
                for d in f.get("dims", []):
                    if d.get("status") == "FAIL":
                        param_key = f"{f['feature']}.{d['param']}"
                        mapped_var = contract.get("param_map", {}).get(param_key)
                        exp = d.get("expected")
                        act = d.get("actual")
                        delta_str = f"{act}→{exp}" if exp is not None and act is not None else ""

                        if mapped_var and code_params.get(mapped_var) == act:
                            diagnoses.append({
                                "root_cause": "A",
                                "target": f"params.md -> {param_key}",
                                "detail": f"expected {exp}, code {mapped_var}={act}",
                                "fix_action": f"params.md: {param_key}: {delta_str}",
                                "fix_size": "S",
                                "severity": "MEDIUM"
                            })
                        else:
                            diagnoses.append({
                                "root_cause": "B",
                                "target": f"contract.param_map.{param_key}",
                                "detail": "param_map mapping incorrect or missing",
                                "fix_action": f"contract.yaml: param_map.{param_key}: add/fix mapping",
                                "fix_size": "S",
                                "severity": "MEDIUM"
                            })

        elif stage == "C":
            for f in layer1_result.get("failures", []):
                for c in f.get("constraints", []):
                    if c.get("status") == "FAIL":
                        ctype = c.get("type", "")
                        if ctype == "on_face":
                            diagnoses.append({
                                "root_cause": "C",
                                "target": f"code:{f['feature']}",
                                "detail": f"Feature on wrong face: {c.get('detail', '')}",
                                "fix_action": f"code: move '{f['feature']}' to correct face selector",
                                "fix_size": "M",
                                "severity": "HIGH"
                            })
                        elif ctype in ("edge_dist", "offset"):
                            diagnoses.append({
                                "root_cause": "A_or_C",
                                "target": f"{f['feature']} position",
                                "detail": c.get("detail", ""),
                                "fix_action": "check params.md offset value, then check code positioning",
                                "fix_size": "S",
                                "severity": "MEDIUM"
                            })
                        elif ctype == "ordering":
                            diagnoses.append({
                                "root_cause": "C",
                                "target": f"code:{f['feature']}",
                                "detail": "Wrong ordering — check coordinate sign",
                                "fix_action": f"code: flip coordinate sign for '{f['feature']}'",
                                "fix_size": "S",
                                "severity": "HIGH"
                            })

    # ── Layer 2 failure analysis ──
    if layer2_result and layer2_result.get("verdict") == "FAIL":
        for issue in layer2_result.get("issues", []):
            issue_text = issue.get("issue", "") or issue.get("detail", "")
            feature = issue.get("feature") or issue.get("param", "unknown")

            # Pass-through if issue already has fix_size / fix_action (from compare_standard_part)
            if issue.get("fix_action"):
                diagnoses.append({
                    "root_cause": "C",
                    "target": feature,
                    "detail": issue_text,
                    "fix_action": issue["fix_action"],
                    "fix_size": issue.get("fix_size", "M"),
                    "severity": "HIGH" if issue.get("type") == "missing_child" else "MEDIUM",
                })
                continue

            if "missing" in issue_text.lower():
                diagnoses.append({
                    "root_cause": "A+B",
                    "target": f"params.md + contract: {feature}",
                    "detail": f"Feature '{feature}' in reference but missing in model",
                    "fix_action": f"add '{feature}' to params.md and contract.yaml features",
                    "fix_size": "M",
                    "severity": "HIGH"
                })
            elif "proportion" in issue_text.lower():
                diagnoses.append({
                    "root_cause": "A",
                    "target": "params.md -> body_ref",
                    "detail": "Overall proportion mismatch — check base dimensions",
                    "fix_action": "verify base dimension values in params.md / YAML spec",
                    "fix_size": "S",
                    "severity": "HIGH"
                })
            elif issue.get("position_match") == "poor" or issue.get("position") == "poor":
                diagnoses.append({
                    "root_cause": "B",
                    "target": f"contract: {feature}.constraints.tol",
                    "detail": "L1 passed but visual position offset — tolerance too wide",
                    "fix_action": f"contract.yaml: tighten '{feature}' constraint tolerance",
                    "fix_size": "S",
                    "severity": "MEDIUM"
                })
            elif issue.get("shape_match") == "poor" or issue.get("shape") == "poor":
                diagnoses.append({
                    "root_cause": "A",
                    "target": f"params.md -> {feature} type/dims",
                    "detail": "Feature shape mismatch (e.g. rect vs circle)",
                    "fix_action": f"update feature type/dims for '{feature}' in params.md",
                    "fix_size": "M",
                    "severity": "HIGH"
                })

    # Enrich (add fix_size if missing) / 补充 fix_size
    diagnoses = [_enrich(d) for d in diagnoses]

    # Dedup + sort: S first (quick wins), then by severity / 去重 + S 优先排序
    seen = set()
    unique = []
    for d in diagnoses:
        key = (d["root_cause"], d["target"])
        if key not in seen:
            seen.add(key)
            unique.append(d)

    unique.sort(key=lambda x: (
        _FIX_SIZE_ORDER.get(x.get("fix_size", "M"), 1),
        {"HIGH": 0, "MEDIUM": 1, "LOW": 2}.get(x.get("severity", "LOW"), 2)
    ))

    return unique[:MAX_ISSUES]


def can_auto_fix(diagnoses):
    """
    Check if all diagnoses are auto-fixable.
    Root cause C and B can be auto-fixed. A and A+B need human.
    检查是否所有诊断均可自动修复。C 和 B 可以，A 和 A+B 需要人工。
    """
    for d in diagnoses:
        if d["root_cause"] in ("A", "A+B"):
            return False
    return True


# ── Report Formatting ──

def format_report(diagnoses, product="", variant=""):
    """Format diagnoses into a human-readable report string.
    将诊断结果格式化为可读报告（含 fix_size 和量化 fix_action）。"""
    lines = []
    lines.append("=" * 56)
    lines.append(f"  CAD Vision Verify — Diagnosis Report")
    if product or variant:
        lines.append(f"  {product} — {variant}".strip(" —"))
    lines.append("=" * 56)

    for i, d in enumerate(diagnoses, 1):
        fs = d.get("fix_size", "?")
        sev = d.get("severity", "?")
        rc = d.get("root_cause", "?")
        lines.append(f"")
        lines.append(f"  #{i} [{fs}] [{sev}] root={rc}")
        lines.append(f"  target : {d.get('target', '?')}")
        lines.append(f"  symptom: {d.get('detail', '?')}")
        lines.append(f"  fix    : {d.get('fix_action', '?')}")

    lines.append("")
    lines.append("-" * 56)
    auto = [d for d in diagnoses if d["root_cause"] not in ("A", "A+B")]
    manual = [d for d in diagnoses if d["root_cause"] in ("A", "A+B")]
    s_fixes = [d for d in diagnoses if d.get("fix_size") == "S"]
    lines.append(f"  Quick wins (S): {len(s_fixes)}  Auto-fixable: {len(auto)}  Needs human: {len(manual)}")
    if diagnoses:
        order = " → ".join(f"#{i+1}[{d.get('fix_size','?')}]" for i, d in enumerate(diagnoses))
        lines.append(f"  Fix order: {order}")
    lines.append("=" * 56)

    return "\n".join(lines)


# ── CLI ──

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Root cause diagnosis engine")
    parser.add_argument("--l1-result", help="Path to Layer 1 result JSON")
    parser.add_argument("--l2-result", help="Path to Layer 2 result JSON")
    parser.add_argument("--contract", help="Path to contract YAML")
    args = parser.parse_args()

    l1 = json.load(open(args.l1_result)) if args.l1_result else None
    l2 = json.load(open(args.l2_result)) if args.l2_result else None
    contract = {}
    if args.contract:
        import yaml
        contract = yaml.safe_load(open(args.contract))

    diagnoses = diagnose_failure(l1, l2, contract, {})
    print(format_report(diagnoses))
    print(json.dumps(diagnoses, indent=2, ensure_ascii=False))
