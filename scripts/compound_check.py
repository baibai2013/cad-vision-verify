#!/usr/bin/env python3
"""
Compound Sub-component Semantic Validator
Compound 子件语义验证

Validates that a build123d Compound contains expected labeled children
with correct structure (count, prefix, volume sanity).
验证 build123d Compound 是否包含预期的标签子件。
"""

import json


# ── Built-in schemas for standard parts ──
# Key: factory slug;  Value: schema dict

COMPOUND_SCHEMAS = {
    "ball_bearing": {
        "required_exact": {
            "outer_ring": {"volume_pct_min": 15},
            "inner_ring": {"volume_pct_min": 8},
            "cage":       {"volume_pct_min": 3},
        },
        "required_prefix": {
            "ball_": {"count_min": 6, "count_max": 20},
        },
        "optional_exact": ["flange"],
    },
    "mr_bearing": {
        "required_exact": {
            "outer_ring": {"volume_pct_min": 15},
            "inner_ring": {"volume_pct_min": 8},
            "cage":       {"volume_pct_min": 3},
        },
        "required_prefix": {
            "ball_": {"count_min": 6, "count_max": 16},
        },
        "optional_exact": [],
    },
    "flanged_bearing": {
        "required_exact": {
            "outer_ring": {"volume_pct_min": 10},
            "inner_ring": {"volume_pct_min": 8},
            "cage":       {"volume_pct_min": 3},
            "flange":     {"volume_pct_min": 2},
        },
        "required_prefix": {
            "ball_": {"count_min": 6, "count_max": 16},
        },
        "optional_exact": [],
    },
    "standard_servo": {
        "required_exact": {
            "body":   {"volume_pct_min": 40},
            "output_shaft": {"volume_pct_min": 1},
        },
        "required_prefix": {},
        "optional_exact": ["connector", "screws"],
    },
}


def _child_labels(compound):
    """Extract label suffix after '/' from all Compound children.
    从 Compound 子件 label 提取 '/' 后的部分（如 '608ZZ/outer_ring' → 'outer_ring'）。"""
    labels = []
    for child in getattr(compound, "children", []):
        label = getattr(child, "label", "") or ""
        suffix = label.split("/")[-1] if "/" in label else label
        labels.append((suffix, child))
    return labels


def _total_volume(compound):
    """Total absolute volume of all solid children.
    所有子件体积的绝对值之和（处理 OCP 导出后法向翻转导致负体积的情况）。"""
    total = 0.0
    for child in getattr(compound, "children", []):
        try:
            v = child.volume
            total += abs(v) if v is not None else 0.0
        except Exception:
            pass
    return total


def check_compound(compound, slug):
    """
    Validate a Compound against the schema for the given slug.
    验证 Compound 子件是否符合指定 slug 的 schema。

    Args:
        compound: build123d Compound object
        slug: factory slug key (e.g. "ball_bearing", "mr_bearing")

    Returns:
        dict:
            pass       — bool: overall pass/fail
            slug       — str
            found      — list[str]: detected child label suffixes
            missing    — list[str]: required but absent
            extras     — list[str]: unexpected children
            ball_count — int: number of ball_NN children (0 if N/A)
            issues     — list[dict]: structured issue list (for diagnose)
    """
    schema = COMPOUND_SCHEMAS.get(slug)
    if schema is None:
        return {
            "pass": None,
            "slug": slug,
            "note": f"No schema for slug '{slug}' — skipping compound check",
            "found": [],
            "missing": [],
            "extras": [],
            "ball_count": 0,
            "issues": [],
        }

    children = _child_labels(compound)
    label_map = {suffix: child for suffix, child in children}
    all_suffixes = list(label_map.keys())
    total_vol = _total_volume(compound) or 1.0  # avoid div/0

    issues = []
    missing = []

    # ── Check required_exact children ──
    for name, rules in schema.get("required_exact", {}).items():
        if name not in label_map:
            missing.append(name)
            issues.append({
                "type": "missing_child",
                "param": name,
                "detail": f"Required child '{name}' not found in Compound",
                "fix_size": "M",
                "fix_action": f"{slug}.py: 检查 make_{slug} 是否生成并标注 '{name}' 子件",
            })
            continue
        child = label_map[name]
        vol = abs(getattr(child, "volume", 0) or 0)
        vol_pct = vol / total_vol * 100
        min_pct = rules.get("volume_pct_min", 0)
        if vol_pct < min_pct:
            issues.append({
                "type": "volume_too_small",
                "param": name,
                "detail": f"'{name}' volume {vol_pct:.1f}% of total, expect ≥{min_pct}%",
                "fix_size": "M",
                "fix_action": f"{slug}.py: 检查 '{name}' 几何生成，体积占比过小",
            })

    # ── Check required_prefix children ──
    ball_count = 0
    for prefix, rules in schema.get("required_prefix", {}).items():
        matched = [s for s in all_suffixes if s.startswith(prefix)]
        ball_count += len(matched)
        count_min = rules.get("count_min", 1)
        count_max = rules.get("count_max", 9999)
        if len(matched) < count_min:
            issues.append({
                "type": "missing_child",
                "param": f"{prefix}* (count)",
                "detail": f"Found {len(matched)} '{prefix}*' children, expect ≥{count_min}",
                "fix_size": "M",
                "fix_action": f"_bearing_geometry.py: 检查 n_balls 计算，当前生成 {len(matched)} 颗",
            })
        elif len(matched) > count_max:
            issues.append({
                "type": "extra_child",
                "param": f"{prefix}* (count)",
                "detail": f"Found {len(matched)} '{prefix}*' children, expect ≤{count_max}",
                "fix_size": "S",
                "fix_action": f"_bearing_geometry.py: n_balls 超出上限 {count_max}，检查 BALL_PITCH_RATIO",
            })

    # ── Known extras (not in required + optional) ──
    known = (
        set(schema.get("required_exact", {}).keys())
        | set(schema.get("optional_exact", []))
        | {s for s in all_suffixes if any(s.startswith(p) for p in schema.get("required_prefix", {}))}
    )
    extras = [s for s in all_suffixes if s not in known and not any(s.startswith(p) for p in schema.get("required_prefix", {}))]

    passed = len(missing) == 0 and not any(i["type"] == "volume_too_small" for i in issues)

    return {
        "pass": passed,
        "slug": slug,
        "found": all_suffixes,
        "missing": missing,
        "extras": extras,
        "ball_count": ball_count,
        "issues": issues[:3],  # cap at 3
    }


def format_check_result(result):
    """Human-readable summary of compound check.
    输出可读的子件检查摘要。"""
    lines = []
    slug = result.get("slug", "?")
    passed = result.get("pass")
    status = "PASS" if passed else "FAIL" if passed is False else "SKIP"
    lines.append(f"Compound check [{status}] — {slug}")
    if result.get("note"):
        lines.append(f"  Note: {result['note']}")
        return "\n".join(lines)

    found = result.get("found", [])
    ball_count = result.get("ball_count", 0)
    lines.append(f"  Children found ({len(found)}): {', '.join(found) or '—'}")
    if ball_count:
        lines.append(f"  Ball count: {ball_count}")
    for m in result.get("missing", []):
        lines.append(f"  MISSING: {m}")
    for i in result.get("issues", []):
        lines.append(f"  [{i['fix_size']}] {i['type']}: {i['detail']}")
        lines.append(f"       fix: {i['fix_action']}")
    return "\n".join(lines)


# ── CLI ──

if __name__ == "__main__":
    import argparse, sys

    parser = argparse.ArgumentParser(description="Compound sub-component validator")
    parser.add_argument("--slug", required=True, help="Factory slug (e.g. ball_bearing)")
    parser.add_argument("--model", required=True, help="Model key (e.g. 608ZZ)")
    parser.add_argument("--list-schemas", action="store_true", help="List available schemas")
    args = parser.parse_args()

    if args.list_schemas:
        print("Available schemas:", list(COMPOUND_SCHEMAS.keys()))
        sys.exit(0)

    # Import factory and run
    sys.path.insert(0, "/Users/liyijiang/work/build123d-parts-lib")
    slug_to_module = {
        "ball_bearing": "build123d_parts_lib.parts.bearings.ball_bearing",
        "mr_bearing":   "build123d_parts_lib.parts.bearings.mr_bearing",
        "flanged_bearing": "build123d_parts_lib.parts.bearings.flanged_bearing",
    }
    slug_to_fn = {
        "ball_bearing": "make_ball_bearing",
        "mr_bearing":   "make_mr_bearing",
        "flanged_bearing": "make_flanged_bearing",
    }

    mod_name = slug_to_module.get(args.slug)
    fn_name  = slug_to_fn.get(args.slug)
    if not mod_name:
        print(f"Unknown slug: {args.slug}")
        sys.exit(1)

    import importlib
    mod = importlib.import_module(mod_name)
    fn  = getattr(mod, fn_name)
    compound = fn(args.model)

    result = check_compound(compound, args.slug)
    print(format_check_result(result))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    sys.exit(0 if result["pass"] else 1)
