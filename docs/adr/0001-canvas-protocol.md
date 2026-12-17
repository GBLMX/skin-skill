# ADR-0001: Skin 与 Texture 共用最小画布协议

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现

## Context

`skinlib` 最初只处理玩家皮肤：固定 64/128 布局、六个身体部位、base/overlay 两层。后来加入方块面、物品图标、披风和盔甲层等非皮肤贴图。如果为这些贴图再写一套 `shading` / `patterns` / `materials` / `overlay` / `outline`，两套实现必然漂移。

纯 PIL 的绘制原语实际只需要少量几何信息：有哪些面、每个面的区域、像素读写，以及画布尺寸/缩放。皮肤与通用贴图在这几点上可以统一。

## Decision

1. **`Skin` 与 `Texture` 都是绘制画布**，`shading`、`patterns`、`materials`、`overlay`、`outline` 接受任意满足画布协议的对象，不为贴图维护第二套原语。`decoration` 中只有 `add_highlights` / `add_shadows` 是 canvas-generic 的；`hat` / `jacket_front` / `pants_outline` / `apply_3d_decoration` 写死 `head` / `body` / `*_leg` 等皮肤部位，属于皮肤专属（见第 4 条）。
2. **面集合由画布声明**。每次逐面 pass 必须通过 `model.canvas_faces(canvas)` 获取面列表：`Skin` 返回 `FACES`（六面），`Texture` 返回自身 `faces`。一个 pass 对每个声明的面只运行一次。
3. **贴图几何语义**：
   - `Texture` 的 `part` / `layer` 参数接受并忽略；一张 `Texture` 的水平方向是各面并排的 tile。
   - 单面 `Texture` 对任意 face 名都应答；多面 `Texture` 对未声明的 face 抛 `KeyError`，不做静默回退。
   - `Texture.scale = 1`；控制像素的绘制原语按物理像素工作。
4. **皮肤专属能力不伪装成通用画布能力**：`face` / `hair` / `band` / `decorate`（`hat` / `jacket_front` / `pants_outline` / `apply_3d_decoration`）、3D 渲染（`render_3d`）与 `validate` 仅面向 `Skin`；配方执行器对贴图上的皮肤专属 op 显式报错（`recipe._require_skin`）。

## Consequences

- 新增一种贴图只需构造 `Texture`，自动复用现有绘制原语；无需新增平行 API。
- 新画布类型必须实现 `region` / `box` / `pixel` / `get_pixel` / `faces`，以及与现有原语兼容的 `img`、`draw`、`scale`。缺项会以 `AttributeError` / `KeyError` 暴露。
- 逐面随机效果（如 overlay、noise grain）依赖面迭代顺序；测试固定“三面表的第一面与单面表输出一致”，防止把六个 skin face 叠画到一张单面贴图上。
- 画布协议不受类型系统强制约束，靠测试与鸭子类型约定维持；新增原语必须显式尊重 `canvas_faces`。

## 实现位置

- `src/skinlib/model.py:33-42` — `canvas_faces`
- `src/skinlib/texture.py:67-176` — `Texture` 画布
- `src/skinlib/_raster.py` — 统一逐面遍历
- `src/skinlib/recipe.py:77-87` — 皮肤专属 op 拒绝贴图
- `tests/test_texture.py:20-64` — 画布协议与逐面执行测试
