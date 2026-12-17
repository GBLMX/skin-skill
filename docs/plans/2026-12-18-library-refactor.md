# Library Refactor Implementation Plan

日期：2026-12-18
关联 ADR：ADR-0007、ADR-0008、ADR-0009、ADR-0010

## 当前状态（2026-12-18）

- Phase 1–3 已实现，版本 `3.6.0`：颜色空间/ramp、局部模板与组合、本地原版贴图取色。
- Phase 4 已完成库优先的 README 与元数据更新：`README.md`、`pyproject.toml`、`package.json`、`package-lock.json`、`skinlib.__version__` 同步为 `3.6.0`；ADR-0007..0010 状态更新为 Accepted。
- 未完成：`skills/` 到顶层 `examples/` 与 `docs/reference/` 的机械迁移。`skills/minecraft-skin/` 目前保留为 legacy 参考文档与示例，未宣告迁移完成。
- `mc-skin template` 目前支持按名称应用单个模板；`mc-skin template compose` 未实现（CLI 计划中的可选项）。

## 目标

把 `mc-skin` 定位为 Minecraft 材质/皮肤开发库和 CLI 工具，并补齐：

1. 局部模板、双层发型/服饰、模板组合；
2. 感知色彩混合与自动渐变 ramp；
3. 本地 Minecraft 原生贴图颜色提取；
4. 库优先的文档、元数据和组织结构。

## 非目标（v1）

- 不自动下载客户端/资产，不内置 Mojang 贴图；
- 不把 block ID 自动解析为多个纹理面（留给 `gamedata`/模型层，独立 API）；
- 不引入 numpy 或新的核心依赖；
- 不做编辑器 UI、撤销栈或复杂模板冲突系统；
- 不改变现有 RGB 默认颜色行为和破坏现有公开 API。

## 阶段

### Phase 1 — 颜色（ADR-0009）

交付：

- `colors.py`：Oklab/HSL 转换、`mix(..., space=...)`、`ramp(...)`、`gradient_stops(...)`；
- 保持 `mix`/`gradient`/`palette` 默认 RGB 行为；
- 公开导出与 `tests/test_colors.py` 覆盖：
  - 端点/步数/alpha/clamp；
  - Oklab/HSL 往返；
  - hue_shift 端点不变；
  - 旧 RGB 测试逐字保持通过。

### Phase 2 — 原生贴图颜色（ADR-0010）

交付：

- 新增 `vanilla.py` 与 `TextureStats` / `VanillaAssets` / `extract_texture_colors` / `texture_stats`；
- 来源：PNG/PIL、Java jar/zip/资源包根（`assets/<ns>/textures/...`）、PrismarineJS minecraft-assets checkout（`data/<version>/blocks|items/...`）、显式 Bedrock 资源包（`textures/blocks/...`）；
- 明确拒绝 block ID，错误提示纹理资源名示例；
- 复用 `sampling` 像素统计 helper；
- 测试使用合成 PNG/zip/目录，覆盖精确/量化、权重、alpha、亮度排序、缺失名称、路径穿越、全透明、四类来源。

### Phase 3 — 模板系统（ADR-0008）

交付：

- `templates.py`：`Template`、`SKIN_TEMPLATES`、`apply_template`、`compose_templates`、`template_from_skin`；
- 内置模板：`hair_short/long/ponytail/spiky`、`outfit_tunic/robe/armor/hoodie`、`accessory_belt/scarf`；
- 双层写 base/overlay；组合顺序覆盖、透明 no-op、不修改传入 base、同尺寸/模型约束；
- 整角色 `TEMPLATES` 保留兼容，并尽可能改为局部模板组合；
- 测试 64/128、steve/alex、叠加优先级、从皮肤导出模板、旧预设回归；必要时新增 `tests/test_composition.py`。

### Phase 4 — 定位、工具与文档（ADR-0007）

交付：

- README 以库/CLI 为主，补章节：模板组合、颜色/ramp、原版贴图颜色；
- `pyproject.toml`、`package.json`、`package-lock.json`、`skinlib.__version__` 统一版本（提议 3.6.0）；
- 顶层 `examples/` 与 `docs/reference/` 的机械迁移（保留素材许可说明），`skills/` 不再作为主入口；
- CLI 薄封装：`mc-skin sample --texture`、可选 `mc-skin template compose`；
- 更新 ADR 索引状态；如实现中改变决策，新增 ADR 而非改写历史。

## 验证与验收

- 阶段内先跑目标测试：`PYTHONPATH=src pytest -q tests/test_colors.py tests/test_sampling.py tests/test_templates.py ...`；
- 每阶段结束跑 `PYTHONPATH=src pytest -q`，并记录既有失败（当前已知 `tests/test_harmonize.py` 的 `pytest.approx()` 嵌套 tuple 断言）——若该失败仍与本次改动无关，不混入修复；
- 公开 API 冒烟：从 `skinlib` 顶层导入所有新增符号，CLI 用临时目录运行一次；
- 文档检查：ADR 相对链接有效、行号引用存在、`git diff --check` 通过、无新增缓存/意外文件。

## 风险与决策点

- 模板绘制跨 Alex/HD 的坐标一致性：统一使用逻辑 64px `Skin.pixel` 和 `region`，不直接写 `img.putpixel` 固定像素坐标；
- 原生贴图路径/版本差异：只做显式布局适配，不静默猜测；block→多面纹理解析明确排除在 v1；
- 色彩空间默认值：旧 API 保持 RGB；`ramp` 默认 Oklab；不做隐藏 `auto` 切换；
- 素材迁移：移动 `skills/` 内容前检查内部相对链接、示例脚本路径和 `examples/README.md` 许可说明。
