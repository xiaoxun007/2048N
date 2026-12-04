const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vmModule = require('node:vm')

const root = path.join(__dirname, '..')
const sourcePath = path.join(root, 'src', 'pages', 'index', 'index.ux')
const manifestPath = path.join(root, 'src', 'manifest.json')
const source = fs.readFileSync(sourcePath, 'utf8')
const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'))

// 唯一棋盘尺寸：5×5 单包，源码常量直接断言，不再在文本里替换变体配置。
const SIZE = 5
const CELL_COUNT = SIZE * SIZE

// DejaVu Sans Bold 的数字度量（由 scripts/fit-tile-font.py 实测，见其 docstring）：
// 每个数字 advance 0.6958 em，0~9 里最高的墨迹 0.755 em。字号档位按这两项反算填充率。
const DIGIT_ADVANCE = 0.6958
const DIGIT_INK_HEIGHT = 0.755
// 平缓版档位：n1 档覆盖 1~2 位（按 2 位算宽度），n2~n5 分别对应 3/4/5/6 位。
const TIER_DIGITS = [2, 3, 4, 5, 6]
const TIER_LABEL = ['n1–n2', 'n3', 'n4', 'n5', 'n6']

function assertClose(actual, expected, message) {
  assert.ok(Math.abs(actual - expected) < 0.05, `${message}：期望 ${expected}，实得 ${actual}`)
}

const baseScript = source.slice(source.indexOf('<script>') + 8, source.indexOf('</script>'))

function loadRuntime(options = {}) {
  const script = baseScript
    .replace(/^\s*import .*$/gm, '')
    .replace('export default {', 'globalThis.__page = {') + `
globalThis.__test = {
  boardSize: () => BOARD_SIZE,
  cellCount: () => CELL_COUNT,
  saveDir: () => SAVE_DIR,
  saveUri: () => GAME_DATA_URI,
  tileMax: () => TILE_MAX,
  geometry: () => GEOMETRY,
  copyBoard,
  getBoard: () => board.map(row => row.slice()),
  getCanUndo: () => canUndo,
  getLocked: () => inputLocked,
  getOver: () => over,
  getPendingScore: () => pendingMoveScore,
  isGameOver: () => isGameOverBoard(),
  isValidBoard,
  moveleft,
  movedown,
  moveright,
  moveup,
  newblock,
  queueAnimation,
  animationFrames: () => animationFrames,
  pendingAnimationCount: () => pendingAnimationCount,
  rm0,
  resetPending: () => {
    pendingMoveScore = 0
    pendingMoveMaxMerged = 0
    moveBackedUp = false
  },
  restoreGame,
  setBoard: value => copyBoard(board, value)
}
`
  const timers = new Map()
  const reads = []
  const accessUris = []
  const writeRequests = []
  const writes = []
  let timerId = 0
  const context = {
    Array,
    Boolean,
    Date,
    JSON,
    Math: Object.create(Math),
    Number,
    Object,
    String,
    console,
    global: {},
    isFinite,
    clearTimeout(id) {
      timers.delete(id)
    },
    device: {
      getInfo(request) {
        const info = options.info || {screenShape: 'circle', screenWidth: 212, screenHeight: 520}
        request.success(info)
        request.complete()
      }
    },
    file: {
      access(request) {
        accessUris.push(request.uri)
        request.success()
      },
      mkdir(request) {
        accessUris.push(request.uri)
        request.success()
      },
      readText(request) {
        reads.push(request)
      },
      writeText(request) {
        writeRequests.push(request)
        writes.push(JSON.parse(request.text))
        if (options.autoWrite !== false) {
          request.success()
          request.complete()
        }
      }
    },
    folme: {
      fromTo() {},
      getState() {
        return {isFinished: true}
      },
      setTo() {},
      startGroup() {}
    },
    prompt: {
      showToast() {}
    },
    setTimeout(callback, delay) {
      const id = ++timerId
      timers.set(id, {callback, delay})
      return id
    }
  }
  vmModule.createContext(context)
  vmModule.runInContext(script, context)

  const page = context.__page
  const createApp = () => {
    const app = Object.assign({
      $app: {exit() {}},
      $nextTick(callback) {
        callback()
      },
      $valid: true
    }, page.private)
    for (const key of Object.keys(page)) {
      if (key !== 'private') app[key] = page[key]
    }
    return app
  }

  return {
    accessUris,
    completeRead(index, text) {
      assert.ok(reads[index], '缺少读档请求')
      reads[index].success({text})
    },
    context,
    createApp,
    reads,
    timers,
    writeRequests,
    writes
  }
}

// ---- CSS 几何解析：只读取 @board-geometry 标记区，保证样式与 JS 位移参数同源 ----

function geometryBlock() {
  const begin = source.indexOf('/* @board-geometry:begin')
  const end = source.indexOf('/* @board-geometry:end')
  assert.ok(begin >= 0 && end > begin, '缺少 @board-geometry 标记区')
  return source.slice(begin, end)
}

function cssBlock(selector) {
  const match = new RegExp(`\\.${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*\\{([^}]*)\\}`).exec(geometryBlock())
  assert.ok(match, `样式缺少 .${selector}`)
  return match[1]
}

function cssPx(selector, property) {
  const match = new RegExp(`${property}\\s*:\\s*(-?\\d+(?:\\.\\d+)?)px`).exec(cssBlock(selector))
  assert.ok(match, `.${selector} 缺少 ${property}`)
  return Number(match[1])
}

function cssPxOptional(selector, property) {
  const match = new RegExp(`${property}\\s*:\\s*(-?\\d+(?:\\.\\d+)?)px`).exec(cssBlock(selector))
  return match ? Number(match[1]) : 0
}

function cssOffsets(prefix, axis) {
  const values = {}
  const pattern = new RegExp(`\\.${prefix}-(\\d+)\\s*\\{\\s*${axis}:\\s*(-?\\d+)px\\s*;?\\s*\\}`, 'g')
  let match
  while ((match = pattern.exec(geometryBlock()))) values[Number(match[1])] = Number(match[2])
  return values
}

// 面板尺寸取自整份样式表（几何标记区只覆盖格子类，面板类在区外）。
function styleBlock() {
  return source.slice(source.indexOf('<style>'), source.indexOf('</style>'))
}

function boardPx(selector, property) {
  const match = new RegExp(`\\.${selector}\\s*\\{[^}]*${property}\\s*:\\s*(-?\\d+(?:\\.\\d+)?)px`).exec(styleBlock())
  assert.ok(match, `.${selector} 缺少 ${property}`)
  return Number(match[1])
}

const LAYOUTS = [
  {name: 'capsule', prefix: 'cap5', board: 'game-board'},
  {name: 'rect', prefix: 'rect5', board: 'rect-board-light'},
  {name: 'watch', prefix: 'watch5', board: 'watch-board'}
]

const emptyBoard = () => Array.from({length: SIZE}, () => new Array(SIZE).fill(0))
const board = rows => rows.map(row => row.slice())
const saved = (map, extra = {}) => JSON.stringify(Object.assign({
  ani: true,
  hs: 0,
  map,
  sc: 0,
  scoreMode: true
}, extra))

// ---- 结构断言 ----

test('模板保持 25 个固定节点，且 id / md / tileClass 键一一对应', () => {
  const nodes = [...source.matchAll(/<text class="{{ (\w+) }}" id="(\d+)">{{ (\w+) }}<\/text>/g)]
  assert.equal(nodes.length, 25, '模板必须保留 25 个固定 text 节点（Vela 会漏刷循环模板动态索引）')
  nodes.forEach((node, index) => {
    assert.equal(node[1], `tileClass${index}`)
    assert.equal(node[2], String(index))
    assert.equal(node[3], `md${index}`)
  })
  const privateKeys = source.slice(source.indexOf('private: {'), source.indexOf('onReady()'))
  for (let i = 0; i < 25; i++) {
    assert.ok(privateKeys.includes(`md${i}:`), `private 缺少 md${i}`)
    assert.ok(privateKeys.includes(`tileClass${i}:`), `private 缺少 tileClass${i}`)
  }
})

test('25 个节点全部被 5×5 棋盘使用，不存在多余格子', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const full = []
  for (let i = 0; i < SIZE; i++) {
    full.push(Array.from({length: SIZE}, (unused, j) => (i + j) % 2 ? 4 : 2))
  }
  runtime.context.__test.setBoard(full)
  app.dark = false
  app.isRect = false
  app.isWatchRect = false
  runtime.context.__test.rm0(app, runtime.context.__test.getBoard())

  for (let i = 0; i < CELL_COUNT; i++) {
    assert.notEqual(app[`md${i}`], '', `md${i} 必须被棋盘填充`)
    assert.match(app[`tileClass${i}`], /cap5-col-\d/, `tileClass${i} 缺少列位置类名`)
    assert.match(app[`tileClass${i}`], /cap5-row-\d/, `tileClass${i} 缺少行位置类名`)
  }
})

test('CSS 几何族与 GEOMETRY 表逐格一致，且格子不溢出面板', () => {
  const runtime = loadRuntime()
  const geometry = runtime.context.__test.geometry()
  for (const layout of LAYOUTS) {
    const spec = geometry[layout.name]
    assert.equal(spec.cols.length, SIZE, `${layout.name} 列数应等于棋盘边长`)
    assert.equal(spec.rows.length, SIZE, `${layout.name} 行数应等于棋盘边长`)

    const prefix = layout.prefix
    const cols = cssOffsets(`${prefix}-col`, 'left')
    const rows = cssOffsets(`${prefix}-row`, 'top')
    for (let index = 0; index < SIZE; index++) {
      assert.equal(cols[index], spec.cols[index], `${prefix} 第 ${index} 列偏移`)
      assert.equal(rows[index], spec.rows[index], `${prefix} 第 ${index} 行偏移`)
    }

    assert.equal(cssPx(`${prefix}-cell`, 'width'), spec.cell, `${prefix} 格子宽`)
    assert.equal(cssPx(`${prefix}-cell`, 'height'), spec.cell, `${prefix} 格子高`)
    assert.equal(cssPx(`${prefix}-cell`, 'border-radius'), spec.radius, `${prefix} 圆角`)
    assert.equal(cssPx(`${prefix}-cell`, 'line-height'), spec.cell, `${prefix} 行高应等于格子高`)
    assert.equal(spec.fonts.length, 5, `${prefix} 字号档位应为 5 档（n1–n2 合并 + n3~n6）`)
    assertClose(cssPx(`${prefix}-cell`, 'font-size'), spec.fonts[0], `${prefix} 基础字号即 n1–n2 档`)

    // 档位判据（平缓版）：n1–n2 合并一档，1 位与 2 位同字号；n3~n6 逐档递减且相邻比 ≤1.4；
    // 任何一档的墨迹宽（按该档最宽串 n 个 8）≤ 格子内宽 cell−2，墨迹高 ≤ cell−6。
    // 字体为 DejaVu Sans Bold，度量（advance 0.6958 em / 墨迹高 0.755 em）由
    // scripts/fit-tile-font.py 实测。
    for (let tier = 1; tier <= 5; tier++) {
      const size = cssPx(`${prefix}-n${tier}`, 'font-size')
      assertClose(size, spec.fonts[tier - 1], `${prefix}-n${tier} 字号`)
      if (tier > 1) {
        assert.ok(size < spec.fonts[tier - 2], `${prefix}-n${tier} 必须比上一档更小`)
        assert.ok(spec.fonts[tier - 2] / size <= 1.4, `${prefix}-n${tier} 与上一档比值超过 1.4，出现断崖`)
      }
      const digits = TIER_DIGITS[tier - 1]
      const inkWidth = size * digits * DIGIT_ADVANCE
      const inkHeight = size * DIGIT_INK_HEIGHT
      const innerWidth = spec.cell - 2
      assert.ok(inkWidth <= innerWidth, `${prefix}-n${tier} 墨迹宽超过格子内宽`)
      assert.ok(inkHeight <= spec.cell - 6, `${prefix}-n${tier} 墨迹高顶到格子边缘`)
    }

    const boardWidth = boardPx(layout.board, 'width')
    const boardHeight = boardPx(layout.board, 'height')
    assert.ok(spec.cols[SIZE - 1] + spec.cell <= boardWidth, `${prefix} 末列溢出面板`)
    assert.ok(spec.rows[SIZE - 1] + spec.cell <= boardHeight, `${prefix} 末行溢出面板`)
    // 5×5 几何为对称设计，左右/上下留白应精确相等。
    assert.equal(boardWidth - spec.cols[SIZE - 1] - spec.cell, spec.cols[0], `${prefix} 左右留白不对称`)
    assert.equal(boardHeight - spec.rows[SIZE - 1] - spec.cell, spec.rows[0], `${prefix} 上下留白不对称`)
    assert.ok(spec.cell >= 30, `${prefix} 格子过窄`)
  }

  // 同一档位在三套布局上的填充率必须接近（±3 个百分点），同比缩放的视觉才统一。
  for (let tier = 1; tier <= 5; tier++) {
    const digits = TIER_DIGITS[tier - 1]
    const fills = LAYOUTS.map(layout => {
      const spec = geometry[layout.name]
      const size = cssPx(`${layout.prefix}-n${tier}`, 'font-size')
      return size * digits * DIGIT_ADVANCE / (spec.cell - 2)
    })
    const spread = Math.max(...fills) - Math.min(...fills)
    assert.ok(spread <= 0.03, `${TIER_LABEL[tier - 1]} 跨布局填充率差 ${(spread * 100).toFixed(1)}% 超过 3 个百分点`)
  }
})

// 光学居中：行盒模型（line-height = 格高、text-align: center）下，数字墨迹相对格子中心的偏移。
// 度量取 scripts/measure-tile-centering.py 的实测值（DejaVu Sans Bold，400px 下逐字量 bbox）：
// ascent 0.930 em、descent 0.2375 em、墨迹顶 0.7425 em（基线以上）、墨迹底 0.015 em（overshoot）。
// 补偿手段：各档 padding-top（竖向）+ n1 档 padding-right（横向，抵掉「首位是 1」的字形不对称）。
test('数字光学居中：padding 补偿后三布局 1–6 位的 Δy/Δx 收敛到 ≤0.5px', () => {
  const geometry = loadRuntime().context.__test.geometry()
  const ASCENT = 0.93
  const DESCENT = 0.2375
  const INK_TOP = 0.7425
  const INK_BOTTOM = 0.015
  const TOL = 0.5

  for (const layout of LAYOUTS) {
    const spec = geometry[layout.name]
    for (let tier = 1; tier <= 5; tier++) {
      const size = cssPx(`${layout.prefix}-n${tier}`, 'font-size')
      const padTop = cssPxOptional(`${layout.prefix}-n${tier}`, 'padding-top')
      const cell = spec.cell
      const baseline = (cell - size * (ASCENT + DESCENT)) / 2 + ASCENT * size + padTop
      const inkTop = baseline - INK_TOP * size
      const inkBottom = baseline + INK_BOTTOM * size
      const dy = (inkTop + inkBottom) / 2 - cell / 2
      assert.ok(Math.abs(dy) <= TOL, `${layout.prefix}-n${tier} 竖向偏移 Δy=${dy.toFixed(2)}px 超过 0.5px`)
      // 竖向还不得把墨迹顶出格子：上下留白都 > 0，且墨迹高 ≤ cell−6。
      assert.ok(inkTop > 0 && inkBottom < cell, `${layout.prefix}-n${tier} 墨迹越出格子`)
      assert.ok(inkBottom - inkTop <= cell - 6, `${layout.prefix}-n${tier} 墨迹高顶到圆角`)
    }
    // 横向：只有 n1–n2 档需要 padding-right（1x 字样墨迹偏右 0.57–0.64px，实测修正后 ≤0.44px）；
    // 其余档 Δx 本来 ≤0.41px，不再加 padding，避免单字被推偏。
    assertClose(cssPxOptional(`${layout.prefix}-n1`, 'padding-right'), 0.4, `${layout.prefix}-n1 横向补偿`)
    for (let tier = 2; tier <= 5; tier++) {
      assert.equal(cssPxOptional(`${layout.prefix}-n${tier}`, 'padding-right'), 0,
        `${layout.prefix}-n${tier} 不应再有横向 padding`)
    }
  }
})

test('包名、桌面名、版本、存档目录与网格尺寸为 5×5 单包配置', () => {
  assert.equal(manifest.package, 'me.cjack.b2048n5x5')
  assert.equal(manifest.name, '2048N 5x5')
  assert.equal(manifest.versionName, '1.2.0-gh4')
  assert.equal(manifest.versionCode, 114524)
  assert.equal(manifest.description, '2048N 5x5 · 25 格棋盘')
  assert.equal(manifest.icon, '/common/logo.png')
  assert.equal(manifest.config.designWidth, 212)
  assert.equal(JSON.stringify(manifest.deviceTypeList), JSON.stringify(['watch']))

  const runtime = loadRuntime()
  assert.equal(runtime.context.__test.boardSize(), SIZE)
  assert.equal(runtime.context.__test.cellCount(), CELL_COUNT)
  assert.equal(runtime.context.__test.saveDir(), 'internal://files/2048x5')
  assert.equal(runtime.context.__test.saveUri(), 'internal://files/2048x5/game_data.json')
  assert.equal(runtime.context.__test.tileMax(), 65536)

  runtime.createApp().onReady()
  assert.ok(runtime.accessUris.length > 0)
  assert.ok(runtime.accessUris.every(uri => uri === 'internal://files/2048x5'), '只应访问 5×5 自己的存档目录')
})

test('源码与清单中不存在 4×4 变体 / 尺寸分支残留', () => {
  const forbidden = ['cap4', 'rect4', 'watch4', 'boardSize', 'VARIANT', 'classic', 'variants.json', 'GEOM[', 'GEOMETRY[']
  for (const token of forbidden) {
    assert.ok(!source.includes(token), `index.ux 不应再出现 ${token}`)
    assert.ok(!JSON.stringify(manifest).includes(token), `manifest 不应再出现 ${token}`)
  }
})

// ---- 5×5 对局逻辑用例 ----

test('棋盘与格子数量为 5×5', () => {
  const runtime = loadRuntime()
  assert.equal(runtime.context.__test.boardSize(), SIZE)
  assert.equal(runtime.context.__test.cellCount(), CELL_COUNT)
  assert.equal(runtime.context.__test.getBoard().length, SIZE)
  assert.equal(runtime.context.__test.getBoard()[0].length, SIZE)
})

test('拒绝不可玩的存档，并恢复结束状态和最高分约束', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const nonPowerOfTwo = emptyBoard()
  nonPowerOfTwo[0] = Array.from({length: SIZE}, (unused, j) => (j === 0 ? 3 : (j === 1 ? 2 : 0)))
  const full = []
  for (let i = 0; i < SIZE; i++) {
    full.push(Array.from({length: SIZE}, (unused, j) => (i + j) % 2 ? 4 : 2))
  }
  const normal = emptyBoard()
  normal[0] = Array.from({length: SIZE}, (unused, j) => (j < 2 ? 2 : 0))

  assert.equal(runtime.context.__test.restoreGame(app, saved(emptyBoard())), false)
  assert.equal(runtime.context.__test.restoreGame(app, saved(nonPowerOfTwo)), false)
  assert.equal(runtime.context.__test.restoreGame(app, saved(full)), true)
  assert.equal(runtime.context.__test.getOver(), 1)
  assert.equal(runtime.context.__test.restoreGame(app, saved(normal, {hs: 1, lhs: 2, ls: 50, sc: 100})), true)
  assert.equal(JSON.stringify({current: app.sco, high: app.hsc}), JSON.stringify({current: 100, high: 100}))
  assert.equal(runtime.context.__test.restoreGame(app, saved(normal, {ch: 1, lm: full})), true)
  app.hydrated = true
  app.chcb()
  assert.equal(runtime.context.__test.getOver(), 1)
})

test('错尺寸的存档被拒绝，按新局处理且不崩', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  // 另一套尺寸（4×4）的棋盘形状
  const otherSize = 4
  const legacy = Array.from({length: otherSize}, () => Array.from({length: otherSize}, () => 0))
  legacy[0][0] = 2
  legacy[0][1] = 4

  app.onReady()
  runtime.completeRead(0, saved(legacy))
  assert.equal(app.hydrated, true)
  const restored = runtime.context.__test.getBoard()
  assert.equal(restored.length, SIZE)
  assert.equal(restored[0].length, SIZE)
  assert.equal(restored.flat().filter(Boolean).length, 2)

  app.onHide()
  assert.equal(runtime.writes.length, 1)
  assert.equal(runtime.writes[0].map.length, SIZE)
  assert.equal(runtime.writes[0].map[0].length, SIZE)
})

test(`新方块只落在空格，填满 ${CELL_COUNT} 格后判定无路可走`, () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const almostFull = []
  // 8/16 交替：补的 2 或 4 与邻居都不同值，终局判定才是确定的。
  for (let i = 0; i < SIZE; i++) {
    almostFull.push(Array.from({length: SIZE}, (unused, j) => (i + j) % 2 ? 8 : 16))
  }
  almostFull[SIZE - 1][SIZE - 1] = 0
  runtime.context.__test.setBoard(almostFull)

  const filledLast = runtime.context.__test.newblock(app)
  const next = runtime.context.__test.getBoard()
  assert.equal(filledLast, true, '只剩一格时应报告棋盘已满')
  assert.equal(next.flat().filter(Boolean).length, CELL_COUNT)
  assert.ok([2, 4].includes(next[SIZE - 1][SIZE - 1]))
  assert.equal(runtime.context.__test.isGameOver(), true)

  const frozen = runtime.context.__test.getBoard()
  assert.equal(runtime.context.__test.newblock(app), true)
  assert.deepEqual(runtime.context.__test.getBoard(), frozen)
})

test('棋盘上仍可移动，且合并只发生一次', () => {
  const runtime = loadRuntime()
  const line = new Array(SIZE).fill(2)
  for (const direction of ['left', 'right']) {
    const level = emptyBoard()
    level[SIZE - 1] = line.slice()
    runtime.context.__test.setBoard(level)
    runtime.context.__test.resetPending()

    const method = direction === 'left' ? 'moveleft' : 'moveright'
    assert.equal(runtime.context.__test[method]({ani: false, sco: 0, hsc: 0}), true)
    const expected = collapse(line, direction === 'right')
    assert.equal(JSON.stringify(runtime.context.__test.getBoard()[SIZE - 1]), JSON.stringify(expected.line), `${direction} 行合并结果`)
    assert.equal(runtime.context.__test.getPendingScore(), expected.score, `${direction} 得分`)
  }
})

test('切后台会结算动画中的手势并持久化最终棋盘', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const movable = emptyBoard()
  movable[0] = Array.from({length: SIZE}, (unused, j) => (j === 1 || j === 2 ? 2 : 0))

  app.onReady()
  runtime.completeRead(0, saved(movable))
  app.move({direction: 'left'})
  assert.equal(runtime.context.__test.getLocked(), true)

  app.onHide()

  const finalBoard = runtime.context.__test.getBoard()
  assert.equal(runtime.context.__test.getLocked(), false)
  assert.equal(finalBoard.flat().filter(Boolean).length, 2)
  assert.equal(runtime.writes.length, 1)
  assert.equal(JSON.stringify(runtime.writes[0].map), JSON.stringify(finalBoard), '存档应等于最终棋盘')
})

test('销毁页面会结算动画中的手势并持久化最终棋盘', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const movable = emptyBoard()
  movable[0] = Array.from({length: SIZE}, (unused, j) => (j === 1 || j === 2 ? 2 : 0))

  app.onReady()
  runtime.completeRead(0, saved(movable))
  app.move({direction: 'left'})
  app.onDestroy()

  assert.equal(runtime.context.__test.getLocked(), false)
  assert.equal(runtime.context.__test.getBoard().flat().filter(Boolean).length, 2)
  assert.equal(runtime.writes.length, 1)
})

test('损坏存档会新开一局并在离开前写入', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()

  app.onReady()
  runtime.completeRead(0, '{')
  assert.equal(app.hydrated, true)
  app.onHide()

  assert.equal(runtime.writes.length, 1)
  assert.equal(runtime.writes[0].map.flat().filter(Boolean).length, 2)
  assert.equal(runtime.writes[0].map.length, SIZE)
})

test('存档写入串行，并始终保留最新快照', () => {
  const runtime = loadRuntime({autoWrite: false})
  const app = runtime.createApp()
  const initial = emptyBoard()
  initial[0] = Array.from({length: SIZE}, (unused, j) => (j < 2 ? 2 : 0))

  app.onReady()
  runtime.completeRead(0, saved(initial))
  app.save(true)
  app.sco = 8
  app.save(true)
  assert.equal(runtime.writeRequests.length, 1)

  runtime.writeRequests[0].success()
  assert.equal(runtime.writeRequests.length, 2)
  assert.equal(runtime.writes[1].sc, 8)
  runtime.writeRequests[1].success()
})

test('过期读档回调不能覆盖新页面状态', () => {
  const runtime = loadRuntime()
  const oldApp = runtime.createApp()
  const newApp = runtime.createApp()
  const expected = emptyBoard()
  expected[0] = Array.from({length: SIZE}, (unused, j) => (j === 0 ? 2 : (j === 1 ? 4 : 0)))
  const stale = emptyBoard()
  stale[0][SIZE - 1] = 8

  oldApp.onReady()
  oldApp.onDestroy()
  newApp.onReady()
  runtime.completeRead(1, saved(expected))
  runtime.completeRead(0, saved(stale))

  assert.equal(JSON.stringify(runtime.context.__test.getBoard()), JSON.stringify(expected))
})

function collapse(line, reverse) {
  const ordered = reverse ? line.slice().reverse() : line.slice()
  const nonzero = ordered.filter(Boolean)
  const output = []
  let score = 0
  for (let i = 0; i < nonzero.length; i++) {
    if (nonzero[i] === nonzero[i + 1]) {
      const mergedValue = nonzero[i] * 2
      output.push(mergedValue)
      score += mergedValue
      i++
    } else {
      output.push(nonzero[i])
    }
  }
  while (output.length < SIZE) output.push(0)
  return {line: reverse ? output.reverse() : output, score}
}

function boardFor(line, direction) {
  const grid = emptyBoard()
  if (direction === 'left' || direction === 'right') {
    grid[0] = line.slice()
  } else {
    for (let i = 0; i < SIZE; i++) grid[i][0] = line[i]
  }
  return grid
}

const values = [0, 2, 4, 8, 16]
const combinations = Math.pow(values.length, SIZE)

test(`四方向合并在 ${combinations} 组 ${SIZE}×${SIZE} 棋盘行上与参考规则一致`, () => {
  const runtime = loadRuntime()
  const move = {
    down: runtime.context.__test.movedown,
    left: runtime.context.__test.moveleft,
    right: runtime.context.__test.moveright,
    up: runtime.context.__test.moveup
  }

  for (const a of values) {
    for (const b of values) {
      for (const c of values) {
        for (const d of values) {
          for (const e of values) {
            const line = [a, b, c, d, e]
            for (const direction of Object.keys(move)) {
              const expected = collapse(line, direction === 'right' || direction === 'down')
              runtime.context.__test.setBoard(boardFor(line, direction))
              runtime.context.__test.resetPending()
              const app = {ani: false, hsc: 0, maxTile: 2, maxTileHistory: 0, sco: 0}

              const moved = move[direction](app)

              assert.equal(JSON.stringify(runtime.context.__test.getBoard()),
                JSON.stringify(boardFor(expected.line, direction)), `${direction} ${line}`)
              assert.equal(moved, line.some((value, index) => value !== expected.line[index]),
                `${direction} ${line}`)
              assert.equal(runtime.context.__test.getPendingScore(), expected.score, `${direction} ${line}`)
            }
          }
        }
      }
    }
  }
})

test('三种布局的位移动画按 5×5 几何表计算', () => {
  const configs = [
    {info: {screenShape: 'circle', screenWidth: 212, screenHeight: 520}, layout: 'capsule'},
    {info: {screenShape: 'rect', screenWidth: 194, screenHeight: 368}, layout: 'rect'},
    {info: {screenShape: 'rect', screenWidth: 432, screenHeight: 514}, layout: 'watch'}
  ]
  for (const config of configs) {
    const runtime = loadRuntime({info: config.info})
    const spec = runtime.context.__test.geometry()[config.layout]
    runtime.createApp().onReady()  // 设备信息回调里才会切到该布局的坐标
    runtime.context.__test.queueAnimation(0, CELL_COUNT - 1)
    assert.equal(runtime.context.__test.pendingAnimationCount(), 1)
    const frame = runtime.context.__test.animationFrames()[0]
    assert.equal(frame.id, '0')
    // 首格 -> 末格：位移必须等于两格偏移之差（不等距列也不会漂移）。
    assert.equal(frame.translateX, `${spec.cols[SIZE - 1] - spec.cols[0]}px`, `${config.layout} 横向位移`)
    assert.equal(frame.translateY, `${spec.rows[SIZE - 1] - spec.rows[0]}px`, `${config.layout} 纵向位移`)
  }
})

test('版本号：页面显示、manifest、package.json 三处一致', () => {
  const pkg = JSON.parse(fs.readFileSync(path.join(root, 'package.json'), 'utf8'))
  const constMatch = source.match(/const APP_VERSION = "([^"]+)"/)
  assert.ok(constMatch, 'index.ux 里应有 APP_VERSION 常量')
  assert.equal(constMatch[1], manifest.versionName, 'APP_VERSION 与 manifest.versionName 不一致')
  assert.equal(pkg.version, manifest.versionName, 'package.json version 与 manifest.versionName 不一致')
  // 版本号必须同步升 versionCode，不能只改名。
  assert.ok(manifest.versionCode > 114522, 'versionCode 未随版本号递增')
  assert.equal(manifest.versionCode, 114524, 'versionCode 应与本次升版一致')
})

test('关于页：长图与开关位图已移除，改为矢量分区列表', () => {
  const template = source
    .slice(0, source.indexOf('</template>'))
    .replace(/<!--[\s\S]*?-->/g, '')
  assert.ok(!/about\.png/.test(template), '模板里不应再引用 about.png')
  assert.ok(!/true\.png|false\.png/.test(template), '模板里不应再引用 true/false.png')
  assert.ok(!fs.existsSync(path.join(root, 'src', 'common', 'about.png')), 'about.png 应已删除')
  assert.ok(!fs.existsSync(path.join(root, 'src', 'common', 'true.png')), 'true.png 应已删除')
  assert.ok(!fs.existsSync(path.join(root, 'src', 'common', 'false.png')), 'false.png 应已删除')
  for (const handler of ['changeMode', 'changeAni', 'changeScoreMode']) {
    assert.ok(template.includes(`@click="${handler}"`), `关于页开关应保留 ${handler} 逻辑`)
  }
  for (const section of ['玩法', '设置', '关于', '致谢']) {
    assert.ok(template.includes(`>${section}</text>`), `关于页应含「${section}」分区`)
  }
  assert.ok(/overlay-light|overlay-dark/.test(source), 'menu-overlay 底色应跟主题走')
})

// gh3 实机回归：关于页每行字被上下切半、段间重叠、整页不能滚。
// 根因不是字号，而是 .about-wrap 是 flex 纵列却没写 flex-shrink: 0，
// scroll 的内容视图把 12 个子项等比压扁到可视高（252）以下，行盒掉到字高以下。
// 这条断言把三件事固定住：行高 ≥1.35× 字号、文字与容器都不写死 height、都不许被压缩。
test('关于页：行盒不被压扁（line-height ≥1.35× 字号，容器无固定 height）', () => {
  const style = styleBlock()
  const rules = {}
  const ruleRe = /\.(about-[a-z0-9-]+)\s*\{([^}]*)\}/g
  let match
  while ((match = ruleRe.exec(style))) rules[match[1]] = match[2]

  const TEXT_CLASSES = ['about-h1', 'about-ver', 'about-sect', 'about-body', 'about-dim', 'about-name']
  for (const cls of TEXT_CLASSES) {
    const block = rules[cls]
    assert.ok(block, `样式缺少 .${cls}`)
    const font = /font-size\s*:\s*(-?\d+(?:\.\d+)?)px/.exec(block)
    const line = /line-height\s*:\s*(-?\d+(?:\.\d+)?)px/.exec(block)
    assert.ok(font, `.${cls} 缺少 font-size`)
    assert.ok(line, `.${cls} 必须显式给 line-height（Vela 用它当行盒高度）`)
    const ratio = Number(line[1]) / Number(font[1])
    assert.ok(ratio >= 1.35, `.${cls} 行高 ${line[1]}px / 字号 ${font[1]}px = ${ratio.toFixed(2)}，低于 1.35 会切笔画`)
    assert.ok(!/(^|[\s;])height\s*:/.test(block), `.${cls} 不应写死 height，行盒会被裁`)
    assert.ok(/flex-shrink\s*:\s*0/.test(block), `.${cls} 必须 flex-shrink: 0，否则被 scroll 容器压扁`)
  }

  // 文字行容器（换行/开关行）同样不许固定高度或允许压缩；行高交给 padding 撑。
  for (const cls of ['about-wrap', 'about-head', 'about-row']) {
    const block = rules[cls]
    assert.ok(block, `样式缺少 .${cls}`)
    assert.ok(!/(^|[\s;])height\s*:/.test(block), `.${cls} 不应写死 height，改用 padding 撑高`)
    assert.ok(/flex-shrink\s*:\s*0/.test(block), `.${cls} 必须 flex-shrink: 0`)
  }

  // 滚动容器必须把高度锁在可视区（内容超出才滚），内容块自身高度自适应。
  const scrollBlock = /\.menu-content\s*\{([^}]*)\}/.exec(style)
  assert.ok(scrollBlock, '样式缺少 .menu-content')
  assert.ok(/height\s*:\s*100%/.test(scrollBlock[1]), '.menu-content 应锁 100% 可视高，交由 scroll 承接溢出')
})
