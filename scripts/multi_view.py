#!/usr/bin/env python3
"""
Multi-view Screenshot Generator → verify_temp
多角度截图，输出到 verify_temp/<session>/ 目录

Creates a timestamped session directory and captures 7 standard views
via OCP CAD Viewer. Compound parts (bearings, assemblies) get a longer
render delay to avoid async frame capture issues.
为 Compound 多子件零件自动加长渲染等待时间，避免 OCP 异步截帧问题。
"""

import os
import time
import json
from datetime import datetime

STANDARD_VIEWS = ["ISO", "FRONT", "BACK", "TOP", "BOTTOM", "RIGHT", "LEFT"]

# Delay per view (seconds). Compound with many children needs more time.
# 简单实体: 1.2s / Compound (轴承等 10+ 子件): 2.5s
DELAY_SIMPLE   = 1.2
DELAY_COMPOUND = 2.5


def make_session_dir(verify_temp, slug, model=""):
    """
    Create timestamped session directory under verify_temp.
    在 verify_temp 下创建带时间戳的 session 目录。

    Returns: (session_dir, screenshots_dir)
    """
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    suffix = f"{slug}_{model.lower().replace(' ', '_')}" if model else slug
    session_name = f"{ts}_{suffix}"
    session_dir = os.path.join(verify_temp, session_name)
    screenshots_dir = os.path.join(session_dir, "screenshots")
    os.makedirs(screenshots_dir, exist_ok=True)
    return session_dir, screenshots_dir


def _is_compound(solid):
    """Detect if solid is a Compound with multiple children (bearings, assemblies).
    检测是否为多子件 Compound（轴承/装配体）。"""
    children = getattr(solid, "children", None)
    return children is not None and len(children) > 3


def capture_multi_view(solid, screenshots_dir, slug="model", views=None, delay=None):
    """
    Capture standard-view screenshots via OCP CAD Viewer.
    通过 OCP CAD Viewer 截取标准视角图，保存到 screenshots_dir。

    Args:
        solid: build123d Solid or Compound object
        screenshots_dir: target directory (already created)
        slug: display name in OCP viewer
        views: list of view names to capture (default: all 7)
        delay: per-view delay in seconds (auto-detected if None)

    Returns:
        dict:
            status      — "OK" or "SKIP"
            reason      — failure reason (only on SKIP)
            screenshots — {view_name: absolute_path}
    """
    try:
        from ocp_vscode import show, set_port, Camera, save_screenshot
        from ocp_vscode.comms import port_check
        from ocp_vscode.state import get_ports
    except ImportError:
        return {"status": "SKIP", "reason": "ocp_vscode not available", "screenshots": {}}

    active_port = next((int(p) for p in get_ports() if port_check(int(p))), None)
    if not active_port:
        return {"status": "SKIP", "reason": "OCP Viewer not running", "screenshots": {}}

    set_port(active_port)

    if views is None:
        views = STANDARD_VIEWS

    if delay is None:
        delay = DELAY_COMPOUND if _is_compound(solid) else DELAY_SIMPLE

    cam_map = {
        "ISO":    Camera.ISO,
        "FRONT":  Camera.FRONT,
        "BACK":   Camera.BACK,
        "TOP":    Camera.TOP,
        "BOTTOM": Camera.BOTTOM,
        "RIGHT":  Camera.RIGHT,
        "LEFT":   Camera.LEFT,
    }

    screenshots = {}
    for view_name in views:
        cam = cam_map.get(view_name)
        if cam is None:
            continue
        show(solid, names=[slug], reset_camera=cam)
        time.sleep(delay)
        path = os.path.join(screenshots_dir, f"{view_name.lower()}.png")
        save_screenshot(path)
        screenshots[view_name] = path
        print(f"  [screenshot] {view_name:8s} → {os.path.basename(path)}")

    return {"status": "OK", "screenshots": screenshots}


def run_multi_view(solid, verify_temp, slug, model="", views=None, delay=None):
    """
    Full entry point: create session dir + capture 7 views.
    完整入口：创建 session 目录 + 截取 7 视角图。

    Args:
        solid:       build123d object
        verify_temp: project-level verify_temp root (e.g. "./verify_temp")
        slug:        factory slug (e.g. "ball_bearing")
        model:       model key (e.g. "608ZZ")
        views:       override view list (default: all 7)
        delay:       override per-view delay

    Returns:
        dict:
            session_dir    — absolute path to session directory
            screenshots    — {view_name: path}
            status         — "OK" or "SKIP"
            manifest_path  — path to manifest.json written in session_dir
    """
    session_dir, screenshots_dir = make_session_dir(verify_temp, slug, model)

    print(f"[multi_view] Session: {session_dir}")
    result = capture_multi_view(solid, screenshots_dir, slug=slug, views=views, delay=delay)

    # Write manifest
    manifest = {
        "slug": slug,
        "model": model,
        "session_dir": session_dir,
        "status": result["status"],
        "screenshots": result.get("screenshots", {}),
        "reason": result.get("reason", ""),
    }
    manifest_path = os.path.join(session_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    return {
        "session_dir": session_dir,
        "screenshots": result.get("screenshots", {}),
        "status": result["status"],
        "manifest_path": manifest_path,
    }


# ── CLI ──

if __name__ == "__main__":
    import argparse, sys

    parser = argparse.ArgumentParser(description="Multi-view screenshot → verify_temp")
    parser.add_argument("--slug",         required=True, help="Factory slug (e.g. ball_bearing)")
    parser.add_argument("--model",        required=True, help="Model key (e.g. 608ZZ)")
    parser.add_argument("--verify-temp",  default="./verify_temp", help="verify_temp root dir")
    parser.add_argument("--delay",        type=float, default=None, help="Per-view delay (s)")
    args = parser.parse_args()

    # Dynamic import of factory
    sys.path.insert(0, "/Users/liyijiang/work/build123d-parts-lib")
    slug_to = {
        "ball_bearing":    ("build123d_parts_lib.parts.bearings.ball_bearing",    "make_ball_bearing"),
        "mr_bearing":      ("build123d_parts_lib.parts.bearings.mr_bearing",      "make_mr_bearing"),
        "flanged_bearing": ("build123d_parts_lib.parts.bearings.flanged_bearing", "make_flanged_bearing"),
    }
    entry = slug_to.get(args.slug)
    if not entry:
        print(f"Unknown slug: {args.slug}. Available: {list(slug_to)}", file=sys.stderr)
        sys.exit(1)

    import importlib
    mod = importlib.import_module(entry[0])
    solid = getattr(mod, entry[1])(args.model)

    result = run_multi_view(solid, args.verify_temp, args.slug, args.model, delay=args.delay)
    print(f"[done] {result['status']} — session: {result['session_dir']}")
    if result["screenshots"]:
        for v, p in result["screenshots"].items():
            print(f"  {v}: {p}")
    sys.exit(0 if result["status"] == "OK" else 1)
