# ADR-0007: 项目以 Python 库和 CLI 工具为主，skill 文档降级为参考

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现（3.6.0）：README/元数据已库优先；references 迁移到 `docs/reference/`，agent guide 迁移到 `docs/agent-guide.md`，`skills/` 与 examples 已删除。

## Context

仓库当前同时承担两种身份：

- `skills/minecraft-skin/SKILL.md` 面向 pi agent 的 skill 指令与经验手册；
- `src/skinlib` 与 `mc-skin` CLI 是实际的 Python 库和工具，已有画布、材质、模板、渲染、打包、配方和数据层。

用户希望项目重构为 **Minecraft 材质和皮肤开发库**，从 skill 转为更偏向 Python 库和工具。与此同时，现有 API 已被测试和使用，不能因定位调整而破坏。

## Decision

1. **主交付物是 `skinlib` Python 库和 `mc-skin` CLI**。README、`pyproject.toml`、`package.json` 的标题、描述、关键词和入口说明都以库/工具为主；skill 文档不再定义项目主体，降级为可选参考材料。
2. **保持现有公开 API 兼容**：`Skin`、`Texture`、`render_*`、`pack`、`recipe`、`gamedata` 及现有模板/颜色函数不重命名、不删除；新能力作为可组合的新模块和 `skinlib` 顶层导出加入。
3. **依赖边界分层**：
   - 核心依赖仍然只有 Pillow；
   - `noise`（`opensimplex`）和 `gamedata`（`minebase`）保持可选 extra；
   - 原生贴图读取不能引入强制依赖，也不随包分发 Mojang 资产；只读取用户本地提供的客户端 jar、资源包或素材目录。
4. **模块职责边界**：
   - `colors.py`：颜色空间转换、混合、渐变/ramp；
   - `templates.py`：局部模板、模板组合、整角色预设；
   - `sampling.py` / `vanilla.py`：图像取色、原版贴图解析与测量；
   - `gamedata.py`：版本化注册表/格式事实（不承担贴图读取与颜色决策）；
   - `shading.py`、`patterns.py`、`materials.py`、`decoration.py`、`features.py` 仍是绘制原语，模板调用它们而不是复制实现；
   - CLI 是公开 API 的薄封装，不承载库语义。
5. **文档与示例重组**：库文档放在 `docs/`；references 迁移到 `docs/reference/`，SKILL 指南迁移到 `docs/agent-guide.md`；示例脚本/样图按用户要求从仓库删除，不随库分发，不要求运行时依赖 `skills/`。
6. **版本元数据统一**：`pyproject.toml`、`skinlib.__version__`、`package.json`、`package-lock.json` 在实施阶段同步；当前 `package-lock.json` 的陈旧版本需要校正。

## Non-goals

- 不引入 numpy、C 扩展或外部渲染器作为核心依赖；
- 不自动下载 Minecraft 客户端或资源包；
- 不把 CLI 扩展成大型编辑器；
- 不破坏现有整角色模板和 RGB 默认颜色行为。

## Consequences

- 新用户从 `pip install mc-skin`、Python API 和 CLI 文档进入，不再需要理解 skill 目录。
- 迁移后的设计参考与 agent guide 保留在 `docs/`，不再是安装/运行前提。
- 参考文档迁移后修复了相对链接；原 `skills/minecraft-skin/examples/` 及其素材许可清单已按用户要求删除，不再随仓库分发。
- 所有新增能力需同步更新 README、公开导出和测试，避免“库有功能但只有 skill 文档提到”。

## 实施计划

见 [docs/plans/2026-12-18-library-refactor.md](../plans/2026-12-18-library-refactor.md)。
