# 「关于 / 信息」页设计约束调研（Vela 快应用手表端）

> 调研日期：2026-12-04（Asia/Shanghai）
> 调研性质：**只调研，不改任何代码 / 素材，不构建、不提交**。
> 目标项目：2048N 5x5（包名 `me.cjack.b2048n5x5`，`config.designWidth = 212`）。
> 目标设备：红米手表 6（物理 432×514，DPR≈2.038）；胶囊屏 Band10/11（物理 212×520，DPR=1）。
> 运行约束（项目既有事实，直接采用）：Vela 5 运行时不支持 `z-index`、不支持复杂动画；字体走系统 MiSans；现有「关于」页为一张 212×1069 静态长图 + 三枚绝对定位 102×72 PNG 开关。

## 结论分级图例

- **【官方明文】**：小米 IoT / openvela 官方文档可点开链接、原文可核对。
- **【标准/二手】**：快应用联盟标准文档或第三方平台文档，非小米 Vela 专属规范。
- **【社区实测】**：开源社区项目（非官方）沉淀的踩坑约定。
- **【跨平台参考】**：watchOS / Wear OS 规范，**不是 Vela 规范**，仅作层级与数值参照。
- **【推断】**：在上述证据缺失时，由设备几何与通用 UX 常识推出的取值，落地前需真机验证。

---

## 0. 本项目现状（改造前快照，2026-12-04 抓取）

> 注：本节记录的是改造前的结构。关于页已在同一版改为矢量分区列表（`about.png`、`true.png`、`false.png` 已删除），后续现状以 `docs/development.md` 的「关于页改成矢量分区列表」为准。

| 项 | 现状 | 来源 |
| --- | --- | --- |
| 设计基准宽 | `designWidth: 212` | `src/manifest.json` |
| 包名 / 桌面名 | `me.cjack.b2048n5x5` / `2048N 5x5` | `src/manifest.json` |
| 版本 | `versionName 1.2.0-gh2` / `versionCode 114522` | `src/manifest.json` |
| 应用说明 | “2048N 5x5 · 25 格棋盘”；上游二开 | `README.md`、`src/i18n/*.json` |
| 关于页结构 | `menu-overlay` 覆盖层 → `<scroll class="menu-content" scroll-y="true">` → `about.png`（212×1069）+ 三枚开关位图（`mode-btn`/`ani-btn`/`score-mode-btn`，均 102×72，绝对定位 `top` 636/768/951）+ 独立返回按钮 `back.png` | `src/pages/index/index.ux` L55–84、L1478–1513 |
| 设备分支 | `screenShape==='rect'` 判矩形；另以 `screenWidth/Height` 区分 `isWatchRect`（432×514）与 `isSmallPill` | `src/pages/index/index.ux` L326–333 |
| 手表设计可视高 | designWidth 212 下有效高约 **252**（514 / 2.038 ≈ 252.2） | `index.ux` L1589 注释 + 几何换算 |
| 字体 | 仅用 `font-weight: bold`，未声明 `font-family`（走系统字体） | `index.ux` L1323、L1357 |

> 几何锚点（【推断】换算，已用计算器复核）：
> 红米手表 6：1 设计 px = 432/212 ≈ **2.038 物理 px**；设计可视高 ≈ **252.2**。
> Band10/11：DPR=1，1 设计 px = 1 物理 px；设计高 520。

---

## 1. 官方 UI 规范要点

### 1.1 单位与 designWidth 缩放规则 【官方明文】

来源：适配规范 · https://iot.mi.com/vela/quickapp/zh/guide/multi-screens/specs.html （抓取 2026-12-04）
项目配置 · https://iot.mi.com/vela/quickapp/zh/guide/framework/manifest.html （抓取 2026-12-04）

原文要点：

- `px` 在 Vela 中**不是物理像素**，而是相对 `manifest.json → config.designWidth` 基准宽度的自适应单位，原理类似 rem；样式数值直接写设计稿像素值，系统按屏幕宽度等比缩放。
- 官方示例：`designWidth: 336`，宽 168px 的容器，在 336 物理宽屏上为 168 物理 px，在 192 物理宽屏上为 96 物理 px。
- 另有固定单位 `dp`（设备独立像素）：屏幕宽度 DP = 物理宽 / DPR；元素 DP = 物理像素 / DPR；`dp` 需 API level 3+（【社区实测】旁证：Kovo 指南标注 `dp` 为 3+）。
- `px` 换算产生的小数位**四舍五入**；需精算的场景要预留 ±1px 取整误差（来源：代码示例页，见 1.6）。
- `manifest.config.designWidth`：“页面设计基准宽度，根据实际设备宽度来缩放元素大小”。

对本项目的含义：212 设计宽下，手表上每个设计 px 放大 2.038 倍；手环上 1:1。所有下方数值均按 **212 设计 px** 给出，括号内附手表物理 px。

### 1.2 屏幕形态与安全区 【官方明文】

来源：多屏设计 · https://iot.mi.com/vela/quickapp/zh/guide/design/multi-screens.html （抓取 2026-12-04）

原文要点：

- 已发布 Vela 穿戴设备表中，REDMI Watch 5 为矩形 432×514 / DPR 2.0；小米手环 10 为胶囊形 212×520 / DPR 2.0（官方表内 DPR 记 2.0；本项目按背景事实取 DPR=1、212 设计宽 1:1）。
- 三类形状参考分辨率：圆屏 466×466、矩形屏 336×480、胶囊屏 192×490；推荐长宽比 1 / 0.7 / 0.39。
- **弧形屏安全区**：“对于圆形以及胶囊形屏幕，弧形的屏幕边缘会带来一些显示问题，在 UI 设计时需要考虑屏幕的安全区域问题，将主体功能设计在屏幕安全区域内……文本显示或内容列表，需要考虑边缘位置的显示完整性和可交互性。”
- 官方只给安全区图示与原则，**未给安全区的具体 px 数值**（见第 5 节）。

### 1.3 字号、行高与字体（text 组件） 【官方明文】

来源：text 组件 · https://iot.mi.com/vela/quickapp/zh/components/basic/text.html （抓取 2026-12-04）
框架字体配置 · https://doc.openvela.com/document?id=1176&language=cn&version=dev （抓取 2026-12-04）

原文要点：

- `<text>` 子组件仅支持 `<span>`；文本必须放在 `<text>` 内，裸文本在 `<div>` 中不显示（编写页面 UI 页旁证）。
- `text` 样式表：
  - `font-size` 默认 **30px**；
  - `color` 默认 `rgba(0, 0, 0, 0.54)`；
  - `line-height`：支持，但**无默认值、无推荐比例**；
  - `font-weight`：仅 `normal` / `bold` 两种效果；数字低于 550 为 normal，否则为 bold；
  - `lines`：行数，-1 不限；`text-overflow: clip | ellipsis`（设了行数才生效）；
  - `text-align: left | center | right`。
- 框架级默认字体（Kconfig）：常规 `MiSansW_Regular`、粗体 `MiSansW_Demibold`；`CONFIG_FONT_DEFAULT_SIZE=30`，Toast 24、对话框标题 36、对话框正文 34。这是框架编译默认值，随 designWidth 缩放，**不是页面 UI 字号阶梯**。
- 【标准/二手】快应用联盟手表文档标注：`font-family`、`font-style: italic`、`text-decoration`、`text-indent` 在**手表端不支持**。来源：https://www.quickapp.cn/doc/widget/components/basic/text.html （抓取 2026-12-04）。本项目不引用外部字体，与此一致。

> 官方文档**没有**给出手表端最小可读字号、字号阶梯或行高倍数；现有“30px 默认值 / 示例字号”不能当作最小字号下限。

### 1.4 留白、边距与可点击区域 【官方明文 / 缺口】

来源：通用样式 · https://iot.mi.com/vela/quickapp/zh/components/general/style.html （抓取 2026-12-04）

原文要点：

- 支持 `padding` / `margin`（1–4 值简写，不可为负）、`border`、`border-radius`、`background-color`、`opacity`、`box-shadow`（3+）、flex 系列属性。
- `display` 仅 `flex | none`；**布局只支持 flex**。
- `position` 仅 `absolute | relative`（默认 relative）；父容器为 `<list>`、`<swiper>` 时不生效；`left/top/right/bottom` 配合 absolute，支持 px、**不支持百分比**。
- 通用样式表中**未出现 `z-index` 属性**——与本项目背景事实“运行时不支持 z-index”一致；叠放只能靠文档流顺序或 `<stack>`，不能依赖层叠数值。
- **官方未规定**最小触控区尺寸、按钮最小高度、页面边距 / 分组间距数值（见第 5 节）。

### 1.5 深色底、强调色与对比度 【官方明文 / 缺口】

来源：编写页面 UI · https://iot.mi.com/vela/quickapp/zh/guide/start/user-interface.html （抓取 2026-12-04）
通用样式（颜色配置链接）· https://iot.mi.com/vela/quickapp/zh/components/general/style.html （抓取 2026-12-04）

原文要点：

- 官方天气示例直接用黑底（`background-color: #000000`）+ 白字（`text { color: #ffffff }`）；辅助文案用 `#757575`；半透明遮罩用 `rgba(255,255,255,0.21)`。
- `color` / `background-color` 取值走官方“颜色配置”，支持 16 进制与 rgba。
- **官方文档未规定**文字-背景对比度比例（无 WCAG 式下限）、未定义深色模式配色令牌、未规定强调色色值。项目现有粉色强调色属自研选择。

### 1.6 `<text>` / `scroll` / 列表在手表屏的限制与建议 【官方明文】

来源：

- list 组件 · https://iot.mi.com/vela/quickapp/zh/components/container/list.html （抓取 2026-12-04）
- 常用业务优化 · https://iot.mi.com/vela/quickapp/zh/guide/best-practice/business.html （抓取 2026-12-04）
- 注意事项 · https://iot.mi.com/vela/quickapp/zh/guide/other/tips.html （抓取 2026-12-04）
- 代码示例 · https://iot.mi.com/vela/quickapp/zh/guide/multi-screens/samples.html （抓取 2026-12-04）

原文要点：

- **list**：子组件仅 `<list-item>`；“使用时需要显式地设置高度”；事件含 `scroll / scrolltop / scrollbottom / scrollend / scrolltouchup`。
- **list 性能**：初始化渲染原则上**不超过 10 条**，建议分页或触底加载，避免首渲大量数据造成卡顿；注意事项页补充“列表分页，每一页保持在 20 个 item 以内比较好”。
- **长文案**：大段协议类文字在小屏全量渲染会卡顿；官方建议分块渲染，**或用二维码显示协议链接、扫码在手机上浏览**。
- **list-item 约束**：谨慎使用 `if/else/show`，保证所有 `list-item` 结构一致（注意事项页）。
- **scroll**：官方组件目录存在 `scroll` 容器；【社区实测】`scroll` 自 API level 2 起可用，可滚动页面需把根/子节点设为带固定高度的 `<scroll scroll-y="true">` 并纵向排列，**高出屏幕的内容不会自动滚动**（见 2.2）。
- **模板约束**：一个 `.ux` 的 `<template>` 只能有一个根节点；`image src` 不要用变量拼接，建议直接绑变量。
- 官方示例字号（466/480 基准宽，仅供参照，非阶梯）：标题 32–46px（圆屏 36 / 矩形 46 / 胶囊 72），列表正文 30px，辅助 14–18px，图标标注 24px。
- 图片优化（业务优化页）：有背景图时尽量少设 `border-radius`，用带圆角的图片；图片尺寸与组件尺寸一致、尽量不缩放。

### 1.7 开关（switch）组件 【官方明文】

来源：switch 组件 · https://iot.mi.com/vela/quickapp/zh/components/form/switch.html （抓取 2026-12-04）

原文要点：

- 开关选择，不支持子组件；`checked` 属性；`change` 事件回传 `{checked}`。
- 样式：`thumb-color` 默认白 `#ffffff`；`track-color` 默认蓝 `#0d84ff`；`checked` 伪类样式暂未支持。
- 官方未规定开关的最小宽高尺寸。本项目现状是用 `true.png / false.png` 位图自绘开关（102×72 设计 px），未使用原生 `<switch>`。

---

## 2. 同类 Vela 手表小程序「关于 / 信息」页构成

### 2.1 官方快应用示例实证 【官方明文】

来源：openvela 应用示例中心 · https://gitee.com/open-vela/docs/blob/dev/README_zh-cn.md ；快应用示例仓库 `packages_fe_examples`（weather / player / calendar）；weather README · https://raw.githubusercontent.com/open-vela/packages_fe_examples/dev/weather/README.md （均抓取 2026-12-04）

核对结果：

- 官方快应用示例仅三类：**手环天气预报、音乐播放器、日历**；README 描述的是功能（七日概览 / 每日详情、播放与音量歌单、日历），**未提供独立的「关于 / About」页面样例**。
- 天气示例的页面信息层级为：顶部标题（城市 + 省份/国家副标）→ 中部主信息（图标 image + 大字温度 + 天气描述）→ 三列次级指标（值 + 标签）→ 底部更新时间；详情页为标题 + 概况摘要 + 列表。
- 即：官方示例里能看到的“信息页”范式是 **标题 + 一句摘要 + 图标/列表 + 底部辅助信息**；**版本号、作者、仓库链接、玩法说明**这类关于页字段在官方示例中均未出现。

### 2.2 社区开源项目实证 【社区实测】

来源：Kovo（TSX→Vela 编译器）项目 AGENTS.md · http://raw.githubusercontent.com/srsergi0/kovo/HEAD/docs/ai/app-guide.md （抓取 2026-12-04）

核对结果：

- 社区示例详情页结构：`<scroll>` 内依次为标题 `title` → 正文 `row` → 底部 `<input type="button" value="← Back">` 返回按钮；同样**没有**版本号 / 作者 / 仓库署名块。
- 社区沉淀的手表端硬约束（供交叉参考，非官方）：
  - 元素子集：`div / text / span / image(png,jpg) / input(button,checkbox,radio) / stack / scroll / list+list-item / swiper / slider / switch / picker / progress / marquee / chart / qrcode / barcode / image-animator / block`；**手表无文本输入框**。
  - **无 emoji**：手表字体缺字形，会渲染成空框；用 `← → ↑ ↓ ● ○ ■ □ ✓ ✕` 等字符或 PNG 图标代替。
  - 列表每轮 10–20 条，触底加载；长法律文案分块渲染或放二维码。
  - 图片本地、贴合组件尺寸、≤200KB，尽量 PNG8；避免大图远程加载。
  - 状态值 / 路由参数到达目标页时已是字符串；返回走 `@system.router` 的 `back()`。

### 2.3 关于页字段清单（综合官方示例 + 社区 + 通用惯例）

> 标注：除“应用名 / 版本”来自 manifest 官方字段外，其余字段在 Vela 官方规范中**无强制要求**，属【推断】+【跨平台参考】。

| 字段 | 是否常见于手表信息页 | 依据分级 | 手表端注意事项 |
| --- | --- | --- | --- |
| 应用名 | 应有 | 【官方明文】manifest `name`，“6 个汉字以内”，与商店一致 | 本项目桌面名 `2048N 5x5` |
| 版本号 | 应有（手机 App 常规；手表少见） | 【推断】+【跨平台参考】 | 展示 `versionName`（`1.2.0-gh2`）；`versionCode` 偏调试用途，可省略 |
| 一句话说明 / 这是什么 | 应有 | 【官方明文】示例页有“标题 + 摘要”范式；字段本身【推断】 | 控制在一行，超长用 `lines:1; ellipsis` |
| 玩法提示 | 游戏类应有 | 【推断】 | 2048：滑动合并相同数字、凑出目标方块；一到两行 |
| 作者 / 上游 / 仓库署名 | 手表端少见，开源 fork 建议保留 | 【推断】 | 手表浏览器无法点开链接；宜文字署名（上游 CJackHwang/2048N → 本 fork），长链接用二维码（官方长文案建议） |
| 设置开关（暗色 / 动画 / 计分） | 属“设置”，与关于同页可接受 | 【官方明文】有原生 `switch`；现状为位图 | 与说明分组留白分隔；不要和署名混在同一行 |
| 返回入口 | 应有 | 【社区实测】`← Back` 按钮；【官方明文】`@system.router` | 本项目已有独立 `back.png` 返回按钮 |
| 图标 / 缩略图锚点 | 可选 | 【官方明文】示例“图标 + 文本”并列；【跨平台参考】watchOS 首屏图标+名 | 见 4.5 |

---

## 3. 跨平台参考：watchOS / Wear OS 的 About 页层级（**非 Vela 规范**）

> 以下仅作信息层级与数值参照，落地到 Vela 时须以第 1 节官方能力为准。

### 3.1 watchOS 【跨平台参考】

来源：

- Typography · https://developer.apple.com/design/human-interface-guidelines/typography （抓取 2026-12-04）
- Layout · https://developer.apple.com/design/human-interface-guidelines/layout （抓取 2026-12-04）

要点：

- 字号：watchOS 默认 **16pt**，最小 **12pt**；细字重需相应放大以保证可读；系统字体 SF Compact 针对小字号窄列优化。
- 视觉层级：按阅读顺序自上而下、由前到后，最重要的内容放顶部靠前；对齐与缩进表达层级；用留白 / 容器 / 分隔线把相关项分组；渐进展示，避免首屏堆叠过多选项。
- 一行控件：含图标的按钮一行不超过 3 个，含文本的按钮一行不超过 2 个；文本按钮通常横贯整宽。
- 系统提供 primary / secondary / tertiary / quaternary 四级文字突出度来构建排版层级（Vela 无此令牌，只能用字号 + 灰度近似）。
- 系统设置 → 通用 → 关于 的信息顺序：名称、版本、型号、序列号、容量、法律信息等；手表端 About 以“图标 + 名称”为首屏识别锚点，版本与法律信息居次/居底。

### 3.2 Wear OS 【跨平台参考】

来源：

- Wear OS 应用质量 · https://developer.android.com/develop/quality-guidelines/wear-app-quality.html?hl=zh-cn （抓取 2026-12-04）
- Wear OS 无障碍 · https://developer.android.google.cn/training/wearables/accessibility （抓取 2026-12-04）

要点：

- 字号：重要文本下限 **12sp**，非重要文本下限 **10sp**，保证一眼可读。
- 触控区：最小 **48×48dp**；小屏受限时 **40×40dp** 可接受；视觉元素可小于热区，靠 padding 补满 48dp。
- 返回：几乎所有屏幕支持滑动关闭（swipe to dismiss）；持续运动 / 平移地图等例外，但须提供明确关闭入口。
- 内容须贴合物理显示区，文本与控件不得重叠、不得被边缘裁切。

---

## 4. 可直接照做的设计约束（换算到 212 设计宽）

> 换算基准：Band10/11 物理 px = 设计 px（DPR=1）；红米手表 6 1 设计 px ≈ 2.038 物理 px。
> 下列凡标注【官方明文】的为能力事实；数值下限多为【跨平台参考】+【推断】，官方未规定，真机需复核。

### 4.1 字号阶梯（212 设计 px）

| 层级 | 设计 px（212 宽） | 手表物理 px（×2.038） | 说明 | 分级 |
| --- | --- | --- | --- | --- |
| 页面标题 / 应用名 | 16–18 | ≈32.6–36.7 | 粗体（MiSansW_Demibold / `font-weight:bold`），居中 | 【跨平台参考】watchOS 16pt 下限 +【推断】 |
| 正文（说明、玩法） | **≥12** | **≈24.5** | 不要小于 12；常规 12–14 | 【跨平台参考】Wear OS 重要文本 12sp +【推断】 |
| 辅助（版本号、署名、标签） | **≥10** | **≈20.4** | 10 为下限，不建议更小；用中灰弱化 | 【跨平台参考】Wear OS 非重要 10sp +【推断】 |
| 行高 | 正文 1.35–1.4×；12px→16–17px；10px→13–14px | — | 官方仅暴露 `line-height`、未给比例，倍数为【推断】 | 【推断】 |

- 官方组件默认 `font-size: 30px`（466/480 基准）是默认值、**不是**最小字号；不要据此把手表正文字号压到 10 以下。
- 字体只用系统 MiSans；`font-weight` 仅 normal/bold；不要声明 `font-family`、不要用斜体/下划线/首行缩进（手表不支持）。

### 4.2 触控区与按钮排布

| 项 | 设计 px（212 宽） | 手表物理 px | 分级 |
| --- | --- | --- | --- |
| 可点项热区下限 | ≥40×40 | ≈81.5×81.5 | 【跨平台参考】Wear OS 小屏 40dp +【推断】 |
| 主按钮推荐 | ≥48×48 | ≈97.8×97.8 | 【跨平台参考】Wear OS 48dp +【推断】 |
| 一行文本按钮 | ≤2 个 | — | 【跨平台参考】watchOS |
| 一行图标按钮 | ≤3 个 | — | 【跨平台参考】watchOS；212 宽下建议单列纵向 |

- 现有三枚开关位图 102×72 设计 px，热区已远超 40 下限，可保留；若改原生 `<switch>`，其宽高官方未规定，需自行保证热区 ≥40。
- 官方未规定触控尺寸；以上数值落地前在手表真机点按复核。

### 4.3 边距与安全区

- 【官方明文】圆屏 / 胶囊屏主体须落在安全区内，文本与列表注意边缘完整与可交互。
- 【推断】取值（212 设计宽）：左右安全边距 **≥10–12**，内容宽 ≤188–192；上下分组间距 **≥8–10**；标题块与正文之间留 ≥10。
- 胶囊屏弧边更紧，左右内容宽度应收窄；矩形屏边缘风险低，但同样保留边距，避免文字贴边被裁。
- 官方未给安全区 px 数值；以上为几何【推断】，需按 Band10/11 与手表 6 分别真机查看。

### 4.4 单屏容量、滚动与信息密度

- **手表单屏 212×252 设计可视高**：
  - 12px 正文 / 16px 行高，纯文本满屏约 **15 行**（252/16≈15.8）；
  - 扣除标题块（≈64px）与底部返回/操作区（≈44px），正文可用约 **144px ≈ 8–9 行**。
- **手环 212×520**：16px 行高满屏约 **32 行**。
- **滚动结论【官方明文】+【社区实测】**：高出屏幕的内容不会自动滚动；关于页（名称+版本+说明+玩法+署名+三开关）在手表单屏放不下，**必须**用带固定高度的 `<scroll scroll-y="true">` 纵向排列（与现有 `menu-content` 模式一致）。不要用整页 `div` 指望自动滚动。
- 长链接 / 协议类大段文字不要堆在手表屏：分块渲染或放二维码，扫码在手机浏览（官方长文案优化建议）。
- 信息分组建议（自上而下）：① 图标 + 应用名 + 版本 → ② 一句话说明 → ③ 玩法提示 → ④ 设置开关组 → ⑤ 署名 / 上游信息 → ⑥ 返回入口。

### 4.5 视觉锚点、色彩与叠放

- **图标 / 缩略图锚点**：【官方明文】天气示例为“图标 image + 文本”并列；【跨平台参考】watchOS 首屏以图标 + 名为识别锚点。建议顶部放一枚小 logo 锚点，约 **40–48 设计 px**（手表 ≈81.5–97.8 物理 px），复用现有 192×192 `logo.png` 缩放，名称在其下居中。**非强制**：纯文字标题也成立；但近黑底上一枚图标有助于快速识别。
- **色彩**：官方无对比度比例要求。近黑底上正文用纯白 / 近白，辅助信息用中灰（参考示例 `#757575`），避免低对比灰字；强调色沿用游戏粉色即可，官方未规定强调色色值。
- **叠放【官方明文】**：只支持 flex；`position` 仅 relative/absolute，无 `fixed`；**无 `z-index`**。不要靠层叠数值做开关叠在长图上的方案；文字与控件优先用纵向 flex 流式排布，叠层需要时用 `<stack>`。
- **字形【社区实测】**：不要用 emoji（手表字体缺字形，渲染空框）；用 `← → ● ○ ■ □ ✓ ✕` 等字符或 PNG 图标。

---

## 5. 官方文档未规定的点（明确清单）

以下各项在本次检索的小米 Vela / openvela 官方文档中**未找到明文规定**；凡落地用到的数值，均来自跨平台参考或推断，需真机验证：

1. **手表端字号阶梯 / 最小可读字号**：官方仅有组件默认 `font-size: 30px` 与框架 Kconfig 默认值（30 / Toast 24 / 对话框标题 36 / 正文 34），无最小字号、无大中小标题分级。
2. **行高比例 / 字重使用规范**：`line-height` 支持但无默认值与推荐倍数；`font-weight` 仅 normal/bold，无各级字重搭配建议。
3. **最小触控区 / 按钮最小尺寸 / 控件间距**：官方未给 dp 或 px 下限。
4. **页面边距、分组间距、安全区具体 px 数值**：官方仅给安全区原则与图示。
5. **文字-背景对比度比例、深色模式配色令牌、强调色色值**：无 WCAG 式对比度要求，无暗色/亮色主题色板。
6. **「关于 / 信息」页必备字段与信息层级**：官方示例无独立 About 页；版本、作者、仓库、玩法提示等字段均非官方要求。
7. **系统级滑动返回（swipe-to-dismiss）在 Vela 手表端是否提供**：本次调研范围内官方文档未确认；返回入口以页面内按钮 / `@system.router.back()` 为准。
8. **自定义字体家族**：手表端 `font-family` 不支持（标准/二手标注）；应用只能走系统 MiSans。
9. **动效规范**：官方文档未规定手表端可用的动画时长 / 曲线；本项目背景事实为运行时不支持复杂动画，现有方案应避免依赖动画表达层级。

---

## 附：本次引用的官方与社区来源（抓取日期均为 2026-12-04）

**官方（小米 IoT / openvela）**

- 适配规范：https://iot.mi.com/vela/quickapp/zh/guide/multi-screens/specs.html
- 多屏设计：https://iot.mi.com/vela/quickapp/zh/guide/design/multi-screens.html
- 代码示例：https://iot.mi.com/vela/quickapp/zh/guide/multi-screens/samples.html
- 项目配置 manifest：https://iot.mi.com/vela/quickapp/zh/guide/framework/manifest.html
- text 组件：https://iot.mi.com/vela/quickapp/zh/components/basic/text.html
- list 组件：https://iot.mi.com/vela/quickapp/zh/components/container/list.html
- switch 组件：https://iot.mi.com/vela/quickapp/zh/components/form/switch.html
- 通用样式：https://iot.mi.com/vela/quickapp/zh/components/general/style.html
- 常用业务优化：https://iot.mi.com/vela/quickapp/zh/guide/best-practice/business.html
- 注意事项：https://iot.mi.com/vela/quickapp/zh/guide/other/tips.html
- 编写页面 UI：https://iot.mi.com/vela/quickapp/zh/guide/start/user-interface.html
- 快应用框架简介（openvela）：https://doc.openvela.com/document?id=1176&language=cn&version=dev
- openvela 示例中心导航：https://gitee.com/open-vela/docs/blob/dev/README_zh-cn.md
- 官方快应用示例 weather README：https://raw.githubusercontent.com/open-vela/packages_fe_examples/dev/weather/README.md

**标准 / 二手**

- 快应用联盟手表 text 文档（手表不支持项标注）：https://www.quickapp.cn/doc/widget/components/basic/text.html

**社区实测**

- Kovo AGENTS.md（Vela 手表端能力子集与踩坑约定）：http://raw.githubusercontent.com/srsergi0/kovo/HEAD/docs/ai/app-guide.md

**跨平台参考（非 Vela 规范）**

- Apple HIG Typography：https://developer.apple.com/design/human-interface-guidelines/typography
- Apple HIG Layout：https://developer.apple.com/design/human-interface-guidelines/layout
- Wear OS 应用质量：https://developer.android.com/develop/quality-guidelines/wear-app-quality.html?hl=zh-cn
- Wear OS 无障碍：https://developer.android.google.cn/training/wearables/accessibility
