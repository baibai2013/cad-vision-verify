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


# ── Fix Loop Limits ──

MAX_FIX_ROUNDS = {
    "layer1": 3,
    "layer2": 2,
    "cross_layer": 2,
    "total": 5,
}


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
                "severity": "HIGH"
            })

        elif stage == "B":
            for f in layer1_result.get("failures", []):
                for d in f.get("dims", []):
                    if d.get("status") == "FAIL":
                        param_key = f"{f['feature']}.{d['param']}"
                        mapped_var = contract.get("param_map", {}).get(param_key)

                        if mapped_var and code_params.get(mapped_var) == d.get("actual"):
                            diagnoses.append({
                                "root_cause": "A",
                                "target": f"params.md -> {param_key}",
                                "detail": f"expected {d['expected']}, code {mapped_var}={d['actual']}",
                                "fix_action": "update_params_md",
                                "severity": "MEDIUM"
                            })
                        else:
                            diagnoses.append({
                                "root_cause": "B",
                                "target": f"contract.param_map.{param_key}",
                                "detail": "param_map mapping incorrect or missing",
                                "fix_action": "fix_contract_mapping",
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
                                "fix_action": "fix_code_face",
                                "severity": "HIGH"
                            })
                        elif ctype in ("edge_dist", "offset"):
                            diagnoses.append({
                                "root_cause": "A_or_C",
                                "target": f"{f['feature']} position",
                                "detail": c.get("detail", ""),
                                "fix_action": "check_params_then_code",
                                "severity": "MEDIUM"
                            })
                        elif ctype == "ordering":
                            diagnoses.append({
                                "root_cause": "C",
                                "target": f"code:{f['feature']}",
                                "detail": "Wrong ordering — check coordinate sign",
                                "fix_action": "fix_code_coordinates",
                                "severity": "HIGH"
                            })

    # ── Layer 2 failure analysis ──
    if layer2_result and layer2_result.get("verdict") == "FAIL":
        for issue in layer2_result.get("issues", []):
            issue_text = issue.get("issue", "")
            feature = issue.get("feature", "")

            if "missing" in issue_text.lower():
                diagnoses.append({
                    "root_cause": "A+B",
                    "target": f"params.md + contract: {feature}",
                    "detail": f"Feature {feature} in reference but missing in model",
                    "fix_action": "add_to_params_and_contract",
                    "severity": "HIGH"
                })
            elif "proportion" in issue_text.lower():
                diagnoses.append({
                    "root_cause": "A",
                    "target": "params.md -> body_ref",
                    "detail": "Overall proportion mismatch — check base dimensions",
                    "fix_action": "verify_body_dimensions",
                    "severity": "HIGH"
                })
            elif issue.get("position_match") == "poor" or issue.get("position") == "poor":
                diagnoses.append({
                    "root_cause": "B",
                    "target": f"contract: {feature}.constraints.tol",
                    "detail": "L1 passed but visual position offset — tolerance too wide",
                    "fix_action": "tighten_constraint_tolerance",
                    "severity": "MEDIUM"
                })
            elif issue.get("shape_match") == "poor" or issue.get("shape") == "poor":
                diagnoses.append({
                    "root_cause": "A",
                    "target": f"params.md -> {feature} type/dims",
                    "detail": "Feature shape mismatch (e.g. rect vs circle)",
                    "fix_action": "update_feature_type_in_params",
                    "severity": "HIGH"
                })

    # Dedup + sort by severity / 去重 + 按严重度排序
    seen = set()
    unique = []
    for d in diagnoses:
        key = (d["root_cause"], d["target"])
        if key not in seen:
            seen.add(key)
            unique.append(d)
    unique.sort(key=lambda x: {"HIGH": 0, "MEDIUM": 1, "LOW": 2}.get(x.get("severity", "LOW"), 2))

    return unique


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
    将诊断结果格式化为可读报告。"""
    lines = []
    lines.append("=" * 52)
    lines.append(f"  CAD Vision Verify — Diagnosis Report")
    if product or variant:
        lines.append(f"  {product} — {variant}".strip(" —"))
    lines.append("=" * 52)

    for i, d in enumerate(diagnoses, 1):
        lines.append(f"")
        lines.append(f"  Diagnosis #{i} [{d['severity']}] Root cause {d['root_cause']}")
        lines.append(f"  Target: {d['target']}")
        lines.append(f"  Symptom: {d['detail']}")
        lines.append(f"  Fix: {d['fix_action']}")

    lines.append("")
    lines.append("-" * 52)
    auto = [d for d in diagnoses if d["root_cause"] not in ("A", "A+B")]
    manual = [d for d in diagnoses if d["root_cause"] in ("A", "A+B")]
    lines.append(f"  Auto-fixable: {len(auto)}")
    lines.append(f"  Needs human: {len(manual)}")
    if diagnoses:
        lines.append(f"  Fix order: {' -> '.join(f'#{i+1}' for i in range(len(diagnoses)))}")
    lines.append("=" * 52)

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
