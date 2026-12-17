# ADR-0005: 资源包写出器先校验后落盘、只替换不新增

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：部分。模型/面集预校验已实现；写入阶段原子性与旧文件清理未实现。

## Context

`build_pack` 把生成的方块/物品贴图写成 Java 资源包。资源包只能**替换**游戏已存在的资产，不能通过覆盖文件新增方块或物品；因此默认命名空间 `minecraft` 必须同时覆盖 vanilla 模型与 blockstates，否则新贴图不会生效。

生成器只产出两种方块形态（`top`/`side`/`bottom` 三面立方体与单面 `cube_all`）与单面物品图标。若把不支持的面集写到一半才报错，目录目标会留下看似可用的半成品包。另外，资源包格式随版本变化，1.21.9 起 `pack.mcmeta` 改用 `min_format`/`max_format`，快照版本不在版本表中。

## Decision

1. **只替换不新增**：默认 `namespace="minecraft"`，资源包写出贴图、模型、blockstates 与 `pack.mcmeta`；允许自定义 namespace，但语义仍是覆盖对应资源。带状态变体的方块（楼梯、门等）在包内只保留一个模型，所有状态共用（已知限制）。
2. **形态校验先于写入**：方块只接受 `("top", "side", "bottom")` 或单面 `Texture`；物品只接受单面 `Texture`。任何不支持的面集、缺少版本/format、空包都在写任何文件之前抛 `ValueError`，校验失败不得创建目录或 zip。
3. **格式解析**：
   - `pack_format(version)` 只接受版本表覆盖的 Java 正式版；
   - 未知/快照版本必须显式传 `format=`，否则报错；
   - 版本 ≥ 1.21.9 写 `min_format`/`max_format`，更早版本或无法解析的版本写遗留 `pack_format`。
4. **失败不留半成品**：校验失败不得产生任何输出；写入阶段失败也不应留下一个看起来可加载的包。当前只保证了校验阶段，目录目标直接写入且不清理重建目录中的旧文件，zip 目标直接覆盖写出；写入原子性与旧文件清理是待补项。
5. **文件名边界**：`blocks`/`items` 的 `name` 直接拼到 `assets/<namespace>/...` 路径；调用者需传合法资源名，当前不对 `..`/分隔符做路径安全校验（待补项）。

## Consequences

- 正常生成流程只需提供 `Texture` 映射即可得到可加载资源包；`tests/test_pack.py` 的“每个纹理引用都能解析”测试保护模型/贴图路径一致。
- 快照/模组版本不会误用近似 pack format，必须显式给出 `format`。
- 在原子写入实现前，失败的写盘操作（磁盘错误、中断）或对既有目录重复打包可能留下残留文件；不应在脚本中把失败的 `build_pack` 目录当可用包。
- 不支持自定义方块模型形状；需要复杂模型时应使用专门的包生成器或手写模型 JSON。

## 实现位置

- `src/skinlib/pack.py:95-130` — `pack_format` / `pack_meta`
- `src/skinlib/pack.py:136-166` — 模型与 blockstate 构造
- `src/skinlib/pack.py:186-240` — `build_pack`
- `tests/test_pack.py` — 布局、namespace、拒绝未知形态、引用可解析测试
