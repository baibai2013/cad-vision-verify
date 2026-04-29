#!/usr/bin/env python3
"""
Auto-Contract Generator for Standard Parts
从 YAML 规格自动生成标准件临时 contract

Reads parts-lib YAML spec (bearings.yaml, servos.yaml, etc.) and generates
a minimal contract dict for standard-part verification mode.
无需用户手写 contract.yaml；由 YAML 规格自动推导。
"""

import os
import json


# ── Part-type → appearance hints (used by AI Vision prompt) ──

APPEARANCE_HINTS = {
    "miniature-deep-groove-ball-bearing": (
        "outer ring: light gray steel with inner torus groove; "
        "inner ring: light gray steel with outer torus groove; "
        "cage: gold/brass with evenly-spaced spherical pockets; "
        "balls: silver mirror, evenly distributed on pitch circle"
    ),
    "deep-groove-ball-bearing": (
        "outer ring: light gray steel with inner torus groove; "
        "inner ring: light gray steel with outer torus groove; "
        "cage: gold/brass with evenly-spaced spherical pockets; "
        "balls: silver mirror, evenly distributed on pitch circle"
    ),
    "flanged-deep-groove-ball-bearing": (
        "same as deep-groove-ball-bearing, plus a flange ring at one end (light gray)"
    ),
    "linear-bushing": (
        "outer cylinder: light gray, with recirculating ball channels visible; "
        "overall a hollow cylinder with 3-4 ball groove tracks"
    ),
    "sg90-servo": (
        "rectangular plastic body with mounting ears; "
        "output shaft on top; wire connector at back"
    ),
}

# ── Compound schema slug mapping (slug used by compound_check.py) ──

TYPE_TO_SLUG = {
    "miniature-deep-groove-ball-bearing": "mr_bearing",
    "deep-groove-ball-bearing":           "ball_bearing",
    "flanged-deep-groove-ball-bearing":   "flanged_bearing",
    "linear-bushing":                     "linear_bushing",
}


def load_yaml_spec(yaml_path, model_key):
    """
    Load a single model spec from a parts-lib YAML file.
    从 parts-lib YAML 文件加载指定型号规格。

    Returns: spec dict with _model_key injected, or empty dict if not found.
    """
    try:
        import yaml
        with open(yaml_path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception as e:
        return {"_error": str(e)}

    spec = data.get(model_key)
    if spec is None:
        # Try case-insensitive lookup (e.g. "608zz" → "608ZZ")
        key_lower = model_key.lower()
        for k, v in data.items():
            if k.lower() == key_lower:
                spec = v
                model_key = k
                break
    if spec is None:
        return {"_error": f"Model '{model_key}' not found in {yaml_path}"}

    spec = dict(spec)
    spec["_model_key"] = model_key
    spec["_yaml_path"] = yaml_path
    return spec


def auto_contract(yaml_path, model_key, slug=None):
    """
    Generate a minimal contract dict from a parts-lib YAML spec.
    从 parts-lib YAML 规格生成最小 contract dict。

    Args:
        yaml_path: path to the YAML file (e.g. bearings.yaml)
        model_key: model identifier (e.g. "608ZZ")
        slug: factory slug for compound_check (inferred from type if None)

    Returns:
        dict compatible with compare.py / verify_loop.py contract format,
        plus extra keys for standard-part mode.
    """
    spec = load_yaml_spec(yaml_path, model_key)
    if "_error" in spec:
        return {"_error": spec["_error"], "standard_part": True}

    dims = spec.get("dimensions", {})
    part_type = spec.get("type", "")

    if slug is None:
        slug = TYPE_TO_SLUG.get(part_type, "")

    d = dims.get("d")
    D = dims.get("D")
    B = dims.get("B")
    ratio = round(D / d, 2) if d and D else None

    return {
        # Standard contract fields
        "meta": {
            "product": model_key,
            "part_type": part_type,
            "slug": slug,
            "source": "auto_contract",
        },
        "features": [],  # no custom features for standard parts
        "param_map": {},

        # Standard-part-specific fields
        "standard_part": True,
        "dimensions": {
            "d": d,
            "D": D,
            "B": B,
            "unit": dims.get("unit", "mm"),
        },
        "aspect_ratio_D_d": ratio,
        "compound_slug": slug,
        "appearance_hint": APPEARANCE_HINTS.get(part_type, ""),
        "yaml_spec": spec,
    }


def format_contract_summary(contract):
    """Short human-readable summary of an auto-generated contract.
    输出自动合同的可读摘要。"""
    meta = contract.get("meta", {})
    dims = contract.get("dimensions", {})
    lines = [
        f"Auto-contract: {meta.get('product')} ({meta.get('part_type')})",
        f"  d={dims.get('d')}mm  D={dims.get('D')}mm  B={dims.get('B')}mm",
        f"  slug={meta.get('slug')}",
        f"  appearance: {contract.get('appearance_hint', '—')[:60]}...",
    ]
    return "\n".join(lines)


# ── CLI ──

if __name__ == "__main__":
    import argparse, sys

    parser = argparse.ArgumentParser(description="Generate contract from parts-lib YAML")
    parser.add_argument("--yaml", required=True, help="Path to YAML spec file")
    parser.add_argument("--model", required=True, help="Model key (e.g. 608ZZ)")
    parser.add_argument("--slug", default=None, help="Override factory slug")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()

    contract = auto_contract(args.yaml, args.model, args.slug)

    if "_error" in contract:
        print(f"Error: {contract['_error']}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(contract, indent=2, ensure_ascii=False, default=str))
    else:
        print(format_contract_summary(contract))
