# ADR-0002: 配方执行器与代码生成器必须行为等价

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现（3.6.0）。执行器与代码生成器的参数、拒绝时机和错误类型已对齐，并补充 parity 测试。

## Context

配方（recipe）是同一份 JSON 的两种消费方式：

- `generate_from_recipe()` 直接执行，供 CLI、库调用和 AI agent 使用；
- `recipe_to_python()` 把配方展开为可读可改的独立 Python 脚本，供用户二次编辑。

修复前存在以下分叉（现已修复并加入回归测试）：

- `_op_shading` 传入 `noise_var`、`_op_material` 传入 `seed`，但两个 emitter 未输出；
- 皮肤配方带 `output_dir` 时执行器在写出 `output` 后才拒绝，代码生成器却输出 `s.save_faces(...)`；
- step 缺少 `op` 时执行器报 “unknown op None”，生成器先触发 `KeyError`；
- texture 配方里的皮肤专属 op 在代码生成阶段未统一拒绝。

## Decision

1. **执行器与代码生成器是同一配方契约的两个实现，必须对每个合法配方产生相同的画布字节与输出文件，对每个非法配方以同一规则拒绝。**
2. 画布来源规则一致：`steps[0].op == "texture"` 是创建 `Texture` 的唯一入口，出现在后续步骤一律报 “must be the first step”；否则创建 `Skin`（可带 `base` 模板）。
3. 画布能力规则一致：`output_dir` 仅允许 `Texture`；`face` / `hair` / `band` / `decorate` 仅允许 `Skin`；两种路径都要在写入任何输出前完成这些校验。
4. **所有影响执行结果的字段都必须进入 emitter 或默认值表**。新增 op 或新增字段时，必须同时更新 `OPS`、`_EMITTERS` 并对拍，不允许只测“能运行”。
5. 配方代码生成器保持“自包含脚本”定位：不依赖配方运行时，导入生成脚本所需的库函数。

## Consequences

- 同一配方两条路径的输出可用 `img.tobytes()` 与输出产物字节比较验证。
- parity 测试覆盖 `shading` 的 `noise_var`/`seed`、`material` 的 `seed`、`output_dir`/非法 step 与 texture 专属 op。
- 当前执行器与 emitter 仍各自维护 op 参数默认值（例如 `noise_var=6`）；新增字段时必须同步更新 `OPS`、`_EMITTERS` 并补对拍测试。
- 更稳妥的长期形态是执行器与 emitter 共享一份“字段 → 默认值”声明，从结构上消除双侧手写默认值。

## 实现位置

- `src/skinlib/recipe.py` — 执行器与代码生成器
- `tests/test_recipe.py` — recipe 执行/代码生成 parity 与非法输入测试
