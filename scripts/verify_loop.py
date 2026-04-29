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
from compare import (compare_ai_vision, compare_opencv, compare_manual,
                     compare_standard_part_ai_vision, generate_report)
from diagnose import diagnose_failure, can_auto_fix, format_report, MAX_FIX_ROUNDS
from compound_check import check_compound, format_check_result
from auto_contract import auto_contract
from multi_view import run_multi_view


def verify_standard_part(solid, slug, model, yaml_path, verify_temp,
                         cache_verify_result=None):
    """
    Standard-part verification mode.
    标准件验证模式：无需参考图，用 YAML 规格 + 7 视角截图 + Compound 子件检查。

    Args:
        solid:               build123d Compound/Solid from the factory
        slug:                factory slug (e.g. "ball_bearing")
        model:               model key (e.g. "608ZZ")
        yaml_path:           path to the YAML spec file
        verify_temp:         verify_temp root dir (e.g. "./verify_temp")
        cache_verify_result: optional dict from verify_cache.py
                             {L1, L2, L3, bbox_delta_mm, volume_delta_pct}

    Returns:
        dict with verdict, compound_check, report, diagnoses, session_dir
    """
    print(f"[verify_standard_part] {slug} / {model}")

    # Step 1: Generate contract from YAML / 从 YAML 生成 contract
    contract = auto_contract(yaml_path, model, slug=slug)
    if "_error" in contract:
        return {
            "verdict": "SKIP",
            "mode": "standard-part",
            "reason": contract["_error"],
            "compound_check": None,
            "report": None,
            "diagnoses": [],
        }
    print(f"  contract: {model} d={contract['dimensions'].get('d')} D={contract['dimensions'].get('D')} B={contract['dimensions'].get('B')}mm")

    # Step 2: Compound sub-component check / Compound 子件检查
    compound_slug = contract.get("compound_slug", slug)
    compound_result = check_compound(solid, compound_slug)
    print(format_check_result(compound_result))

    # Step 3: Multi-view screenshots / 7 角度截图 → verify_temp
    mv = run_multi_view(solid, verify_temp, slug=slug, model=model)
    screenshots = mv.get("screenshots", {})
    session_dir = mv.get("session_dir", "")

    if not screenshots:
        return {
            "verdict": "SKIP",
            "mode": "standard-part",
            "reason": "OCP Viewer not available — cannot capture screenshots",
            "compound_check": compound_result,
            "session_dir": session_dir,
            "report": None,
            "diagnoses": [],
        }

    # Step 4: AI Vision comparison / 规格驱动 AI Vision 比对
    print(f"  AI Vision comparing {len(screenshots)} views...")
    vision_result = compare_standard_part_ai_vision(screenshots, contract)

    # Step 5: Build unified report / 合并报告
    issues_as_comparisons = [{
        "view": pv.get("view", "?"),
        "overall_score": pv.get("score", 0),
        "overall_match": "good" if pv.get("score", 0) >= 80 else "fair" if pv.get("score", 0) >= 60 else "poor",
        "checks": [],
        "suggestions": [pv.get("note", "")],
    } for pv in vision_result.get("per_view", [])]

    # Also inject compound issues as a synthetic "COMPOUND" view result
    if not compound_result.get("pass") and compound_result.get("issues"):
        issues_as_comparisons.append({
            "view": "COMPOUND",
            "overall_score": 30,
            "overall_match": "poor",
            "checks": [],
            "suggestions": [i["detail"] for i in compound_result["issues"]],
        })

    report = generate_report(issues_as_comparisons, contract,
                             cache_verify_result=cache_verify_result)

    # Override with vision_result overall_score if available
    if "overall_score" in vision_result:
        cache_bonus = report.get("cache_bonus", 0)
        adjusted = min(100, vision_result["overall_score"] + cache_bonus)
        report["avg_score"] = adjusted
        report["raw_score"] = vision_result["overall_score"]
        if cache_verify_result and cache_verify_result.get("L2") == "FAIL":
            report["verdict"] = "FAIL"
        else:
            report["verdict"] = "PASS" if adjusted >= 80 else "WARN" if adjusted >= 60 else "FAIL"

    # Step 6: Diagnose on FAIL / 失败时诊断
    all_issues = vision_result.get("issues", []) + compound_result.get("issues", [])
    # Build synthetic layer2_result for diagnose_failure
    l2 = {"verdict": report["verdict"], "issues": all_issues}
    diagnoses = []
    if report["verdict"] == "FAIL":
        diagnoses = diagnose_failure(None, l2, contract, {})

    # Save results to session_dir
    import json as _json
    for name, obj in [("compound_check.json", compound_result),
                      ("compare_report.json", report),
                      ("fix_actions.json", diagnoses)]:
        with open(os.path.join(session_dir, name), "w", encoding="utf-8") as f:
            _json.dump(obj, f, indent=2, ensure_ascii=False)

    return {
        "verdict": report["verdict"],
        "mode": "standard-part",
        "compound_check": compound_result,
        "session_dir": session_dir,
        "report": report,
        "diagnoses": diagnoses,
        "auto_fixable": can_auto_fix(diagnoses) if diagnoses else None,
    }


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
    parser.add_argument("--mode",
                        choices=["auto", "ai_vision", "opencv", "manual", "skip", "standard-part"],
                        default="auto",
                        help="Comparison mode; use 'standard-part' for spec-driven verification")
    parser.add_argument("--json", action="store_true", help="Output as JSON")

    # ── standard-part mode args ──
    parser.add_argument("--slug",   help="Factory slug (e.g. ball_bearing)  [standard-part mode]")
    parser.add_argument("--model",  help="Model key (e.g. 608ZZ)            [standard-part mode]")
    parser.add_argument("--yaml",   help="Path to parts-lib YAML spec       [standard-part mode]")
    parser.add_argument("--verify-temp", default="./verify_temp",
                        help="verify_temp root dir                  [standard-part mode]")
    parser.add_argument("--cache-verify-result",
                        help="Path to verify_cache result JSON       [standard-part mode, optional]")

    # ── classic mode args ──
    parser.add_argument("--contract", help="Path to contract.yaml            [classic modes]")
    parser.add_argument("--ref-dir",  help="Reference images directory       [classic modes]")
    parser.add_argument("--output-dir", default="output/verify",
                        help="Output directory                       [classic modes]")
    parser.add_argument("--l1-result",
                        help="Layer 1 result JSON for cross-layer diagnosis  [classic modes]")
    args = parser.parse_args()

    if args.mode == "standard-part":
        # Standard-part mode: no reference images, spec-driven AI Vision
        if not args.slug or not args.model or not args.yaml:
            parser.error("--mode standard-part requires --slug, --model, and --yaml")

        cache_result = None
        if args.cache_verify_result:
            with open(args.cache_verify_result) as f:
                cache_result = json.load(f)

        # solid=None — CLI mode runs file-based (screenshots must pre-exist or OCP running)
        result = verify_standard_part(
            solid=None,
            slug=args.slug,
            model=args.model,
            yaml_path=args.yaml,
            verify_temp=args.verify_temp,
            cache_verify_result=cache_result,
        )
    else:
        # Classic mode: contract + reference images
        if not args.contract or not args.ref_dir:
            parser.error("--mode requires --contract and --ref-dir (except standard-part)")

        import yaml as _yaml
        with open(args.contract) as f:
            contract = _yaml.safe_load(f)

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
            layer1_result=l1,
        )

    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print_result(result)

    v = result["verdict"]
    sys.exit(0 if v in ("PASS", "SKIP", "MANUAL_REVIEW") else 1 if v == "WARN" else 2)


if __name__ == "__main__":
    main()
