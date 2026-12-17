# ADR-0009: 颜色混合、色彩空间与自动渐变 ramp

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现（3.6.0）

## Context

现有 `colors.py` 已提供纯 sRGB 的 `mix(c1, c2, t)`、`shade`、`gray`、`blend`、`gradient` 和两段 `palette`。用户需要：

- 渐变色生成；
- 混合两种颜色的自动函数/算法；
- 更符合像素美术和感知色彩实践的颜色工具。

sRGB 分量线性插值只是数值插值，不是感知均匀插值；HSL/HSV 只是 sRGB 的参数化（不能正确预测感知亮度），CIELAB 在蓝色色相上存在偏差。Oklab（Björn Ottosson, 2020）面向感知亮度/彩度/色相，适合平滑渐变和可预测混色；像素美术社区还强调色相偏移（hue shifting）而非只有明度插值。现有 RGB 行为被测试和用户代码依赖，不能静默改变。

## Decision

1. **保留现有 RGB API 的默认语义**：
   - `mix(c1, c2, t)`、`gradient(c1, c2, steps)`、`palette(c1, c2, c3, steps)` 默认仍在 sRGB 中工作，返回 RGBA 四元组；
   - 为这些函数增加 keyword-only 的 `space`（`mix`/`gradient`/`palette` 可选），默认 `"rgb"`，不破坏既有调用和测试；
   - `t` 保持 clamp 到 `[0, 1]`；alpha 在 RGBA 中线性插值并 clamp；结果始终是可哈希的 4 元组。
2. **新增公开颜色空间转换**：
   - `rgb_to_oklab` / `oklab_to_rgb`：Oklab（D65）互转；
   - `rgb_to_hsl` / `hsl_to_rgb`：HSL 互转（不依赖第三方包）；
   - CIELAB 复用现有 `harmonize.rgb_to_lab` / `lab_to_rgb` 语义，避免第二套 Lab 定义；后续可把共享转换移到 `colors.py` 再由 `harmonize` 引用。
   - 所有转换必须可逆（在 8-bit 量化误差内），并对输入做范围 clamp。
3. **混合算法与“自动”原则**：
   - `mix(c1, c2, t, *, space="rgb")`：支持 `"rgb"`、`"hsl"`、`"oklab"`、`"lab"`；`space` 是显式参数；
   - **不提供隐式 `auto` 色彩空间选择**。新代码推荐显式使用 `space="oklab"`；默认空间固定且可覆盖，保证可复现、可测试，不把艺术选择藏在启发式里。
   - 新的双颜色渐变入口：
     ```python
     ramp(c1, c2, steps, *, space="oklab", hue_shift=0.0) -> list[Color]
     ```
     - `ramp` 是“两种颜色自动生成渐变色阶”的主入口：默认 Oklab，端点 `c1`/`c2` 原样保留；
     - `hue_shift` 是可选角度（度），通过中间色的 HSL 色相旋转实现，权重在端点为零（例如 `sin(pi * u)`），因此端点精确且偏移可预测；
     - `steps <= 1` 返回 `[c1]`，与现有 `gradient` 约定一致；`steps >= 2` 精确包含首尾；
     - 支持显式 `space="rgb"` 时退化为兼容的线性 sRGB 色阶。
   - `gradient_stops(stops, steps, *, space="oklab") -> list[Color]` 作为多段渐变入口；`palette` 保持三段 RGB 兼容。
4. **像素美术约束**：
   - 不私自添加随机抖动/noise；需要抖动时由调用者显式处理（后续可独立提供有序抖动工具）；
   - 自动 ramp 只是色阶起点，模板/用户可通过 `hue_shift` 或显式颜色参数覆盖；
   - 新增 `ramp` 默认 Oklab 用于感知平滑过渡，同时保留 RGB/HSL/Lab 以便精确复刻美术意图。
5. **与现有代码的连接**：
   - `shading.vertical_gradient` 等继续调用兼容 `colors.mix`；新模板如需渐变使用 `ramp`/`gradient_stops`，不修改既有 shading 默认输出；
   - 原生贴图取色的亮度排序可使用 Oklab 的感知亮度（见 ADR-0010）。

## Consequences

- 现有 `test_colors.py` 的 RGB 行为不变；新增测试覆盖 Oklab/HSL 往返、端点、alpha、clamp、步数和 hue_shift 端点不变量。
- 颜色计算纯 Python；64×64/128×128 皮肤规模下无需 numpy。
- 用户需要学习一个小的概念：选择色彩空间；但默认值和文档给出明确推荐，不产生不可预测的自动切换。
- `harmonize` 的 Lab 转换与 `colors` 的 Oklab 转换并存，需要避免重复实现和漂移；共享转换可在后续重构中统一。

## 计划实现位置

- `src/skinlib/colors.py` — 转换、`mix(space=...)`、`ramp`、`gradient_stops`
- `src/skinlib/__init__.py` — 公开导出
- `tests/test_colors.py` — 新算法与兼容测试
- `README.md` / `docs/` — 色彩空间和像素美术用法说明
