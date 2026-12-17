# Architecture Decision Records

本目录记录 skin-skill（`mc-skin` / `skinlib`）的架构决策。ADR 只记录**决策与后果**，不替代 README、参考文档或实现计划。

## 索引

| ADR | 决策 | 状态 | 实现 |
|---|---|---|---|
| [0001](0001-canvas-protocol.md) | Skin 与 Texture 共用最小画布协议 | Accepted | 已实现 |
| [0002](0002-recipe-dual-path-parity.md) | 配方执行器与代码生成器必须行为等价 | Accepted | 已实现（3.6.0）：参数/拒绝时机/错误类型对齐，含 parity 测试 |
| [0003](0003-renderer-coordinate-contract.md) | 3D 渲染的坐标、面映射、剔除与构图契约 | Accepted | 已实现：面映射/剔除/居中修复，含像素内容测试 |
| [0004](0004-optional-vanilla-data-boundary.md) | 原版数据层是懒加载的可选边界 | Accepted | 已实现 |
| [0005](0005-resource-pack-writer.md) | 资源包写出器先校验后落盘、只替换不新增 | Accepted | 已实现（3.6.0）：原子 staging、旧目录清理、zip 替换与名称校验 |
| [0006](0006-turnaround-and-manifest.md) | 固定 8 视角 turnaround 与 JSON manifest | Accepted | 已实现 |
| [0007](0007-library-first-scope.md) | 项目以 Python 库和 CLI 工具为主，skill 文档降级为参考 | Accepted | 已实现（3.6.0）：README/元数据库优先；references/agent guide 已迁移到 docs，examples 已删除 |
| [0008](0008-composable-skin-templates.md) | 局部模板、双层模板与多模板组合 | Accepted | 已实现（3.6.0） |
| [0009](0009-color-mixing-and-ramps.md) | 颜色混合、色彩空间与自动渐变 ramp | Accepted | 已实现（3.6.0） |
| [0010](0010-vanilla-texture-colors.md) | 原版贴图颜色提取：本地素材测量，不做 block ID 解析 | Accepted | 已实现（3.6.0） |

## 约定

- `Proposed` 表示尚待实现/确认的设计提案；`Accepted` 表示当前设计以此为准；实现状态单独标注。
- 改变已接受决策时新增 ADR，并标记旧 ADR 为 `Superseded by ADR-XXXX`，不要改写历史。
- 与 `README.md`、`docs/` 下文档冲突时，先确认规范来源，再修实现或文档。
