#!/usr/bin/env python3
"""
OCP CAD Viewer Screenshot Generator
OCP CAD Viewer 多角度截图生成

Generates 7 standard-view screenshots of a CAD solid via OCP CAD Viewer.
通过 OCP CAD Viewer 自动截取 7 个标准视角截图。
"""

import os
import time


STANDARD_VIEWS = ["ISO", "FRONT", "BACK", "TOP", "BOTTOM", "RIGHT", "LEFT"]


def generate_screenshots(solid, output_dir, prefix="model", views=None, delay=0.8):
    """
    Generate standard-view screenshots via OCP CAD Viewer.
    用 OCP CAD Viewer 自动截标准视角截图。

    Args:
        solid: build123d solid object
        output_dir: directory to save screenshots
        prefix: filename prefix (default "model")
        views: list of view names to capture (default: all 7)
        delay: seconds to wait after show() for render (default 0.8)

    Returns:
        dict with "status" ("OK" or "SKIP") and "screenshots" {view: path}
    """
    try:
        from ocp_vscode import show, set_port, Camera, save_screenshot
        from ocp_vscode.comms import port_check
        from ocp_vscode.state import get_ports
    except ImportError:
        return {"status": "SKIP", "reason": "ocp_vscode not available"}

    active_port = next((int(p) for p in get_ports() if port_check(int(p))), None)
    if not active_port:
        return {"status": "SKIP", "reason": "OCP Viewer not running"}

    set_port(active_port)
    os.makedirs(output_dir, exist_ok=True)

    cam_map = {
        "ISO": Camera.ISO,
        "FRONT": Camera.FRONT,
        "BACK": Camera.BACK,
        "TOP": Camera.TOP,
        "BOTTOM": Camera.BOTTOM,
        "RIGHT": Camera.RIGHT,
        "LEFT": Camera.LEFT,
    }

    if views is None:
        views = STANDARD_VIEWS

    screenshots = {}
    for view_name in views:
        cam = cam_map.get(view_name)
        if cam is None:
            continue
        show(solid, names=[prefix], reset_camera=cam)
        time.sleep(delay)
        path = os.path.join(output_dir, f"{prefix}_{view_name}.png")
        save_screenshot(path)
        screenshots[view_name] = path

    return {"status": "OK", "screenshots": screenshots}
