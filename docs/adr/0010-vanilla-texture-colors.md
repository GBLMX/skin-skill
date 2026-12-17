# ADR-0010: 原版贴图颜色提取：读取本地素材测量，不做 block ID 解析

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现（3.6.0）

## Context

用户需要从 Minecraft 原生贴图提取颜色。现有 `sampling.py` 只能对任意图像取主色，`gamedata.py`（minebase）只提供注册表/版本/tint 等事实，不提供贴图 PNG。Minecraft 贴图资产位于客户端 jar/资源包中（Java 资源包通常为 `assets/<namespace>/textures/...`），社区也维护按版本组织的素材仓库（如 PrismarineJS/minecraft-assets 的 `data/<version>/blocks/*.png` 与 `items/*.png`）。

关键边界：

- **block ID 不等于单个 PNG**：例如 `grass_block` 对应 `grass_block_top`、`grass_block_side` 等多个纹理；1.13+ 发生 flattening 重命名，Bedrock 资源包路径是 `textures/blocks/...`。因此如果 API 把 block 名当作纹理名，`grass_block` 之类的注册表名会直接找不到文件。
- 不能随包分发 Mojang 贴图，也不应自动下载客户端；库只能读取用户提供的本地素材。
- 贴图的“精确像素色板”“平均色”“按亮度排序的 ramp”是不同测量，不能合并成一个模糊的“主色”。

## Decision

1. **输入单位是纹理资源名/路径，不是 block ID**：
   - `extract_texture_colors(source, texture=...)` 的 `texture` 参数接受纹理资源名或相对路径，例如 Java 1.13+ 的 `"block/stone"` / `"block/grass_block_top"`、完整路径 `"assets/minecraft/textures/block/stone.png"`，或 Bedrock 的 `textures/blocks/stone.png` / `"blocks/stone"`（由 layout 决定）；
   - 不接受 `grass_block` 这类 block ID；遇到缺少纹理的 block ID 风格名称时抛出错误，并提示“这是 block ID 还是纹理名？”及可用的布局/路径示例，不猜测 `_top`/`_side`；
   - **block → 多面纹理**（含方块模型 JSON、blockstates、版本 flattening、Bedrock 变体）属于 `gamedata`/模型资源解析层，不是颜色测量函数；v1 不提供自动解析。调用者先解析出纹理资源名，再逐个调用测量函数。后续如添加 `resolve_block_textures(...)`，应作为独立 API 并明确版本/模型语义。
2. **支持显式来源适配器，不做网络下载**：
   - 直接 PNG 路径或 `PIL.Image`；
   - Java 客户端 jar / 资源包 zip / 解压后的资源包根目录：按 `assets/<namespace>/textures/<texture>` 查找（默认 `namespace="minecraft"`，支持 `minecraft:` 前缀和已带 `textures/` 前缀的输入规范化）；
   - PrismarineJS `minecraft-assets` checkout：查找 `data/<version>/blocks/<name>.png` 或 `items/<name>.png`（可传 checkout 根 + version，或直接传 version 目录）；
   - Bedrock 资源包目录/zip：显式 `edition="bedrock"`，按 `textures/blocks/...`、`textures/items/...` 查找；Bedrock APK 与自定义模型解析不在 v1 范围；
   - 拒绝 `..` 等路径穿越，错误信息列出尝试过的候选路径；读取 zip/jar 后必须关闭句柄。
3. **测量 API 分层**：
   ```python
   class VanillaAssets:                    # 可复用/可关闭的素材读取器
       @classmethod
       def open(cls, source, *, edition="java", version=None,
                namespace="minecraft") -> "VanillaAssets": ...
       def texture(self, texture: str) -> Image.Image: ...
       def colors(self, texture: str, n=8, *,
                  quantize=False, alpha_min=128,
                  sort="frequency", weights=False): ...
       def stats(self, texture: str, ...) -> TextureStats: ...

   extract_texture_colors(source, texture=None, n=8, *,
                          quantize=False, alpha_min=128,
                          sort="frequency") -> list[Color]
   texture_stats(source, texture=None, ...) -> TextureStats
   ```
   - `TextureStats` 至少包含：`colors`、`weights`（归一化到 1 的不透明像素占比）、`average`（合格像素平均色；无合格像素为 `None`）、`opaque_pixels`、`size`；
   - 默认 `quantize=False`，保留像素画精确色；`quantize=True` 使用现有分箱策略供噪声/大图使用；
   - 默认 `alpha_min=128` 过滤透明/近透明像素；`sort="frequency"`（默认）或 `"luminance"`（暗→亮；使用感知亮度，优先 Oklab L，见 ADR-0009）；
   - 全透明贴图返回空色板/空权重，`average is None`，不抛异常；文件缺失/名称错误抛 `KeyError`/`ValueError`（具体统一为带候选列表的 `ValueError` 或 `FileNotFoundError`，实现时固定并测试）；
   - 复用 `sampling.palette_of_image` 的像素统计逻辑（通过共享 helper 支持 `alpha_min`/权重），不复制颜色计数算法。
4. **CLI**：`mc-skin sample <source> --texture <name> [--colors N] [--quantize] [--sort ...]` 作为 `sample` 的扩展；source 为 jar/zip/资源包目录时要求 `--texture`，普通 PNG 保持现有行为。
5. **许可与版本边界**：本库不分发 Mojang 资产；文档说明如何从用户自己的客户端 jar、资源包或 `minecraft-assets` 本地目录读取；版本差异由来源布局和用户传入的资源名决定，不在贴图测量层偷偷猜文件名。

## Consequences

- 传入 block ID（如 `grass_block`）会快速、明确地失败，不会静默读取错误贴图；多面方块的调用者需先取得各面纹理名并分别测量（或未来由独立模型解析 API 完成）。
- Java 1.13+ flattening 和 Bedrock 路径差异由 `edition`/layout 适配器与调用者资源名处理；v1 不保证自动映射旧版别名。
- 精确色板/权重/平均色/亮度 ramp 可同时支持 pixel art 复刻和方块材质匹配，符合“测量是事实、选色是设计决策”的边界。
- 需要合成 zip/jar/目录/minecraft-assets 测试，且用透明、半透明、全透明和错误 block ID 做边界测试。

## 计划实现位置

- `src/skinlib/vanilla.py`（新增）— 来源适配器、`VanillaAssets`、`TextureStats`、`extract_texture_colors`
- `src/skinlib/sampling.py` — 共享像素计数/权重 helper
- `src/skinlib/__init__.py` — 公开导出
- `src/skinlib/cli.py` — `sample --texture`
- `tests/test_vanilla.py`（新增）、`tests/test_sampling.py` — 来源布局与测量边界测试
