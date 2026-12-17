# ADR-0004: 原版数据层是懒加载的可选边界

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现

## Context

生成结果需要与原版版本对齐（注册表、发光属性、生物群系 tint、皮肤格式事实），但这些数据来自 `minebase`（内嵌 PrismarineJS `minecraft-data`，安装约 330 MB）。核心库只依赖 Pillow，不能因为数据查询能力而强制所有用户安装大数据集。

同时，注册表只能提供事实，不能提供美术决策：`minecraft-data` 没有贴图路径/尺寸、方块没有颜色、`Biome.color` 字段与游戏实际生物群系颜色不符。哪些信息可信、哪些是启发式必须明确。

## Decision

1. **依赖边界**：`minebase` 是可选 extra（`pip install "mc-skin[gamedata]"`）；导入 `skinlib` 或其任意核心模块永不导入 `minebase`。缺失时只有调用数据层才给出安装提示（库抛带 `INSTALL_HINT` 的 `ImportError`/`RuntimeError`，CLI 以 `SystemExit` 提示）。
2. **懒加载与缓存**：`gamedata` 内所有 `minebase` 访问延迟到函数调用；原始数据集按 `(edition, version)` 缓存，对外声明为只读共享映射；版本解析统一走 `resolve()`，未知版本报 `ValueError`。
3. **事实与决策分离**：
   - 来自数据的事实：版本/协议、注册表条目、`emitLight`、透明标志、材质组、tint 表、皮肤格式样本；
   - 来自名称的启发式：`family_of()` 风格族划分，明确不是注册表字段，随版本注册表推导；
   - 人工维护：`THEMES` 主题词表是可扩展的检索词汇，不伪装成原版数据；
   - 美术决策（颜色、`style`/`material`、物品剪影 `shape`）始终由调用者提供。
4. **可信度规则**：`tints()` / `biome_colors()` 的 tint 表是经核对的原版值，可直接用于配色；`Biome.color` 仅原样透传，不得用于绘制；方块没有颜色数据，颜色必须由调用者给出。
5. **贴图事实打包**：`texture_spec(name)` 只汇总注册表事实与风格族信息（kind、emissive、transparent、tint_group、material、style、family、states），供生成器决定是否自动灰度/自发光；它不包含具体贴图颜色或形状。

## Consequences

- 未装 extra 时核心皮肤/通用贴图生成（非注册表查询）完全可用；只有 `gamedata` 查询、按注册表名生成贴图、风格族批量与打包依赖额外安装。
- 版本升级只要 `minebase` 支持，不需要修改 `family_of`/版本表（`pack.py` 的 pack_format 表例外，独立维护）。
- 启发式族划分可能合并或拆分不符合命名规律的内容；`THEMES` 需要人工扩展。
- 测试策略必须区分两层：无 `minebase` 的核心测试与安装 extra 后的数据层测试。当前环境未安装 `minebase`，`tests/test_gamedata.py` 整模块被 `pytest.importorskip` 跳过（51 个测试函数），属于验证缺口。

## 实现位置

- `src/skinlib/gamedata.py:432-476` — 懒加载与缓存
- `src/skinlib/gamedata.py:107-143` — `family_of` 与 `THEMES`
- `src/skinlib/gamedata.py:751-811` — tint 表与可信配色
- `src/skinlib/gamedata.py:933-1012` — `texture_spec`
- `src/skinlib/texture.py:433-446` — `generate()` 懒桥接
- `tests/test_gamedata.py:13` — 无 minebase 时整模块跳过
