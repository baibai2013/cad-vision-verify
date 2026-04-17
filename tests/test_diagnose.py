"""Tests for diagnose.py — root cause diagnosis engine.
根因诊断引擎的单元测试。"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))


def test_layer1_stage_a_failure():
    """Stage A (BRep) failure -> root cause C (code).
    Stage A (BRep) 失败 -> 根因 C (代码)。"""
    from diagnose import diagnose_failure
    l1 = {"verdict": "FAIL", "stage": "A"}
    result = diagnose_failure(l1, None, {}, {})
    assert len(result) == 1
    assert result[0]["root_cause"] == "C"
    assert result[0]["severity"] == "HIGH"


def test_layer1_stage_b_mapping_error():
    """Stage B with wrong param_map -> root cause B (contract).
    Stage B 映射错误 -> 根因 B (合同)。"""
    from diagnose import diagnose_failure
    l1 = {
        "verdict": "FAIL", "stage": "B",
        "failures": [{
            "feature": "camera",
            "dims": [{"param": "w", "status": "FAIL", "expected": 38.0, "actual": 30.0}]
        }]
    }
    contract = {"param_map": {}}  # missing mapping
    result = diagnose_failure(l1, None, contract, {})
    assert any(d["root_cause"] == "B" for d in result)


def test_layer1_stage_c_ordering():
    """Stage C ordering failure -> root cause C.
    Stage C 排序约束失败 -> 根因 C。"""
    from diagnose import diagnose_failure
    l1 = {
        "verdict": "FAIL", "stage": "C",
        "failures": [{
            "feature": "volume_btn",
            "constraints": [{"type": "ordering", "status": "FAIL", "detail": "wrong order"}]
        }]
    }
    result = diagnose_failure(l1, None, {}, {})
    assert any(d["root_cause"] == "C" for d in result)


def test_layer2_missing_feature():
    """Layer 2 missing feature -> root cause A+B.
    Layer 2 特征缺失 -> 根因 A+B。"""
    from diagnose import diagnose_failure
    l2 = {
        "verdict": "FAIL",
        "issues": [{"feature": "ir_blaster", "issue": "Missing in model"}]
    }
    result = diagnose_failure(None, l2, {}, {})
    assert any(d["root_cause"] == "A+B" for d in result)


def test_layer2_proportion_issue():
    """Layer 2 proportion issue -> root cause A.
    Layer 2 比例失调 -> 根因 A。"""
    from diagnose import diagnose_failure
    l2 = {
        "verdict": "FAIL",
        "issues": [{"feature": "body", "issue": "proportion too wide"}]
    }
    result = diagnose_failure(None, l2, {}, {})
    assert any(d["root_cause"] == "A" for d in result)


def test_layer2_position_poor():
    """Layer 2 position poor -> root cause B (tolerance too wide).
    Layer 2 位置偏差大 -> 根因 B (容差太松)。"""
    from diagnose import diagnose_failure
    l2 = {
        "verdict": "FAIL",
        "issues": [{"feature": "usb_c", "issue": "offset", "position_match": "poor"}]
    }
    result = diagnose_failure(None, l2, {}, {})
    assert any(d["root_cause"] == "B" for d in result)


def test_dedup_and_sort():
    """Diagnoses are deduplicated and sorted by severity.
    诊断结果去重并按严重度排序。"""
    from diagnose import diagnose_failure
    l1 = {
        "verdict": "FAIL", "stage": "C",
        "failures": [
            {"feature": "f1", "constraints": [
                {"type": "ordering", "status": "FAIL", "detail": "x"},
                {"type": "ordering", "status": "FAIL", "detail": "y"},  # dup
            ]},
        ]
    }
    result = diagnose_failure(l1, None, {}, {})
    # Should be deduplicated: same root_cause + target
    targets = [(d["root_cause"], d["target"]) for d in result]
    assert len(targets) == len(set(targets))


def test_can_auto_fix():
    """Root cause C is auto-fixable, root cause A is not.
    根因 C 可自动修复，根因 A 不可。"""
    from diagnose import can_auto_fix
    assert can_auto_fix([{"root_cause": "C"}]) is True
    assert can_auto_fix([{"root_cause": "B"}]) is True
    assert can_auto_fix([{"root_cause": "A"}]) is False
    assert can_auto_fix([{"root_cause": "A+B"}]) is False


def test_format_report():
    """format_report returns a non-empty string.
    format_report 返回非空字符串。"""
    from diagnose import format_report
    diagnoses = [
        {"root_cause": "C", "target": "code:f1", "detail": "wrong", "fix_action": "fix_code", "severity": "HIGH"}
    ]
    text = format_report(diagnoses, product="Test Product", variant="V1")
    assert "HIGH" in text
    assert "Test Product" in text
