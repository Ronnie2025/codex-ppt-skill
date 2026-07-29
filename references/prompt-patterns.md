# 生图提示词模式

本文件用于生成逐页提示词。提示词要足够具体，能指导 imagegen 生成完整幻灯片；但不要把文字塞得过密，避免小字不可读。

## 目录

- [逐页提示词结构](#逐页提示词结构)
- [全局风格块](#全局风格块)
- [常用版式](#常用版式)
- [中文文字控制](#中文文字控制)
- [语义资产网格提示词](#语义资产网格提示词)
- [Path B full-imagegen strict 提示词](#path-b-full-imagegen-strict-提示词)
- [通用示例：风险升级路径页](#通用示例风险升级路径页)
- [通用示例：优先级矩阵页](#通用示例优先级矩阵页)

## 逐页提示词结构

```text
页面标题：
{精确标题}

页面目标：
{这一页要让受众理解什么}

核心文字：
- {短要点1}
- {短要点2}
- {短要点3}

版式结构：
{选择一种清晰构图：链路图、场景地图、矩阵、飞轮、左右对照、路线图、证据墙、仪表盘、架构图、结束卡片等}

视觉元素：
{希望 imagegen 画出的具体元素：控制台、系统节点、文档墙、风险告警、流程箭头、产品界面、抽象平台等}

风格提示词：
16:9 整页 PPT 图片，{配色}，{气质}，{背景}，中文文字清晰，层级专业，不要像普通模板页。

Logo 规则：
预留真实 Logo 后叠区域。不要生成 Logo、伪 Logo、品牌标识、水印、二维码或印章。

负向约束：
不要水印、二维码、长 URL、伪 Logo、乱码、虚假数据、未经确认的信息、内部敏感内容、拥挤脚注、不可读小字。
```

## 全局风格块

在逐页提示词前可以先写一个全局风格块：

```text
使用 16:9 横版演示文稿构图，目标 1920x1080 或更高。
使用选定配色：主色 {primary}，辅助色 {secondary}，强调色 {accent}，强调色只小面积使用。
页面适合现场讲解：标题强、层级清晰、中文可读、留白充足。
避免所有页面都变成同一种卡片网格，整套 PPT 要有节奏变化。
不要绘制任何真实 Logo，给后处理叠加真实 Logo 留出干净区域。
```

## 常用版式

- **封面**：左侧标题区 + 右侧沉浸式主题视觉 + 底部 Logo 区。
- **目录**：大编号 + 错落章节条 + 简单视觉锚点。
- **核心结论**：三段结论链、升级路径或主张堆栈。
- **场景地图**：分层地图、泳道或节点网络。
- **证据墙**：资料卡、趋势线、时间轴和短结论。
- **风险升级**：从左到右的风险演进链路，最后状态用强调色。
- **优先级矩阵**：高/中/低区域热力图或象限图。
- **方案架构**：顶部接入层、中间控制面、左右链路、底部审计运营。
- **能力映射**：风险节点连接到能力模块。
- **评测体系**：题集、攻击、执行、指标的流水线。
- **闭环飞轮**：发现、分析、优化、验证、上线的循环。
- **路线图**：阶段化路径和能力里程碑。
- **结束页**：2-3 个行动建议卡片、验收指标和下一步建议。

## 中文文字控制

- 优先使用短标题和短要点。
- 每页只保留一个中心主张。
- 使用 2-4 组主要文字，不要写成长段落。
- 只要求 imagegen 精确生成关键标题和要点，非关键信息宁可少写。
- 如果中文错字或乱码，减少文字量、放大文字块后重抽。
- 真实 Logo、法律标识和合规印章一律后处理叠加，不交给 imagegen。

## 语义资产网格提示词

当目标是把图片页重建为可编辑 PPT 时，不要让 imagegen 生成整页截图，也不要直接裁原图当最终资产。应生成可透明化的 isolated asset grid：

```text
Create an isolated asset grid for a PowerPoint visual replica.
Use the reference slide for style only. Create standalone assets, not slide crops.

Objects in order:
1. {generic_icon_01}
2. {generic_icon_02}
3. {workflow_arrow_01}
4. {decorative_asset_01}

Grid:
{rows}x{cols}, generous margin, equal cells, each object centered.

Background:
uniform chroma key #00ff00 for later transparent cutout.

Style:
clean business presentation asset, consistent lighting, no surrounding card, no slide background.

Negative constraints:
no readable text, no numbers, no labels, no watermark, no logo, no QR code, no card frame, no rectangular crop border, no neighboring object fragments.
```

生成后用 `scripts/grid_cut.py` 切成一个语义单元一个 PNG，再插入 PPT。

## Path B full-imagegen strict 提示词

reference page 与局部 crop 只用于给 imagegen 提供风格和对象身份上下文。
提示词必须要求重新绘制完整独立对象；不得要求复制裁片、修复裁片或保留
裁片边界。中心主视觉、复杂箭头、3D 物体和曾经切图失败的元素必须单独
生成：

```text
Regenerate one standalone semantic visual for an editable PowerPoint replica.
Use the full reference page for style and the local reference crop only for
object identity. Redraw the complete object; do not return or repair a crop.

Semantic unit id: {semantic_unit_id}
Object: {precise visual description}
Target aspect ratio: {ratio}
Style: {materials, palette, lighting, perspective}
Background: uniform chroma key #00ff00 or transparent when supported.

Negative constraints:
no readable text, no number, no label, no watermark, no logo, no QR code,
no card frame, no slide background, no crop border, no neighboring fragment,
no clipped edge, no shadow cut off by the canvas.
```

每次调用后把 semantic unit、prompt id、reference context、generated output
和逐资产检查结果写入 `generation_records.jsonl`。示例见
`templates/generation_records.example.jsonl`。输出若有残字、相邻碎片、
色键残留或贴边裁切，应重抽，不要在 PPT 中缩小遮掩。

## 通用示例：风险升级路径页

这个示例来自一次真实生图 PPT 流程，但已去除具体品牌、客户和内部信息，可作为“链路型说明页”的提示词参考。

```text
16:9 中文安全趋势页，白底，目标 1920x1080。
主标题必须清晰：“风险升级路径：从误答到真实环境副作用”。

核心文字必须清晰：
- 普通问答：幻觉、误导、违规回答
- RAG / 外部内容：间接提示注入、上下文污染
- Agent / 工具调用：越权操作、数据外发、环境副作用

版式结构：
中间是一条横向升级路径，不要表格：
普通聊天机器人 → RAG / 网页文档 → 工具调用 Agent → 插件 / 能力扩展 → 真实环境执行。
每一站下方有短标签：幻觉误导、间接提示注入、上下文污染、计划漂移、越权操作、数据外发。
最后两站使用少量风险红强调。

视觉元素：
淡蓝执行链路、API 图标、文件图标、网络图标、Shell / 命令图标、风险告警三角、审计日志线条。
底部短句：“Agent 化之后，风险不只发生在文本输出，还会落到环境动作。”

风格提示词：
专业企业汇报风，白底，主色为深蓝和浅蓝，红色只用于高危风险；信息图化，有空间层次，适合现场讲解。

Logo 规则：
右上角预留真实 Logo 区，不要生成任何 Logo 或伪标识。

负向约束：
无水印、无二维码、无长 URL、无乱码、无内部客户名、无真实攻击步骤、无虚假数据。
```

## 通用示例：优先级矩阵页

```text
16:9 中文商务 PPT 页面，白底，目标 1920x1080。
主标题必须清晰：“风险优先级矩阵”。

核心文字：
- 高优先级：数据泄露、越权动作、合规红线
- 中优先级：幻觉误导、上下文污染、工具供应链
- 低优先级：格式错误、低影响输出偏差

版式结构：
做成热力矩阵，不要做普通表格。纵轴是影响程度，横轴是治理优先级。高风险区域用红色，中风险区域用蓝色，低风险区域用浅灰。

视觉元素：
风险图标、小型盾牌、治理闭环、淡色科技网格。

风格提示词：
专业企业演示风，白底商务，主色深蓝，辅助浅蓝，少量红色强调，中文文字清晰，留白充足。

Logo 规则：
右上角留出空白 Logo 区。不要生成任何 Logo 或伪标识。

负向约束：
不要水印、二维码、长 URL、乱码、伪品牌标识、虚构统计数据、密集脚注或不可读小字。
```
