#!/usr/bin/env python3
"""
Full Verification-Fix Loop
完整验证-修复闭环

Entry point that orchestrates: probe -> screenshot -> compare -> diagnose.
串联: 环境探测 -> 截图 -> 比对 -> 诊断 的完整流程。

Can be called programmatically (by build123d-cad) or via CLI.
"""

import os
import sys
import json
import argparse

# Add scripts dir to path for sibling imports
# 将 scripts 目录加入路径以支持兄弟模块导入
sys.path.insert(0, os.path.dirname(__file__))

from vision_probe import decide_mode, match_ref_to_views, probe_vision_support
from screenshot import generate_screenshots
from compare import compare_ai_vision, compare_opencv, compare_manual, generate_report
from diagnose import diagnose_failure, can_auto_fix, format_report, MAX_FIX_ROUNDS


def verify(solid, contract, ref_dir, output_dir, mode="auto", code_params=None,
           layer1_result=None):
    """
    Full Layer 2 visual verification with optional diagnosis.
    完整的 Layer 2 视觉验证 + 可选诊断。

    Args:
        solid: build123d solid object (None for file-based mode)
        contract: parsed contract dict (from YAML)
        ref_dir: directory containing reference images
        output_dir: output directory for screenshots + comparisons
        mode: "auto", "ai_vision", "opencv", "manual", "skip"
        code_params: dict of code variable values (for diagnosis)
        layer1_result: Layer 1 result dict (for cross-layer diagnosis)

    Returns:
        dict with verdict, report, diagnoses
    """
    os.makedirs(output_dir, exist_ok=True)

    # Phase 1: Mode decision / 模式决策
    if mode == "auto":
        mode = decide_mode(contract, ref_dir)

    if mode == "skip":
        return {
            "verdict": "SKIP",
            "mode": "skip",
            "reason": "No reference images or no comparison tools available",
            "report": None,
            "diagnoses": []
        }

    # Phase 2: Screenshot capture / 截图采集
    screenshots = {"status": "SKIP", "screenshots": {}}
    if solid is not None:
        screenshots = generate_screenshots(solid, output_dir)
        if screenshots["status"] == "SKIP" and mode in ("ai_vision", "opencv"):
            mode = "manual"

    # Phase 3: Comparison / 比对
    ref_images = match_ref_to_views(ref_dir, contract)
    comparisons = []

    if mode == "ai_vision":
        for view, ref_path in ref_images.items():
            model_path = screenshots.get("screenshots", {}).get(view)
            if not model_path:
                model_path = os.path.join(output_dir, f"model_{view}.png")
            if model_path and os.path.exists(model_path):
                r = compare_ai_vision(ref_path, model_path, view, contract)
                comparisons.append(r)

    elif mode == "opencv":
        for view, ref_path in ref_images.items():
            model_path = screenshots.get("screenshots", {}).get(view)
            if not model_path:
                model_path = os.path.join(output_dir, f"model_{view}.png")
            if model_path and os.path.exists(model_path):
                r = compare_opencv(ref_path, model_path, view)
                comparisons.append(r)

    elif mode == "manual":
        compare_images = []
        for view, ref_path in ref_images.items():
            model_path = screenshots.get("screenshots", {}).get(view)
            if not model_path:
                model_path = os.path.join(output_dir, f"model_{view}.png")
            if model_path and os.path.exists(model_path):
                path = compare_manual(ref_path, model_path, view, output_dir)
                compare_images.append(path)
        return {
            "verdict": "MANUAL_REVIEW",
            "mode": "manual",
            "compare_images": compare_images,
            "report": None,
            "diagnoses": []
        }

    if not comparisons:
        return {
            "verdict": "SKIP",
            "mode": mode,
            "reason": "No matching view pairs found",
            "report": None,
            "diagnoses": []
        }

    # Phase 4: Report / 评分报告
    report = generate_report(comparisons, contract)

    # Phase 5: Diagnosis (only on FAIL) / 诊断（仅失败时）
    diagnoses = []
    if report["verdict"] == "FAIL":
        diagnoses = diagnose_failure(
            layer1_result, report, contract, code_params or {}
        )

    return {
        "verdict": report["verdict"],
        "mode": mode,
        "report": report,
        "diagnoses": diagnoses,
        "auto_fixable": can_auto_fix(diagnoses) if diagnoses else None
    }


# ── Pretty Print ──

def print_result(result):
    """Print verification result to terminal.
    将验证结果输出到终端。"""
    v = result["verdict"]

    print()
    print("=" * 52)
    print(f"  CAD Vision Verify Result")
    print(f"  Mode: {result.get('mode', '?')}")
    print(f"  Verdict: {v}")
    print("=" * 52)

    report = result.get("report")
    if report:
        print(f"  Avg score: {report.get('avg_score', 0):.1f}")
        print(f"  Views: {report.get('n_views', 0)}")
        for pv in report.get("per_view", []):
            print(f"    {pv['view']:8s} {pv['score']:5.1f}/100")
        if report.get("issues"):
            print(f"  Issues ({report['n_issues']}):")
            for i, iss in enumerate(report["issues"][:5], 1):
                print(f"    {i}. [{iss.get('view')}] {iss.get('feature')}: {iss.get('issue')}")

    if result.get("diagnoses"):
        product = result.get("report", {}).get("product", "")
        print()
        print(format_report(result["diagnoses"], product=product))

    if result.get("compare_images"):
        print(f"  Comparison images:")
        for p in result["compare_images"]:
            print(f"    {p}")


# ── CLI ──

def main():
    parser = argparse.ArgumentParser(description="CAD Vision Verify — full loop")
    parser.add_argument("--contract", required=True, help="Path to contract.yaml")
    parser.add_argument("--ref-dir", required=True, help="Reference images directory")
    parser.add_argument("--output-dir", default="output/verify", help="Output directory")
    parser.add_argument("--mode", choices=["auto", "ai_vision", "opencv", "manual", "skip"],
                        default="auto")
    parser.add_argument("--l1-result", help="Layer 1 result JSON (for cross-layer diagnosis)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    import yaml
    with open(args.contract) as f:
        contract = yaml.safe_load(f)

    l1 = None
    if args.l1_result:
        with open(args.l1_result) as f:
            l1 = json.load(f)

    result = verify(
        solid=None,
        contract=contract,
        ref_dir=args.ref_dir,
        output_dir=args.output_dir,
        mode=args.mode,
        layer1_result=l1
    )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print_result(result)

    v = result["verdict"]
    sys.exit(0 if v in ("PASS", "SKIP", "MANUAL_REVIEW") else 1 if v == "WARN" else 2)


if __name__ == "__main__":
    main()
