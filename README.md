# 2048N 5x5

本仓库是 [CJackHwang/2048N](https://github.com/CJackHwang/2048N) 的 fork，保留上游的全部性能优化与设备适配，**只发布 5×5（25 格）单版本**，面向小米 Vela 快应用/RPK 手环环境适配。

## 本分支改动（xiaoxun007/2048N）

相对上游官方 4×4 版本，本 fork 的差异清单：

- **25 格玩法**：棋盘由 4×4（16 格）改为 5×5（25 格），合并规则、判负（无路可走）、一步撤销、自动存档全部按 25 格实现；模板固定 25 个 `<text id="0..24">` 节点，与 `md0..md24` / `tileClass0..tileClass24` 一一对应。
- **三布局几何重算**：胶囊屏 / 矩形屏 / 红米手表6 三套布局的逐格 `cell/radius/cols/rows` 按 5×5 重新测量与排布，沿用上游“预计算坐标 + 绝对定位”，静态底图与移动动画共用同一套偏移。
- **数字字号按位数实测标定（平缓版）**：1–2 位合并成一档（单字与「16」同高，不再单独放大），3/4/5/6 位逐档平缓收缩，真实墨迹占格子内宽 91.1% / 92.6% / 91.8% / 89.6%（胶囊屏）；档位用 `scripts/fit-tile-font.py` 按 DejaVu Sans Bold 反算（按 advance 折算是保守上界），同档跨布局填充率差 ≤3 个百分点，任何一档墨迹宽 ≤ 格子内宽、墨迹高 ≤ 格高−6px。四版（旧版 / 90% 版 / 平缓版 / 已撤销的呼吸位版）对照见 `docs/tile-font-preview.png`。
- **数字光学居中已校准**：`scripts/measure-tile-centering.py` 用真实墨迹 bbox 量出「整体偏上 0.12–0.39px、首位是 1 的数偏右 0.57–0.64px」，用各档 `padding-top` 与 `n1–n2` 档 `padding-right` 补偿，修正后三布局 × 1–6 位 |Δy| ≤0.06px、|Δx| ≤0.44px；证据图 `docs/tile-centering-preview.png`。
- **素材重画 + 5×5 图标角标**：`src/common/` 内 6 张网格底图按 5×5 几何重画，图标为带「5×5」角标的 192×192 PNG；素材全部位于 `src/common/`，不再分目录覆盖。
- **存档目录改 `2048x5`**：本包存档写 `internal://files/2048x5/game_data.json`，与上游 4×4 存档互不读取。
- **回归测试覆盖 5×5**：`npm test` 覆盖棋盘尺寸、存档校验与错尺寸存档拒绝、随机补子与无路可走、合并只合一次、切后台/销毁结算、损坏存档、串行写入、过期回调隔离、四方向合并穷举、三布局位移动画等。

### 与上游官方 4×4 共存

本包可与上游官方 4×4（包名 `me.cjack.b2048n`，桌面名 `2048N`）在同一手环上同时安装，二者互不覆盖：

- **包名不同**：本包 `me.cjack.b2048n5x5`，官方包 `me.cjack.b2048n`。
- **存档目录不同**：本包 `internal://files/2048x5`，官方包 `internal://files/2048`，即使 Vela 沙箱本身按包隔离也显式分开，避免同机串味。

## 应用信息

| 包名 | 桌面名 | 版本（versionName / versionCode） | 存档目录 |
| --- | --- | --- | --- |
| `me.cjack.b2048n5x5` | `2048N 5x5` | 1.2.0-gh2 / 114522 | `internal://files/2048x5` |

应用说明：2048N 5x5 · 25 格棋盘，在 CJackHwang 基于上游 B2048 项目深度性能优化与拓展完善的基础上改造。

### 版本与上游同步方式

- 版本号跟随上游主版本号，本 fork 追加 `-gh{n}` 后缀；上游每次升版后，`n` 从 1 重新计数（当前上游 1.2.0 / 114520，本包 1.2.0-gh2 / 114522）。
- `versionName` 与 `versionCode` 必须成对修改，不能只改一个。
- 同步流程：merge 上游 → 在冲突处按 5×5 重放本 fork 的定制（棋盘尺寸、几何、素材、存档目录、包名/名称/版本）→ 重跑 `npm test` 确认通过。

## 功能特性

1. 游戏核心
   - 5×5（25 格）棋盘的 2048 合成逻辑
   - 当前分数与历史最高记录
   - 一步撤销
   - 自动保存游戏状态
2. 拓展完善
   - 支持更高数值方块显示
   - 支持传统分数与最高方块计分模式切换
   - 亮色/暗色主题切换
   - 实验性动画开关
3. 设备适配
   - 胶囊屏：小米手环 9、10、11（按屏宽自动区分 Band9 与 Band10/11 布局）
   - 矩形屏：小米手环 9 Pro、10 Pro（BandPro 布局）
   - 红米手表6（432×514）：独立 watch-rect 布局，宽 400+ 的竖向矩形屏自动匹配
4. 性能优化
   - 固定棋盘几何参数，减少移动时的布局测量
   - 移动后按需更新方块内容和样式
   - 文件保存使用真正防抖与脏标记，降低频繁写入开销
   - 移除未引用图片素材，减少 RPK 包体
   - 默认使用 release/JSC 打包，兼容当前 Vela 5 模拟器；不启用 Protobuf 二进制模板

## CJackHwang 优化说明（截止目前）

本项目由我（CJackHwang）在上游版本基础上继续优化与完善，重点围绕 Vela 快应用/RPK 环境下的实际运行体验进行调整：

- 动画流畅性优化：优化方块移动、合成与状态刷新过程，降低动画卡顿和视觉跳变。
- 性能深度优化：减少不必要的布局测量、样式重算和重复渲染，让棋盘在连续滑动时保持更稳定的响应。
- 存储写入优化：通过保存防抖减少频繁落盘，降低游戏过程中不必要的 I/O 开销。

## 性能优化记录

当前版本围绕小米手环 9、9 Pro、10、10 Pro、11 与红米手表6 的共用棋盘逻辑，以及胶囊屏/矩形屏（BandPro）/红米手表6（watch-rect）三套布局做了以下优化：

1. 打包与运行配置
   - `npm run build` 默认执行 `aiot release --enable-jsc`，生成可在当前 Vela 5 模拟器和目标设备运行的 release 包。
   - 不启用 Protobuf 二进制模板：当前 Vela 5 模拟器加载 `style.bin/template.bin` 会在启动阶段触发运行时断言。
   - `npm run build:compat` 生成不含 JSC 的兼容包，用于排查设备运行时差异。
   - 保留 `npm run build:debug` 用于显式生成 debug 包。
   - `manifest` 中关闭运行日志输出，降低发布包运行时干扰。
   - 移除未使用的 `system.router` feature，仅保留实际使用的 `system.prompt`、`system.file`、`system.folme`。
2. 响应式状态裁剪
   - 只把真正驱动 UI 的数据放在页面 `private` 中。
   - 撤销状态等非 UI 数据移到模块变量，减少 viewModel observer 和数据代理开销。
   - 方块文本和样式数组原地更新，避免每步移动替换整组数组。
3. 存储写入优化
   - 保存逻辑改为真正 debounce：连续操作期间会不断延后写入，只在操作稳定后落盘。
   - 增加 `saveDirty` 脏标记；动画手势在 `onHide` / `onDestroy` 时会先结算新方块，再立即保存最终棋盘。
   - 复用保存 payload 对象，并让异步写入串行化，只保留最新快照，避免同一路径并发写入倒灌旧状态。
   - 保持旧版 `game_data.json` 字段兼容，不破坏已有存档。
4. 移动热路径优化
   - 去掉每次滑动时创建方向数组的 `includes` 判断，改用 `switch`。
   - 去掉手势方向的 `toLowerCase()`，直接按 Vela swipe 事件方向处理。
   - 无效移动不再提前备份棋盘，确认棋盘会变化后才复制撤销状态。
   - `checkGameOver()` 只在新方块生成后棋盘已满时执行。
5. 核心合成算法优化
   - 四方向移动改为固定 5 格（`BOARD_SIZE`）的“读取、压缩、合并、写回”流程。
   - 删除 `added` 合并标记矩阵。
   - 删除 `noBlockHorizontal()` / `noBlockVertical()` 路径扫描函数。
   - 合成时增量维护分数、历史最高分、当前最大方块和历史最大方块。
   - 只有读档、撤销、新游戏等非热路径保留全盘最大值重算。
6. 动画与渲染优化
   - 棋盘位置使用固定几何参数，不在移动时调用布局测量。
   - Folme 动画只使用 `translateX` / `translateY`，不动画 `left`、`top`、尺寸或颜色。
   - 使用 `folme.startGroup()` 批量启动动画，减少逐个启动动画的桥调用。
   - 内部动画队列复用轻量槽位，减少移动计算阶段分配。
   - 传给 Folme 的动画参数使用一次性快照，避免运行时保留或改写复用对象导致动画错位。
   - 动画使用真机验证后的稳定节奏：`110ms` 动画、`0.1` Folme duration、一次 DOM 提交后 `32ms` reset 延迟。
   - 动画结束后先提交最终棋盘 UI，再 reset 本轮实际动过的格子，避免无意义的全棋盘 reset。
7. 模板与节点优化
   - 亮/暗背景使用动态 `src`，减少重复 `if/else` 节点。
   - 重置/撤销/ i 三个按钮改为 CSS 胶囊底板 + 矢量 `<text>`（原先是 1× 位图，在 DPR≈2.04 的矩形屏/手表上被拉伸，低亮度时按钮区发「脏」）；底板圆角、透明度与字号都由原素材实测值反推，三套布局共用一套形状，同时少 6 张 PNG。
   - 关于菜单继续使用 `if`，关闭后从 VDOM 移除整个菜单子树。
   - 关于页由一张 212×1069 的静态长图改成矢量分区列表（标题区 → 玩法 / 设置 / 关于 / 致谢），文字走系统字体 `<text>`、三个开关改成 CSS 轨道+圆点，底色跟主题走（亮 `#EFE5DA` / 暗 `#111111`）。信息补齐了版本号、玩法、作者/仓库与鸣谢，长图在 DPR≈2.04 的手表上放大后发糊的问题一并消失，同时少 `about.png` + `true/false.png` 三张素材。
   - 菜单滚动关闭 bounce，减少小屏设备上不必要的滚动物理开销。
   - 方块仍使用 `<text>` + CSS 绘制，不使用方块图片素材，降低资源解码和内存成本。
   - 预计算三套布局每格的位置类名以及 25 个文本/样式绑定键，所有设备刷新棋盘时复用固定字符串。

## 原型协作

[即时设计原型共享链接：2048N](https://js.design/f/4xc3eq?p=r9Y24jEK59&mode=design)

邀请您查看「2048N」，点击链接开启协作，方便继续修改和完善设计原型。

## 上游致谢

本项目基于上游 2048 项目继续二次开发与适配完善。感谢上游开源代码与早期移植工作，为 2048N 的优化和扩展提供了基础。

- [lst 开源的 B2048 代码](https://github.com/leset0ng/B2048)

- [CheongSzesuen 基于 B2048 的环10移植版本](https://github.com/CheongSzesuen/B2048)

## 开发说明

构建环境要求 Node.js `>=20.19.0`；该下限由当前锁定的 Sass 版本决定，GitHub Actions 也使用同一版本。

### 构建

```bash
npm run build
```

`npm run build` 默认生成 release/JSC 包且不启用 Protobuf 二进制模板，产物输出到 `dist/` 目录，RPK 命名为 `<package>.release.<versionName>.rpk`，即 `me.cjack.b2048n5x5.release.1.2.0-gh3.rpk`。本地缺少 aiot 打包工具链或签名证书时，RPK 由 GitHub Actions CI 在打 tag 时自动构建并上传单个带版本号的 artifact。

### 棋盘素材

棋盘空格网格是“烤”在 PNG 里的，改棋盘坐标或格子尺寸后必须重画：

```bash
python3 scripts/board-assets.py gen      # 重画 5×5 六张底图，默认输出到 src/common/
python3 scripts/board-assets.py verify   # 只复测 src/common/ 六张底图与 index.ux 几何是否对齐
```

### 素材体积

包体里现在只剩 9 张 PNG，全部是棋盘底图、背景、返回三角与图标：

| 素材 | 字节 | 说明 |
| --- | --- | --- |
| `logo.png` | 25,208 | 192×192 RGBA，manifest 官方唯一点名的图标规格，保持不动 |
| `watch-grid-light/dark.png` | 7,401 / 6,308 | 红米手表6 的 5×5 棋盘底图（2× 输出） |
| `rect-grid-light/dark.png` | 2,933 / 2,588 | 矩形屏棋盘底图 |
| `bg1.png` / `bg2.png` | 1,712 / 1,504 | 胶囊屏亮/暗背景 |
| `back.png` / `back_b.png` | 1,541 / 1,672 | 返回三角亮/暗 |

按钮（重置/撤销/i）与关于页都已是矢量，`reset/undo/info`、`about`、`true/false` 这些位图不再是包内资源：前 6 张按钮位图连同 2× 对照版移到 `docs/legacy-buttons/`（不进包体），只作审计与对照。这一轮把 `about.png`（40,152 B）、`true.png`（1,134 B）、`false.png`（1,331 B）从包里彻底删掉，RPK 由 109,453 B 降到 70,380 B（−39,073 B / −35.7%）。

`gen` 可用 `--out DIR` 指定输出目录；脚本从 `src/pages/index/index.ux` 里解析 JS 几何常量，因此底图与动画参数同源；要求 Python 3 + Pillow。图标为静态资产 `src/common/logo.png`，不由脚本生成。

按钮不再是位图（见 `docs/development.md` 的「按钮位图在 DPR≈2 屏上被拉伸」一节）：历史素材 `reset/undo/info(_b).png` 已移到 `docs/legacy-buttons/`，只用于审计与对照图，不进包体。相关脚本：

```bash
python3 scripts/button-scale-audit.py        # 打印三套布局里每个位图的显示尺寸 vs 源像素、放大倍率
python3 scripts/watch-button-preview.py      # 渲染 432×514 手表按钮区 1×/2×/矢量 对照图（含 30% 亮度）
```

方块里的数字字号同理不由手感决定：

```bash
python3 scripts/fit-tile-font.py            # 打印三套布局 × 1~6 位数的字号建议与实测填充率
python3 scripts/fit-tile-font.py --verify   # 校验 index.ux 的 n1~n6 字号是否仍落在判据内
```

判据是「n1–n2 档以 2 位串不超格子内宽 90% 为准，n3–n6 逐档平缓收缩且同档跨布局填充率差 ≤3 个百分点，任何一档墨迹宽 ≤ 格子内宽、墨迹高 ≤ 格高−6px」，字体度量取 DejaVu Sans Bold；改格子尺寸后重跑一遍即可得到新档位，新旧对照见 `docs/tile-font-preview.png`。

### 回归测试

```bash
npm test
```

测试覆盖存档恢复、动画切后台结算、异步写入顺序、过期回调隔离、三布局位移动画，以及 3,125 组四方向合并规则。

如需生成不含 JSC 的兼容包，可执行：

```bash
npm run build:compat
```

当前 Vela 5 模拟器验收使用默认包；Protobuf 二进制模板会在页面启动阶段触发运行时断言。

如需生成 debug 包：

```bash
npm run build:debug
```

### 命令行启动模拟器

AIoT-IDE 之外可以直接用同一套调试配置启动模拟器、安装 release 包并打开应用：

```bash
npm run emulator -- --device band9 --once
npm run emulator -- --device band10 --once
npm run emulator -- --device bandpro --once
```

`--once` 会在启动后保存一张截图并自动关闭模拟器；去掉它可以保持模拟器运行，按 `Ctrl-C` 关闭。脚本会自动读取当前局域网地址生成 `/tmp/quickapp_debug_cfg.json`，避免 IDE 配置残留旧地址导致黑屏。

### 签名证书

release 打包需要项目根目录存在以下文件：

```text
sign/private.pem
sign/certificate.pem
```

可用 OpenSSL 生成本地测试证书：

```bash
mkdir -p sign
openssl req -newkey rsa:2048 -nodes -keyout sign/private.pem -x509 -days 3650 -out sign/certificate.pem -subj /CN=2048N
```

`sign/` 已被忽略，私钥不要提交到仓库。

### 颜色

方块颜色在 [src/pages/index/index.ux](src/pages/index/index.ux) 的样式区维护，可以按数值分别调整亮色和暗色主题。

### Folme 动画

[Folme 动画接口文档](docs/folme.md) 中记录了动画接口与 2048N 中的使用方式。

### 开发记录

[2048N 开发记录](docs/development.md) 记录了真机踩坑和项目最佳实践。

## 许可证

AGPL-3.0-only
