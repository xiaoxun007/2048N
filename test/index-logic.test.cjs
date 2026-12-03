const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vmModule = require('node:vm')

const root = path.join(__dirname, '..')
const sourcePath = path.join(root, 'src', 'pages', 'index', 'index.ux')
const source = fs.readFileSync(sourcePath, 'utf8')
const variants = JSON.parse(fs.readFileSync(path.join(root, 'scripts', 'variants.json'), 'utf8'))
const variantList = Object.values(variants)

const baseScript = source.slice(source.indexOf('<script>') + 8, source.indexOf('</script>'))

// 4×4 原版与 5×5 版共用同一份 index.ux：只替换 script 段里的单行 VARIANT 配置。
function variantScript(variant) {
  const config = JSON.stringify({
    key: variant.key,
    boardSize: variant.boardSize,
    saveDir: variant.saveDir,
    tileMax: variant.tileMax
  })
  const replaced = baseScript.replace(/const VARIANT = \{[\s\S]*?\};/,
    `const VARIANT = ${config};`)
  assert.ok(replaced.includes(`const VARIANT = ${config};`), 'VARIANT 配置行必须被替换')
  return replaced
}

function loadRuntime(variant, options = {}) {
  const script = variantScript(variant)
    .replace(/^\s*import .*$/gm, '')
    .replace('export default {', 'globalThis.__page = {') + `
globalThis.__test = {
  boardSize: () => BOARD_SIZE,
  cellCount: () => CELL_COUNT,
  variant: () => VARIANT,
  saveDir: () => SAVE_DIR,
  saveUri: () => GAME_DATA_URI,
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

// ---- CSS 几何解析：保证样式与 JS 位移参数同源，防止逐格漂移 ----

function styleBlock() {
  return source.slice(source.indexOf('<style>'), source.indexOf('</style>'))
}

function cssBlock(selector) {
  const match = new RegExp(`\\.${selector.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}\\s*\\{([^}]*)\\}`).exec(styleBlock())
  assert.ok(match, `样式缺少 .${selector}`)
  return match[1]
}

function cssPx(selector, property) {
  const match = new RegExp(`${property}\\s*:\\s*(-?\\d+(?:\\.\\d+)?)px`).exec(cssBlock(selector))
  assert.ok(match, `.${selector} 缺少 ${property}`)
  return Number(match[1])
}

function cssOffsets(prefix, axis) {
  const values = {}
  const pattern = new RegExp(`\\.${prefix}-(\\d+)\\s*\\{\\s*${axis}:\\s*(-?\\d+)px\\s*;?\\s*\\}`, 'g')
  let match
  while ((match = pattern.exec(styleBlock()))) values[Number(match[1])] = Number(match[2])
  return values
}

const LAYOUTS = [
  {name: 'capsule', prefix: 'cap', board: 'game-board'},
  {name: 'rect', prefix: 'rect', board: 'rect-board-light'},
  {name: 'watch', prefix: 'watch', board: 'watch-board'}
]

// ---- 模板结构：25 个固定节点，两个变体共用；4×4 多出的 9 个节点必须停在不可见态 ----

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

test('4×4 变体里第 17~25 个节点停在透明不可见态，不会多出格子', () => {
  const runtime = loadRuntime(variants.classic)
  const app = runtime.createApp()
  runtime.context.__test.setBoard([[2, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]])
  app.dark = false
  app.isRect = false
  app.isWatchRect = false
  runtime.context.__test.rm0(app, runtime.context.__test.getBoard())
  for (let i = 16; i < 25; i++) {
    assert.equal(app[`md${i}`], '', `md${i} 必须为空`)
    assert.equal(app[`tileClass${i}`], 'square tile-light-0', `tileClass${i} 必须停在透明基类`)
  }
  // 实际使用的 16 格都带上了 4×4 位置类名。
  for (let i = 0; i < 16; i++) {
    assert.match(app[`tileClass${i}`], new RegExp(`cap4-col-${i % 4}`), `tileClass${i} 缺少列类名`)
    assert.match(app[`tileClass${i}`], new RegExp(`cap4-row-${Math.floor(i / 4)}`), `tileClass${i} 缺少行类名`)
  }
})

test('两套尺寸的 CSS 几何族与 GEOMETRY 表逐格一致，且格子不溢出面板', () => {
  for (const variant of variantList) {
    const runtime = loadRuntime(variant)
    const size = variant.boardSize
    const geometry = runtime.context.__test.geometry()[size]
    for (const layout of LAYOUTS) {
      const spec = geometry[layout.name]
      assert.equal(spec.cols.length, size, `${layout.name} 列数应等于棋盘边长`)
      assert.equal(spec.rows.length, size, `${layout.name} 行数应等于棋盘边长`)

      const prefix = `${layout.prefix}${size}`
      const cols = cssOffsets(`${prefix}-col`, 'left')
      const rows = cssOffsets(`${prefix}-row`, 'top')
      for (let index = 0; index < size; index++) {
        assert.equal(cols[index], spec.cols[index], `${prefix} 第 ${index} 列偏移`)
        assert.equal(rows[index], spec.rows[index], `${prefix} 第 ${index} 行偏移`)
      }

      assert.equal(cssPx(`${prefix}-cell`, 'width'), spec.cell, `${prefix} 格子宽`)
      assert.equal(cssPx(`${prefix}-cell`, 'height'), spec.cell, `${prefix} 格子高`)
      assert.equal(cssPx(`${prefix}-cell`, 'border-radius'), spec.radius, `${prefix} 圆角`)
      assert.equal(cssPx(`${prefix}-cell`, 'font-size'), spec.font, `${prefix} 基础字号`)
      // 5 列/4 列后单格变窄，4/5 位数必须逐级降字号。
      assert.ok(cssPx(`${prefix}-n4`, 'font-size') < spec.font, `${prefix} 4 位数必须降字号`)
      assert.ok(cssPx(`${prefix}-n5`, 'font-size') <= cssPx(`${prefix}-n4`, 'font-size'), `${prefix} 5 位数号不得更大`)

      const boardWidth = cssPx(layout.board, 'width')
      const boardHeight = cssPx(layout.board, 'height')
      assert.ok(spec.cols[size - 1] + spec.cell <= boardWidth, `${prefix} 末列溢出面板`)
      assert.ok(spec.rows[size - 1] + spec.cell <= boardHeight, `${prefix} 末行溢出面板`)
      // 原版美术的留白本身可能有 1px 级不对称，这里只拦截明显的偏心。
      assert.ok(Math.abs(boardWidth - spec.cols[size - 1] - spec.cell - spec.cols[0]) <= 1,
        `${prefix} 左右留白偏差过大`)
      assert.ok(Math.abs(boardHeight - spec.rows[size - 1] - spec.cell - spec.rows[0]) <= 1,
        `${prefix} 上下留白偏差过大`)
      assert.ok(spec.cell >= 30, `${prefix} 格子过窄`)
    }
  }
})

test('两个变体的包名、桌面名、版本、存档目录与网格尺寸互不影响', () => {
  const classic = variants.classic
  const x5 = variants.x5
  assert.notEqual(classic.package, x5.package, '包名必须不同，否则无法并存')
  assert.notEqual(classic.name, x5.name, '桌面名必须不同')
  assert.notEqual(classic.versionName, x5.versionName, '版本名必须独立')
  assert.notEqual(classic.versionCode, x5.versionCode, 'versionCode 必须独立')
  assert.notEqual(classic.saveDir, x5.saveDir, '存档目录必须隔离')
  assert.equal(x5.saveDir.startsWith(classic.saveDir + '/'), false, '5×5 存档目录不能嵌套在 4×4 目录下')
  assert.equal(classic.saveDir.endsWith(x5.saveDir), false, '目录不能互相包含')
  assert.equal(classic.boardSize, 4)
  assert.equal(x5.boardSize, 5)

  const manifest = JSON.parse(fs.readFileSync(path.join(root, 'src', 'manifest.json'), 'utf8'))
  // 源 manifest 是 classic 直出版：包名/名称/版本必须与 variants.json 的 classic 一致。
  assert.equal(manifest.package, classic.package, 'src/manifest.json 应是 4×4 原版的包名')
  assert.equal(manifest.name, classic.name)
  assert.equal(manifest.versionName, classic.versionName)
  assert.equal(manifest.versionCode, classic.versionCode)

  // 运行期：两个变体的存档 URI、棋盘尺寸都取自各自的 VARIANT。
  const classicRuntime = loadRuntime(classic)
  const x5Runtime = loadRuntime(x5)
  assert.equal(classicRuntime.context.__test.boardSize(), 4)
  assert.equal(x5Runtime.context.__test.boardSize(), 5)
  assert.equal(classicRuntime.context.__test.saveUri(), classic.saveDir + '/game_data.json')
  assert.equal(x5Runtime.context.__test.saveUri(), x5.saveDir + '/game_data.json')

  // 实际读写用的目录也必须各自隔离。
  classicRuntime.createApp().onReady()
  x5Runtime.createApp().onReady()
  assert.ok(classicRuntime.accessUris.length > 0 && x5Runtime.accessUris.length > 0)
  assert.ok(classicRuntime.accessUris.every(uri => uri === classic.saveDir), '4×4 只应访问自己的存档目录')
  assert.ok(x5Runtime.accessUris.every(uri => uri === x5.saveDir), '5×5 只应访问自己的存档目录')

  // 几何表也必须按尺寸分开，不能共用一套坐标。
  const classicGeom = classicRuntime.context.__test.geometry()
  assert.equal(classicGeom[4].capsule.cell, 44)
  assert.equal(classicGeom[5].capsule.cell, 36)
})

for (const variant of variantList) {
  const SIZE = variant.boardSize
  const CELL_COUNT = SIZE * SIZE
  const tag = `[${variant.key} ${SIZE}×${SIZE}]`

  const emptyBoard = () => Array.from({length: SIZE}, () => new Array(SIZE).fill(0))
  const board = rows => rows.map(row => row.slice())
  const saved = (map, extra = {}) => JSON.stringify(Object.assign({
    ani: true,
    hs: 0,
    map,
    sc: 0,
    scoreMode: true
  }, extra))

  test(`${tag} 棋盘与格子数量为 ${SIZE}×${SIZE}`, () => {
    const runtime = loadRuntime(variant)
    assert.equal(runtime.context.__test.boardSize(), SIZE)
    assert.equal(runtime.context.__test.cellCount(), CELL_COUNT)
    assert.equal(runtime.context.__test.getBoard().length, SIZE)
    assert.equal(runtime.context.__test.getBoard()[0].length, SIZE)
    assert.equal(runtime.context.__test.variant().key, variant.key)
  })

  test(`${tag} 拒绝不可玩的存档，并恢复结束状态和最高分约束`, () => {
    const runtime = loadRuntime(variant)
    const app = runtime.createApp()
    const empty = emptyBoard()
    const nonPowerOfTwo = empty.slice()
    nonPowerOfTwo[0] = Array.from({length: SIZE}, (unused, j) => (j === 0 ? 3 : (j === 1 ? 2 : 0)))
    const full = []
    for (let i = 0; i < SIZE; i++) {
      full.push(Array.from({length: SIZE}, (unused, j) => (i + j) % 2 ? 4 : 2))
    }
    const normal = empty.slice()
    normal[0] = Array.from({length: SIZE}, (unused, j) => (j < 2 ? 2 : 0))

    assert.equal(runtime.context.__test.restoreGame(app, saved(empty)), false)
    assert.equal(runtime.context.__test.restoreGame(app, saved(nonPowerOfTwo)), false)
    assert.equal(runtime.context.__test.restoreGame(app, saved(full)), true)
    assert.equal(runtime.context.__test.getOver(), 1)
    assert.equal(runtime.context.__test.restoreGame(app, saved(normal, {hs: 1, lhs: 2, ls: 50, sc: 100})), true)
    assert.deepEqual({current: app.sco, high: app.hsc}, {current: 100, high: 100})
    assert.equal(runtime.context.__test.restoreGame(app, saved(normal, {ch: 1, lm: full})), true)
    app.hydrated = true
    app.chcb()
    assert.equal(runtime.context.__test.getOver(), 1)
  })

  test(`${tag} 错尺寸的存档被拒绝，按新局处理且不崩`, () => {
    const runtime = loadRuntime(variant)
    const app = runtime.createApp()
    // 另一套尺寸（4 或 5）的棋盘形状
    const otherSize = SIZE === 4 ? 5 : 4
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

  test(`${tag} 新方块只落在空格，填满 ${CELL_COUNT} 格后判定无路可走`, () => {
    const runtime = loadRuntime(variant)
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

  test(`${tag} 棋盘上仍可移动，且合并只发生一次`, () => {
    const runtime = loadRuntime(variant)
    const line = new Array(SIZE).fill(2)
    for (const direction of ['left', 'right']) {
      const level = emptyBoard()
      level[SIZE - 1] = line.slice()
      runtime.context.__test.setBoard(level)
      runtime.context.__test.resetPending()

      const method = direction === 'left' ? 'moveleft' : 'moveright'
      assert.equal(runtime.context.__test[method]({ani: false, sco: 0, hsc: 0}), true)
      const expected = collapse(line, direction === 'right')
      assert.deepEqual(runtime.context.__test.getBoard()[SIZE - 1], expected.line, `${direction} 行合并结果`)
      assert.equal(runtime.context.__test.getPendingScore(), expected.score, `${direction} 得分`)
    }
  })

  test(`${tag} 切后台会结算动画中的手势并持久化最终棋盘`, () => {
    const runtime = loadRuntime(variant)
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

  test(`${tag} 销毁页面会结算动画中的手势并持久化最终棋盘`, () => {
    const runtime = loadRuntime(variant)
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

  test(`${tag} 损坏存档会新开一局并在离开前写入`, () => {
    const runtime = loadRuntime(variant)
    const app = runtime.createApp()

    app.onReady()
    runtime.completeRead(0, '{')
    assert.equal(app.hydrated, true)
    app.onHide()

    assert.equal(runtime.writes.length, 1)
    assert.equal(runtime.writes[0].map.flat().filter(Boolean).length, 2)
    assert.equal(runtime.writes[0].map.length, SIZE)
  })

  test(`${tag} 存档写入串行，并始终保留最新快照`, () => {
    const runtime = loadRuntime(variant, {autoWrite: false})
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

  test(`${tag} 过期读档回调不能覆盖新页面状态`, () => {
    const runtime = loadRuntime(variant)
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

  test(`${tag} 四方向合并在 ${combinations} 组 ${SIZE}×${SIZE} 棋盘行上与参考规则一致`, () => {
    const runtime = loadRuntime(variant)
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
            const tails = SIZE === 5 ? values : [null]
            for (const e of tails) {
              const line = SIZE === 5 ? [a, b, c, d, e] : [a, b, c, d]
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

  test(`${tag} 三种布局的位移动画按本尺寸的几何表计算`, () => {
    const configs = [
      {info: {screenShape: 'circle', screenWidth: 212, screenHeight: 520}, layout: 'capsule'},
      {info: {screenShape: 'rect', screenWidth: 194, screenHeight: 368}, layout: 'rect'},
      {info: {screenShape: 'rect', screenWidth: 432, screenHeight: 514}, layout: 'watch'}
    ]
    for (const config of configs) {
      const runtime = loadRuntime(variant, {info: config.info})
      const spec = runtime.context.__test.geometry()[SIZE][config.layout]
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
}
