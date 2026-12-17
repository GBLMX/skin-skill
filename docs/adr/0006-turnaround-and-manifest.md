# ADR-0006: 固定视角 turnaround 与 JSON manifest 供 agent 检查 3D

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现

## Context

agent 生成皮肤后需要判断立体结构是否正确：正面/背面的配件、左右非对称、overlay 是否浮起、是否被裁剪。单个 `render_3d` 视角不够；自由角度组合则每次渲染的取景、缩放和标签不稳定，多个 agent/多次运行难以对比。另一方面，图像在 agent 工具链里可能丢失，只有 PNG 无法证明“看过”，需要可复现的数值描述（与 `texture_preview.md` §4 的纪律一致）。

此前 `render_3d` 存在面映射/剔除缺陷（见 ADR-0003），必须先修正为单一可靠渲染路径，再在其上增加批量视角。

## Decision

1. **单一渲染器**：turnaround 只复用修复后的 `render_3d` 内部场景渲染，不新建第二套投影/面映射实现。每个视角都是正交投影、`NEAREST` 采样、同一模型包围盒居中。
2. **固定 8 视角**：`front`(0°/10°)、`right`(90°/10°)、`back`(180°/10°)、`left`(270°/10°)、`front_right`(45°/25°)、`back_right`(135°/25°)、`back_left`(225°/25°)、`front_left`(315°/25°)。角度定义遵循 ADR-0003：`yaw=0` 看正面，`yaw=90` 看右侧，正 pitch 从上方看。
3. **接触表输出**：`turnaround.png` 是 4 列 × 2 行的接触表，单格 160×200、缩放 5、深色不透明背景 `(24,24,28)`，每格下方用 ASCII 标签标注 `<name> yaw=<n> pitch=<n>`（不依赖字体/CJK）。
4. **manifest 输出**：`views.json`（`schema: 1`）与接触表由同一次渲染生成，内容为：
   - `skin`: `size`、`model`、`pose`、`layers.base/overlay.opaque_pixels`（整张皮肤每层的非透明像素数）；
   - `render`: `scale`、`tile_size`、`columns`、`rows`；
   - `sheet`: `file`（保存时为 `turnaround.png`）、`size`、`pixels_sha256`；
   - `views[]`: `name`、`yaw`、`pitch`、`pose`、`file`（`split=True` 时为 `views/<name>.png`，否则 `null`）、`size`、`opaque_pixels`、`bbox`、`clipped`、`pixels_sha256`、`drawn_faces`。
   - `opaque_pixels` 统计 alpha > 0；`bbox` 为 alpha 通道 `[left, top, right, bottom]` 或 `null`；`clipped` 表示包围盒触碰画布边缘；`pixels_sha256` 是裸 RGBA 像素字节（`Image.tobytes()`）的 SHA-256，**不是 PNG 文件字节**。
   - `drawn_faces` 是按 `part/layer/face` 排序的列表，表示通过背面剔除且纹理含非透明像素的 quad；**不扣除部件之间的遮挡**（前臂挡住身体等不会从列表移除），用于结构核对而非逐像素可见性证明。
5. **输出入口**：
   - `render_turnaround(skin, ...)` 返回接触表 `Image`；
   - `turnaround_manifest(skin, ...)` 返回 manifest `dict`；
   - `save_turnaround(skin, outdir, ..., split=False)` 写 `turnaround.png` + `views.json`，`split=True` 额外写 `views/<name>.png`；
   - `save_previews` / `mc-skin render` 保留 `flat.png`、`iso_front/back.png`、`render_3d.png`，并追加 `turnaround.png` 与 `views.json`。
6. **不新增依赖**：只用 Pillow 与标准库 `json` / `hashlib`；不引入 Node 或外部渲染器。

## Consequences

- agent 有视觉时可看 `turnaround.png` 一次获得 8 个视角；无视觉时可依据 `views.json` 判断各层是否存在、每个视角是否裁剪、包围盒位置与结构面是否被绘制。
- 8 视角参数固定，不同运行/皮肤可在同一取景规则下比较；确定性测试覆盖接触表与 manifest。
- manifest 不记录部件间遮挡后的逐像素可见面，也不记录 PNG 文件哈希；需要像素级断言时仍应直接检查渲染图或调用 `render_3d`。
- 既有调用方若只读取 `save_previews` 的旧文件不受影响；新文件多出两个。

## 实现位置

- `src/skinlib/render.py:107-123` — `TURNAROUND_VIEWS` 与布局常量
- `src/skinlib/render.py:164-282` — 单视角场景渲染 / `render_3d`
- `src/skinlib/render.py:329-488` — 统计、接触表、manifest 与保存函数
- `src/skinlib/__init__.py:65-73` — 公共导出
- `src/skinlib/cli.py:204-207` — `render` 输出提示
- `tests/test_render.py` — 视角、朝向、manifest、split 与确定性测试
