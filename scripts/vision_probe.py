#!/usr/bin/env python3
"""
Vision API Probe + Environment Detection
Vision API 代理探测 + 环境检测

Probes whether the current Anthropic API proxy supports multimodal (image) input.
Caches result for 24 hours to avoid repeated probe calls.
Also provides environment checks for OpenCV, OCP Viewer, and Pillow.
"""

import os
import sys
import json
import time

# ── Cache ──

CACHE_TTL = 86400  # 24 hours / 24 小时
DEFAULT_CACHE_DIR = os.path.join(os.path.dirname(__file__), "..", ".cache")


def write_cache(cache_path, data):
    """Write probe result to cache file with timestamp.
    将探测结果写入缓存文件（带时间戳）。"""
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    data["timestamp"] = time.time()
    with open(cache_path, "w") as f:
        json.dump(data, f)


def read_cache(cache_path, ttl_seconds=CACHE_TTL):
    """Read cached probe result. Returns None if expired or missing.
    读取缓存的探测结果。过期或不存在返回 None。"""
    try:
        with open(cache_path, "r") as f:
            data = json.load(f)
        ts = data.get("timestamp", 0)
        if time.time() - ts < ttl_seconds:
            return data
        return None
    except (FileNotFoundError, json.JSONDecodeError, KeyError):
        return None


# ── Vision API Probe ──

TINY_PNG_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4"
    "nGP4z8BQDwAEgAF/pooBPQAAAABJRU5ErkJggg=="
)


def probe_vision_support(cache_dir=None):
    """
    Probe whether the current API proxy supports image input.
    Sends a minimal 1x1 PNG (~68 bytes base64), consuming negligible tokens.
    Results are cached for 24 hours.
    探测当前 API 代理是否支持图片输入。结果缓存 24 小时。
    """
    # Check cache first / 先检查缓存
    if cache_dir is None:
        cache_dir = DEFAULT_CACHE_DIR
    cache_path = os.path.join(cache_dir, "vision_probe_cache.json")
    cached = read_cache(cache_path)
    if cached is not None:
        return cached

    try:
        import anthropic
    except ImportError:
        result = {"supported": False, "reason": "anthropic SDK not installed"}
        write_cache(cache_path, result)
        return result

    try:
        client = anthropic.Anthropic()
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=50,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {
                        "type": "base64",
                        "media_type": "image/png",
                        "data": TINY_PNG_B64
                    }},
                    {"type": "text", "text": "Reply with the single word OK"}
                ]
            }]
        )
        result = {"supported": True, "model": "claude-sonnet-4-20250514"}
    except Exception as e:
        result = {"supported": False, "reason": str(e)}

    write_cache(cache_path, result)
    return result


# ── Environment Checks ──

def check_opencv():
    """Check if OpenCV is available.
    检查 OpenCV 是否可用。"""
    try:
        import cv2
        return True
    except ImportError:
        return False


def check_ocp():
    """Check if OCP CAD Viewer is running.
    检查 OCP CAD Viewer 是否运行中。"""
    try:
        from ocp_vscode.state import get_ports
        from ocp_vscode.comms import port_check
        active = next((int(p) for p in get_ports() if port_check(int(p))), None)
        return active is not None
    except (ImportError, StopIteration):
        return False


def check_pillow():
    """Check if Pillow (PIL) is available.
    检查 Pillow 是否可用。"""
    try:
        from PIL import Image
        return True
    except ImportError:
        return False


# ── Reference Image Matching ──

VIEW_KEYWORDS = {
    "BACK":   ["back", "rear", "behind", "\u80cc\u9762", "\u6444\u50cf\u5934"],
    "FRONT":  ["front", "screen", "\u6b63\u9762", "\u5c4f\u5e55"],
    "RIGHT":  ["right", "side", "\u53f3\u4fa7", "\u6309\u952e"],
    "LEFT":   ["left", "\u5de6\u4fa7"],
    "BOTTOM": ["bottom", "port", "\u5e95\u90e8", "usb", "\u5145\u7535"],
    "TOP":    ["top", "\u9876\u90e8"],
    "ISO":    ["iso", "angle", "3d", "\u5168\u666f", "\u7acb\u4f53"],
}


def match_ref_to_views(ref_dir, contract=None):
    """
    Match reference images to standard views by filename keywords.
    按文件名关键词将参考图匹配到标准视角。
    """
    if not ref_dir or not os.path.isdir(ref_dir):
        return {}

    matches = {}
    for img_file in os.listdir(ref_dir):
        if not img_file.lower().endswith((".jpg", ".png", ".jpeg", ".webp")):
            continue
        name_lower = img_file.lower()
        for view, kws in VIEW_KEYWORDS.items():
            if any(kw in name_lower for kw in kws):
                matches[view] = os.path.join(ref_dir, img_file)
                break

    return matches


# ── Mode Decision ──

def decide_mode(contract, ref_dir, cache_dir=None):
    """
    Auto-decide comparison mode based on available tools.
    根据可用工具自动决定比对模式。

    Priority: ai_vision > opencv > manual > skip
    """
    refs = match_ref_to_views(ref_dir, contract)
    if not refs:
        return "skip"

    if not check_ocp():
        if check_pillow():
            return "manual"
        return "skip"

    probe = probe_vision_support(cache_dir=cache_dir)
    if probe.get("supported"):
        return "ai_vision"

    if check_opencv():
        return "opencv"

    if check_pillow():
        return "manual"

    return "skip"


# ── CLI ──

if __name__ == "__main__":
    print("=== Vision Probe ===")
    result = probe_vision_support()
    print(f"Vision API: {json.dumps(result, indent=2)}")
    print(f"OpenCV: {check_opencv()}")
    print(f"OCP Viewer: {check_ocp()}")
    print(f"Pillow: {check_pillow()}")
