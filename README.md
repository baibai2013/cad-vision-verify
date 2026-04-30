[English](README_EN.md) | 中文

# cad-vision-verify

CAD 模型视觉验证与参数诊断。对比模型截图与参考图，输出偶合度评分 + 根因诊断 + 修复路由。

## 功能

- **视觉比对**：CAD 模型截图 vs 参考图（产品照片），输出结构化偏差报告
- **根因诊断**：偏差来自数据源(A)、合同(B) 还是代码(C)，给出修复路由
- **自动降级**：根据环境自动选择最佳比对后端

## 比对模式（自动降级链）

| 优先级 | 模式 | 依赖 | 精度 |
|:---:|------|------|:---:|
| 1 | `ai_vision` | Anthropic Vision API | 高 |
| 2 | `opencv` | OpenCV (cv2) | 中 |
| 3 | `manual` | Pillow (PIL) | 人工 |
| 4 | `skip` | 无 | — |

## 文件结构

```
cad-vision-verify/
├── SKILL.md                    # Skill 定义 + 工作流协议
├── scripts/
│   ├── vision_probe.py         # Vision API 探测 + 24h 缓存
│   ├── screenshot.py           # OCP 7 视角自动截图
│   ├── compare.py              # 三模式比对引擎
│   ├── diagnose.py             # 根因诊断 A/B/C + 修复路由
│   └── verify_loop.py          # 完整验证闭环 + CLI 入口
├── references/
│   ├── constraint-types.md     # 约束类型速查
│   └── examples/
│       └── k70-report.json     # 示例验证报告
└── tests/
    ├── test_vision_probe.py    # 7 tests
    ├── test_compare.py         # 7 tests
    ├── test_diagnose.py        # 9 tests
    └── fixtures/               # 测试用 contract + 图片
```

## 快速开始

### 环境探测

```bash
python3 scripts/vision_probe.py
```

### 完整验证流程（CLI）

```bash
python3 scripts/verify_loop.py \
  --contract contract.yaml \
  --ref-dir references/product/images/ \
  --output-dir output/visual \
  --json
```

### 单独诊断

```bash
python3 scripts/diagnose.py \
  --l1-result layer1_result.json \
  --l2-result layer2_result.json \
  --contract contract.yaml
```

## 评分与判定

| 平均分 | 判定 | 动作 |
|--------|------|------|
| >= 80 | PASS | 通过，进入下一步 |
| 60-79 | WARN | 列出问题，用户决定 |
| < 60 | FAIL | 进入根因诊断 |

## 根因分类

| 根因 | 含义 | 能自动修？ | 修复目标 |
|:---:|------|:---:|---------|
| A | 数据源错误 | 不能 | params.md 数值 |
| B | 合同错误 | 能 | contract.yaml 约束 |
| C | 代码错误 | 能 | 建模代码 |

修复闭环上限：L1x3 + L2x2 + 跨层x2 = 总计 <= 5 轮。

## 与 build123d-cad 的关系

本 skill 是纯验证侧，不负责建模。build123d-cad 在 Step R4 建模完成后调用本 skill：

```
build123d-cad (建模) → Layer 1 PASS → cad-vision-verify (视觉验证)
                                           ↓
                                      PASS / WARN / FAIL + 诊断
                                           ↓
                          ← 返回结果，build123d-cad 根据诊断修复
```

## 依赖

| 依赖 | 必须？ | 用途 |
|------|:---:|------|
| PyYAML | 必须 | 解析 contract.yaml |
| Anthropic SDK | 可选 | ai_vision 模式 |
| OpenCV (cv2) | 可选 | opencv 模式 |
| Pillow (PIL) | 可选 | manual 模式 |
| OCP CAD Viewer | 可选 | 自动截图 |

## 运行测试

```bash
uv run --with pytest --with pyyaml --with opencv-python --with Pillow pytest tests/ -v
```

## 免责声明 / Disclaimer

本工具以辅助开发验证为目的，AI 视觉分析结果仅供参考，建议结合人工判断综合评估。自动截图功能依赖运行环境，不同版本配置下的行为可能存在差异。验收标准在 `contract.yaml` 中由用户自行定义与维护，本工具按现状提供，不对特定场景的验证效果作出保证。

*Provided for development assistance purposes. AI vision results are for reference — please combine with your own judgment. Verification criteria in `contract.yaml` are user-defined; this tool is provided as-is.*

---

## License / 许可

Apache License 2.0 — 商业可用，含专利授权条款。详见 [LICENSE](LICENSE)。
Apache License 2.0 — Commercial use allowed, with explicit patent grant. See [LICENSE](LICENSE).
