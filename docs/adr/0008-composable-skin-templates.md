# ADR-0008: 局部模板、双层模板与多模板组合

- 状态：Accepted
- 日期：2026-12-18
- 实现状态：已实现（3.6.0）

## Context

现有 `templates.py` 只有整角色模块（`knight`、`villager` 等），每个预设从零构造一个 `Skin` 并直接写像素。用户需要：

- 构建可复用的局部模板，例如双层皮肤的发型和服饰；
- 多个模板组合成角色；
- 保留已有整角色预设的兼容性。

直接复制 `features.hair`、`decoration.hat` 等绘制逻辑到多个模板会产生漂移。仅支持整角色函数也无法表达“同一底图上换发型/叠加服饰”的社区工作流。

## Decision

1. **模板是带元数据的局部图层绘制器，不是完整角色**：
   ```python
   @dataclass(frozen=True)
   class Template:
       name: str
       kind: str                 # "hair" | "outfit" | "accessory" | "custom"
       description: str
       parts: tuple[Part, ...]   # 声明写入/覆盖的部位
       layers: tuple[Layer, ...] # 声明写入的层
       params: tuple[str, ...] = ()
       draw: Callable[..., Skin] = ...
   ```
   `draw(skin, **params)` 直接在该皮肤上绘制并返回它；模板通过现有 `Skin.pixel` / `paint_face` / 绘制原语工作，使用逻辑 64px 坐标，自动适配 64/128 和 Steve/Alex 臂宽。
2. **内置局部模板注册表 `SKIN_TEMPLATES`**，v1 至少包含：
   - 双层发型：`hair_short`、`hair_long`、`hair_ponytail`、`hair_spiky`，接受 `color`、`light`、`dark`；同时写入 base 和 overlay，保持脸部可读；
   - 双层服饰：`outfit_tunic`、`outfit_robe`、`outfit_armor`、`outfit_hoodie`，接受 `color`、`trim`/`accent` 等；覆盖身体/手臂/腿部并利用 overlay 做衣摆、护肩、腰带等层次；
   - 配件：`accessory_belt`、`accessory_scarf`（overlay 侧），与服饰/发型可组合。
   默认颜色来自现有 `HAIR_COLORS` / `CLOTHING` 等色板，显式参数覆盖；不新增随机行为。
3. **组合 API 明确顺序与非破坏性**：
   ```python
   apply_template(skin, name_or_template, **params) -> Skin
   compose_templates(specs, *, base=None, model="steve", size=64) -> Skin
   template_from_skin(skin, name, *, kind="custom",
                      parts=PARTS, layers=LAYERS, faces=FACES,
                      description="") -> Template
   ```
   `specs` 为有序列表，元素可以是 `str`、`Template` 或 `(name_or_template, params_dict)`。
   - 无 `base` 时创建空白 `Skin`；提供 `base` 时克隆底层图像，绝不修改调用者对象；
   - 按列表顺序应用；后应用模板仅在它实际绘制的像素上覆盖先前内容；模板未绘制的透明像素是 no-op；
   - `base` 与 `overlay` 是两个独立层，不跨层覆盖；
   - 半透明像素通过 `colors.blend(src, dst)` 合成，不直接覆盖 dst alpha；
   - 结果确定性只依赖输入参数和顺序；不依赖随机种子、Python 版本哈希或模板迭代顺序。
4. **`template_from_skin` 是像素快照模板**：按所选 `parts` / `layers` / `faces` 捕获局部像素（透明区域不写入），应用时要求目标 `size` 和 `model` 与来源一致，否则抛 `ValueError`，避免布局错位。
5. **整角色预设保留并复用组合逻辑**：`TEMPLATES` 和 `build_template()` 继续工作；新的预设优先写为底图 + 局部模板组合，已有被测试固定的像素结果保持兼容。
6. **v1 不提供隐式冲突解决/撤销栈**。多模板优先级由顺序决定；`replace`/footprint 清理模式如将来需要，作为独立 ADR 或向后兼容扩展加入，不预埋未验证的参数。

## Consequences

- 用户可以用少量命名片段构建大量角色变体，也可把已有皮肤的局部导出为自定义模板。
- 模板组合是“顺序覆盖 + 透明 no-op”的简单模型；需要删除旧模板像素时，使用干净底图或先前的明确擦除逻辑。
- `parts`/`layers` 元数据提供文档、CLI 列表和未来冲突检查所需信息，但 v1 不把它当作变换或自动清理引擎。
- 模板绘制必须遵守 64px 逻辑坐标和 Alex 臂宽，测试需覆盖 64/128 和 steve/alex，否则出现坐标/宽度漂移。
- 新增模板需要同时注册到 `SKIN_TEMPLATES`、顶层导出和文档，并测试两个模板叠加的优先级。

## 验收

- 每个内置模板在 64/128、steve/alex 上运行且输出非空；
- 发型/服饰模板确实同时写入 base 与 overlay；
- `compose_templates` 顺序覆盖、透明 no-op、不修改 base、返回新皮肤；
- `template_from_skin` 捕获结果与手写像素一致，尺寸/模型不匹配时报错；
- 现有 `TEMPLATES` 测试保持通过。

## 计划实现位置

- `src/skinlib/templates.py` — `Template`、注册表、组合与整角色预设
- `src/skinlib/__init__.py` — 公开导出
- `src/skinlib/cli.py` — 可选的 `template compose` 与模板列表
- `tests/test_templates.py`、`tests/test_composition.py`（新增）
