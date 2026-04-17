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

def generate_report(comparisons, contract):
    """
    Aggregate multi-view comparison results into a verdict.
    汇总多视角比对结果，生成判定报告。
    """
    scores = [c.get("overall_score", 100) for c in comparisons]
    avg_score = sum(scores) / len(scores) if scores else 0

    all_issues = []
    for comp in comparisons:
        for check in comp.get("checks", []):
            if check.get("issue"):
                all_issues.append({
                    "view": comp["view"],
                    "feature": check["feature"],
                    "issue": check["issue"],
                })
        for mf in comp.get("missing_features", []):
            all_issues.append({
                "view": comp["view"],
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

    return {
        "avg_score": round(avg_score, 1),
        "verdict": "PASS" if avg_score >= 80 else "WARN" if avg_score >= 60 else "FAIL",
        "n_views": len(comparisons),
        "n_issues": len(all_issues),
        "issues": all_issues,
        "per_view": [
            {"view": c.get("view"), "score": c.get("overall_score", 0),
             "match": c.get("overall_match", "?")}
            for c in comparisons
        ],
        "suggestions": list({s for c in comparisons for s in c.get("suggestions", [])})
    }
