# ADR-0002: 配方执行器与代码生成器必须行为等价

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：部分。存在参数漂移与拒绝时机/错误类型不一致。

## Context

配方（recipe）是同一份 JSON 的两种消费方式：

- `generate_from_recipe()` 直接执行，供 CLI、库调用和 AI agent 使用；
- `recipe_to_python()` 把配方展开为可读可改的独立 Python 脚本，供用户二次编辑。

历史上已出现两次两条路径分叉（`0c37892` 统一 op dispatch、`6741d18` 统一 `texture` 首步约束），说明“两套手写实现靠自觉保持一致”不可靠。当前仍有分叉：

- `_op_shading` 传入 `noise_var`（`recipe.py:93-99`），`_emit_shading` 未输出（`recipe.py:302-305`）；
- `_op_material` 传入 `seed`（`recipe.py:102-107`），`_emit_material` 未输出（`recipe.py:308-311`）；
- 皮肤配方带 `output_dir` 时执行器在步骤跑完后才检查画布类型（若同时给 `output`，会先写出文件）并抛 `ValueError`（`recipe.py:282-291`），代码生成器却输出 `s.save_faces(...)`（`recipe.py:461-464`），运行时报 `AttributeError`；
- step 缺少 `op` 时执行器报 “unknown op None”，生成器先触发 `KeyError`。

## Decision

1. **执行器与代码生成器是同一配方契约的两个实现，必须对每个合法配方产生相同的画布字节与输出文件，对每个非法配方以同一规则拒绝。**
2. 画布来源规则一致：`steps[0].op == "texture"` 是创建 `Texture` 的唯一入口，出现在后续步骤一律报 “must be the first step”；否则创建 `Skin`（可带 `base` 模板）。
3. 画布能力规则一致：`output_dir` 仅允许 `Texture`；`face` / `hair` / `band` / `decorate` 仅允许 `Skin`；两种路径都要在写入任何输出前完成这些校验。
4. **所有影响执行结果的字段都必须进入 emitter 或默认值表**。新增 op 或新增字段时，必须同时更新 `OPS`、`_EMITTERS` 并对拍，不允许只测“能运行”。
5. 配方代码生成器保持“自包含脚本”定位：不依赖配方运行时，导入生成脚本所需的库函数。

## Consequences

- 同一配方两条路径的输出可用 `img.tobytes()` 与输出产物字节比较验证。
- 需要参数化的 parity 测试覆盖每个 op 的全部字段（至少 `shading` 的 `noise_var`/`seed`、`material` 的 `seed`、`output_dir`/非法 step）。
- 在漂移修复前，调用 `recipe_to_python()` 生成脚本并执行，其画面可能与 `generate_from_recipe()` 直接执行不同；属于已知缺陷。
- 更稳妥的长期形态是执行器与 emitter 共享一份“字段 → 默认值”声明，从结构上消除双侧手写默认值。

## 实现位置

- `src/skinlib/recipe.py:90-292` — 执行器
- `src/skinlib/recipe.py:295-465` — 代码生成器
- `tests/test_recipe.py` — 现有 parity 测试（覆盖 pattern 与 texture，尚未覆盖 shading/material 的全部字段）
