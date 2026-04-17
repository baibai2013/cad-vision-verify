"""Tests for vision_probe.py — Vision API proxy probe with caching.
Vision API 代理探测 + 缓存的单元测试。"""
import os
import sys
import json
import time
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))


def test_probe_returns_dict_when_no_sdk():
    """probe_vision_support returns unsupported when anthropic SDK missing.
    当 anthropic SDK 不可用时返回 unsupported。"""
    from vision_probe import probe_vision_support
    result = probe_vision_support()
    assert isinstance(result, dict)
    assert "supported" in result


def test_cache_write_and_read():
    """Cache stores probe result and reads it back within TTL.
    缓存写入后在 TTL 内可读回。"""
    from vision_probe import write_cache, read_cache
    with tempfile.TemporaryDirectory() as tmpdir:
        cache_path = os.path.join(tmpdir, "vision_probe_cache.json")
        data = {"supported": True, "model": "test"}
        write_cache(cache_path, data)
        result = read_cache(cache_path, ttl_seconds=3600)
        assert result is not None
        assert result["supported"] is True


def test_cache_expired():
    """Cache returns None when TTL expired.
    缓存过期时返回 None。"""
    from vision_probe import write_cache, read_cache
    with tempfile.TemporaryDirectory() as tmpdir:
        cache_path = os.path.join(tmpdir, "vision_probe_cache.json")
        data = {"supported": True, "model": "test", "timestamp": time.time() - 100000}
        with open(cache_path, "w") as f:
            json.dump(data, f)
        result = read_cache(cache_path, ttl_seconds=3600)
        assert result is None


def test_cache_missing_file():
    """Cache returns None when file doesn't exist.
    缓存文件不存在时返回 None。"""
    from vision_probe import read_cache
    result = read_cache("/nonexistent/path/cache.json", ttl_seconds=3600)
    assert result is None


def test_check_opencv():
    """check_opencv returns bool.
    check_opencv 返回布尔值。"""
    from vision_probe import check_opencv
    result = check_opencv()
    assert isinstance(result, bool)


def test_check_ocp():
    """check_ocp returns bool (likely False in test env).
    check_ocp 返回布尔值（测试环境大概率 False）。"""
    from vision_probe import check_ocp
    result = check_ocp()
    assert isinstance(result, bool)


def test_decide_mode_no_refs():
    """decide_mode returns skip when no reference images.
    无参考图时 decide_mode 返回 skip。"""
    from vision_probe import decide_mode
    result = decide_mode(contract={}, ref_dir="/nonexistent/dir")
    assert result == "skip"
