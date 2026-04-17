"""Tests for compare.py — three-mode comparison engine.
三模式比对引擎的单元测试。"""
import os
import sys
import json
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")
REF_IMG = os.path.join(FIXTURES, "ref_BACK.png")
MODEL_IMG = os.path.join(FIXTURES, "model_BACK.png")
CONTRACT_PATH = os.path.join(FIXTURES, "sample_contract.yaml")


def _load_contract():
    import yaml
    with open(CONTRACT_PATH) as f:
        return yaml.safe_load(f)


def test_opencv_returns_score():
    """OpenCV comparison returns a dict with overall_score 0-100.
    OpenCV 比对返回 0-100 的 overall_score 字典。"""
    from compare import compare_opencv
    result = compare_opencv(REF_IMG, MODEL_IMG, "BACK")
    assert isinstance(result, dict)
    assert "overall_score" in result
    assert 0 <= result["overall_score"] <= 100
    assert result["view"] == "BACK"
    assert result["overall_match"] in ("good", "fair", "poor")


def test_opencv_identical_images():
    """OpenCV returns high score for identical images.
    相同图片应返回高分。"""
    from compare import compare_opencv
    result = compare_opencv(REF_IMG, REF_IMG, "BACK")
    assert result["overall_score"] >= 90


def test_opencv_bad_path():
    """OpenCV returns score 0 for non-existent image.
    不存在的图片路径应返回 0 分。"""
    from compare import compare_opencv
    result = compare_opencv("/nonexistent.png", MODEL_IMG, "BACK")
    assert result["overall_score"] == 0


def test_manual_generates_image():
    """Manual mode generates a side-by-side comparison image.
    手动模式生成左右并排对比图。"""
    from compare import compare_manual
    with tempfile.TemporaryDirectory() as tmpdir:
        path = compare_manual(REF_IMG, MODEL_IMG, "BACK", tmpdir)
        assert os.path.exists(path)
        assert "compare_BACK" in path


def test_generate_report_pass():
    """Report with high scores returns PASS verdict.
    高分报告应返回 PASS 判定。"""
    from compare import generate_report
    comparisons = [
        {"view": "BACK", "overall_score": 90, "overall_match": "good",
         "checks": [], "missing_features": [], "suggestions": []},
        {"view": "RIGHT", "overall_score": 85, "overall_match": "good",
         "checks": [], "missing_features": [], "suggestions": []},
    ]
    report = generate_report(comparisons, {})
    assert report["verdict"] == "PASS"
    assert report["avg_score"] >= 80


def test_generate_report_fail():
    """Report with low scores returns FAIL verdict.
    低分报告应返回 FAIL 判定。"""
    from compare import generate_report
    comparisons = [
        {"view": "BACK", "overall_score": 40, "overall_match": "poor",
         "checks": [], "missing_features": ["camera"], "suggestions": ["fix it"]},
    ]
    report = generate_report(comparisons, {})
    assert report["verdict"] == "FAIL"
    assert report["n_issues"] > 0


def test_generate_report_warn():
    """Report with medium scores returns WARN verdict.
    中等分数报告应返回 WARN 判定。"""
    from compare import generate_report
    comparisons = [
        {"view": "BACK", "overall_score": 70, "overall_match": "fair",
         "checks": [], "missing_features": [], "suggestions": []},
    ]
    report = generate_report(comparisons, {})
    assert report["verdict"] == "WARN"
