#!/usr/bin/env python3
"""
Three-Mode Comparison Engine
三模式比对引擎

Modes:
  ai_vision — Claude Vision API (highest accuracy)
  opencv    — OpenCV contour matching (no API)
  manual    — Side-by-side images for human review

Spec: build123d-cad/references/verify/layer2-visual.md
"""

import os
import json


# ── Mode D: Standard Part AI Vision (no reference image needed) ──

def compare_standard_part_ai_vision(screenshots, contract):
    """
    Evaluate 7-view screenshots of a standard part against its YAML spec.
    No reference images needed — Claude evaluates against spec dimensions.
    标准件验证：用 Claude Vision + YAML 规格直接评估，无需参考图。

    Args:
        screenshots: dict {view_name: path}  (from multi_view.capture_multi_view)
        contract:    auto-generated contract dict (from auto_contract.auto_contract)

    Returns:
        dict with overall_score, issues (max 3), per_view
    """
    import anthropic
    import base64

    meta = contract.get("meta", {})
    dims = contract.get("dimensions", {})
    model_key = meta.get("product", "unknown")
    part_type = meta.get("part_type", "")
    d = dims.get("d")
    D = dims.get("D")
    B = dims.get("B")
    ratio = contract.get("aspect_ratio_D_d")
    appearance = contract.get("appearance_hint", "")

    ratio_str = f"D/d ≈ {ratio:.2f}" if ratio else ""

    prompt = f"""You are a CAD quality inspector for mechanical standard parts.

Part: {model_key}  ({part_type})
Dimensions: d={d}mm (bore), D={D}mm (outer), B={B}mm (width)  {ratio_str}
Expected appearance: {appearance}

I am sending you {len(screenshots)} screenshots (different views of the same model).
Evaluate whether this CAD model correctly represents the standard part.

Output ONLY valid JSON — no markdown, no prose:
{{
  "overall_score": <0-100>,
  "issues": [
    {{
      "id": "I1",
      "type": "dimension|missing_child|proportion|color|geometry",
      "param": "<specific parameter or component name>",
      "detail": "<concise symptom, include numbers if possible>",
      "fix_size": "S|M|L",
      "fix_action": "<exact actionable fix, e.g. 'bearings.yaml: 608ZZ.D: 19.7→22.0'>"
    }}
  ],
  "per_view": [
    {{"view": "<name>", "score": <0-100>, "note": "<one line>"}}
  ]
}}

Rules:
- issues list: max 3 items, ordered by severity (worst first)
- fix_size: S = single value change <5min, M = logic fix <30min, L = structural >30min
- fix_action: be specific (file, param, old→new value when applicable)
- If model looks correct, issues = []
- Focus on quantifiable problems; do not invent issues"""

    # Build content: interleaved image+label
    content = []
    for view_name, path in screenshots.items():
        if not os.path.exists(path):
            continue
        with open(path, "rb") as f:
            b64 = base64.standard_b64encode(f.read()).decode()
        ext = os.path.splitext(path)[1].lstrip(".").lower()
        media = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
        content.append({"type": "image", "source": {"type": "base64", "media_type": media, "data": b64}})
        content.append({"type": "text", "text": f"[{view_name} view]"})

    if not content:
        return {"overall_score": 0, "issues": [{"id": "I1", "type": "geometry",
                "param": "screenshots", "detail": "No screenshots available",
                "fix_size": "S", "fix_action": "Check OCP Viewer is running"}],
                "per_view": []}

    content.append({"type": "text", "text": prompt})

    client = anthropic.Anthropic()
    response = client.messages.create(
        model="claude-sonnet-4-5",
        max_tokens=1500,
        messages=[{"role": "user", "content": content}]
    )

    text = response.content[0].text
    start, end = text.find("{"), text.rfind("}") + 1
    if start >= 0 and end > start:
        result = json.loads(text[start:end])
        result["issues"] = result.get("issues", [])[:3]
        return result

    return {"overall_score": 0, "issues": [], "per_view": [],
            "parse_error": "Failed to parse Vision API response"}


# ── Mode A: Claude Vision ──

def compare_ai_vision(ref_path, model_path, view_name, contract):
    """
    Compare reference vs model using Claude Vision API.
    用 Claude Vision 比对参考图和模型截图。
    """
    import anthropic
    import base64

    def encode_image(path):
        with open(path, "rb") as f:
            return base64.standard_b64encode(f.read()).decode("utf-8")

    feature_list = "\n".join(
        f"- {f['name']}: {f['type']} on {f['face']} face"
        for f in contract.get("features", [])
    )
    product = contract.get("meta", {}).get("product", "unknown")

    prompt = f"""You are a CAD model quality inspector. Compare two images:
- Image 1: Reference (real product photo, {view_name} view)
- Image 2: CAD model screenshot (same view)

Product: {product}
Feature list:
{feature_list}

Output JSON:
{{
  "view": "{view_name}",
  "overall_match": "good|fair|poor",
  "overall_score": 0-100,
  "checks": [
    {{
      "feature": "name",
      "visible": true/false,
      "shape_match": "good|fair|poor",
      "position_match": "good|fair|poor",
      "size_match": "good|fair|poor",
      "issue": "specific issue or null"
    }}
  ],
  "missing_features": ["features in reference but not in model"],
  "extra_features": ["features in model but not in reference"],
  "proportion_issues": ["overall proportion issues"],
  "suggestions": ["fix suggestions"]
}}

Focus only on geometry and proportion, ignore color/material/lighting."""

    ref_b64 = encode_image(ref_path)
    model_b64 = encode_image(model_path)

    ext_ref = os.path.splitext(ref_path)[1].lstrip(".").lower()
    ext_model = os.path.splitext(model_path)[1].lstrip(".").lower()
    media_ref = "image/jpeg" if ext_ref in ("jpg", "jpeg") else f"image/{ext_ref}"
    media_model = "image/jpeg" if ext_model in ("jpg", "jpeg") else f"image/{ext_model}"

    client = anthropic.Anthropic()
    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2000,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": media_ref, "data": ref_b64}},
                {"type": "image", "source": {"type": "base64", "media_type": media_model, "data": model_b64}},
                {"type": "text", "text": prompt}
            ]
        }]
    )

    text = response.content[0].text
    start, end = text.find("{"), text.rfind("}") + 1
    if start >= 0 and end > start:
        return json.loads(text[start:end])
    return {"view": view_name, "overall_match": "poor", "overall_score": 0,
            "suggestions": ["Failed to parse Vision API response"]}


# ── Mode B: OpenCV ──

def compare_opencv(ref_path, model_path, view_name):
    """
    OpenCV contour comparison. No API needed.
    Weighted: area(25%) + hu_moment(35%) + centroid(20%) + feature_count(20%).
    OpenCV 轮廓比对，加权评分：面积(25%) + Hu矩(35%) + 质心(20%) + 特征数(20%)。
    """
    try:
        import cv2
        import numpy as np
    except ImportError:
        return {"view": view_name, "overall_score": 0, "overall_match": "poor",
                "suggestions": ["OpenCV not installed"]}

    ref = cv2.imread(ref_path, cv2.IMREAD_GRAYSCALE)
    model = cv2.imread(model_path, cv2.IMREAD_GRAYSCALE)

    if ref is None or model is None:
        return {"view": view_name, "overall_score": 0, "overall_match": "poor",
                "suggestions": ["Failed to read image file(s)"]}

    h = max(ref.shape[0], model.shape[0])
    w = max(ref.shape[1], model.shape[1])
    ref = cv2.resize(ref, (w, h))
    model = cv2.resize(model, (w, h))

    ref_edges = cv2.Canny(ref, 50, 150)
    model_edges = cv2.Canny(model, 50, 150)

    ref_contours, _ = cv2.findContours(ref_edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    model_contours, _ = cv2.findContours(model_edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    ref_sorted = sorted(ref_contours, key=cv2.contourArea, reverse=True)[:10]
    model_sorted = sorted(model_contours, key=cv2.contourArea, reverse=True)[:10]

    # Area ratio (25%) / 面积比
    ref_area = cv2.contourArea(ref_sorted[0]) if ref_sorted else 0
    model_area = cv2.contourArea(model_sorted[0]) if model_sorted else 0
    area_ratio = min(ref_area, model_area) / max(ref_area, model_area) if max(ref_area, model_area) > 0 else 0

    # Hu moment shape (35%) / Hu 矩形状相似度
    shape_score = 0
    if ref_sorted and model_sorted:
        match_val = cv2.matchShapes(ref_sorted[0], model_sorted[0], cv2.CONTOURS_MATCH_I2, 0)
        shape_score = max(0, 1.0 - match_val)

    # Centroid offset (20%) / 质心偏移
    def centroid(contour):
        M = cv2.moments(contour)
        if M["m00"] == 0:
            return (0, 0)
        return (M["m10"] / M["m00"], M["m01"] / M["m00"])

    ref_c = centroid(ref_sorted[0]) if ref_sorted else (w / 2, h / 2)
    model_c = centroid(model_sorted[0]) if model_sorted else (w / 2, h / 2)
    center_ratio = np.sqrt((ref_c[0] - model_c[0])**2 + (ref_c[1] - model_c[1])**2) / np.sqrt(w**2 + h**2)

    # Feature count (20%) / 特征数匹配
    min_area = w * h * 0.01
    ref_n = len([c for c in ref_sorted if cv2.contourArea(c) > min_area])
    model_n = len([c for c in model_sorted if cv2.contourArea(c) > min_area])
    feat_match = min(ref_n, model_n) / max(ref_n, model_n) if max(ref_n, model_n) > 0 else 1

    score = area_ratio * 25 + shape_score * 35 + (1 - center_ratio) * 20 + feat_match * 20

    suggestions = []
    if area_ratio < 0.7:
        suggestions.append("Main contour area differs significantly — check overall dimensions")
    if shape_score < 0.6:
        suggestions.append("Main contour shape differs — check fillet/proportion params")
    if center_ratio > 0.1:
        suggestions.append("Main contour centroid offset — check feature positions")
    if feat_match < 0.7:
        suggestions.append("Feature count mismatch — possible missing or extra features")

    return {
        "view": view_name,
        "overall_score": round(score, 1),
        "overall_match": "good" if score >= 80 else "fair" if score >= 60 else "poor",
        "metrics": {
            "area_ratio": round(area_ratio, 3),
            "shape_score": round(shape_score, 3),
            "center_offset_ratio": round(center_ratio, 4),
            "feature_count": {"ref": ref_n, "model": model_n},
        },
        "suggestions": suggestions
    }


# ── Mode C: Manual Side-by-Side ──

def compare_manual(ref_path, model_path, view_name, output_dir):
    """
    Generate side-by-side comparison image for human review.
    生成并排对比图供人工目视检查。
    """
    from PIL import Image, ImageDraw

    ref = Image.open(ref_path)
    model = Image.open(model_path)

    target_h = max(ref.height, model.height)
    ref = ref.resize((int(ref.width * target_h / ref.height), target_h))
    model = model.resize((int(model.width * target_h / model.height), target_h))

    gap = 40
    canvas = Image.new("RGB", (ref.width + gap + model.width, target_h + 60), "white")
    canvas.paste(ref, (0, 60))
    canvas.paste(model, (ref.width + gap, 60))

    draw = ImageDraw.Draw(canvas)
    draw.text((ref.width // 2 - 30, 10), "Reference", fill="blue")
    draw.text((ref.width + gap + model.width // 2 - 20, 10), "Model", fill="red")
    draw.text((canvas.width // 2 - 40, 30), f"View: {view_name}", fill="black")

    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"compare_{view_name}.png")
    canvas.save(path)
    return path


# ── Report Generation ──

def generate_report(comparisons, contract, cache_verify_result=None):
    """
    Aggregate multi-view comparison results into a verdict.
    汇总多视角比对结果，生成判定报告。

    Args:
        comparisons:          list of per-view comparison dicts
        contract:             contract dict
        cache_verify_result:  optional dict from verify_cache.py
                              {L1: "PASS|FAIL", L2: "PASS|FAIL", L3: "PASS|FAIL",
                               bbox_delta_mm: [...], volume_delta_pct: float}
                              L2 FAIL → force FAIL (geometry authoritative).
                              L2 PASS → +10 score bonus (geometry confirmed).

    Returns:
        dict with verdict, avg_score, issues, per_view
    """
    scores = [c.get("overall_score", 100) for c in comparisons]
    avg_score = sum(scores) / len(scores) if scores else 0

    # ── Merge cache_verify_result ──
    cache_bonus = 0
    cache_override_fail = False
    cache_notes = []

    if cache_verify_result:
        l2 = cache_verify_result.get("L2", "")
        l3 = cache_verify_result.get("L3", "")
        if l2 == "FAIL":
            # Geometry assertion failed → visual check irrelevant
            cache_override_fail = True
            bbox = cache_verify_result.get("bbox_delta_mm", [])
            cache_notes.append(f"verify_cache L2 FAIL: bbox Δ={bbox}mm — geometry authoritative")
        elif l2 == "PASS":
            cache_bonus = 10
            cache_notes.append("verify_cache L2 PASS: bbox ✓ (+10)")
            if l3 == "PASS":
                cache_bonus += 5
                cache_notes.append("verify_cache L3 PASS: volume ✓ (+5)")

    adjusted_score = min(100, avg_score + cache_bonus)

    all_issues = []
    for comp in comparisons:
        for check in comp.get("checks", []):
            if check.get("issue"):
                all_issues.append({
                    "view": comp.get("view"),
                    "feature": check["feature"],
                    "issue": check["issue"],
                })
        for mf in comp.get("missing_features", []):
            all_issues.append({
                "view": comp.get("view"),
                "feature": mf,
                "issue": "Missing in model",
                "severity": "HIGH"
            })
        for s in comp.get("suggestions", []):
            all_issues.append({
                "view": comp.get("view", "?"),
                "feature": "-",
                "issue": s,
            })

    if cache_override_fail:
        verdict = "FAIL"
    else:
        verdict = "PASS" if adjusted_score >= 80 else "WARN" if adjusted_score >= 60 else "FAIL"

    return {
        "avg_score": round(adjusted_score, 1),
        "raw_score": round(avg_score, 1),
        "cache_bonus": cache_bonus,
        "verdict": verdict,
        "n_views": len(comparisons),
        "n_issues": len(all_issues),
        "issues": all_issues,
        "cache_notes": cache_notes,
        "per_view": [
            {"view": c.get("view"), "score": c.get("overall_score", 0),
             "match": c.get("overall_match", "?")}
            for c in comparisons
        ],
        "suggestions": list({s for c in comparisons for s in c.get("suggestions", [])})
    }
