const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const test = require('node:test')
const vmModule = require('node:vm')

const sourcePath = path.join(__dirname, '..', 'src', 'pages', 'index', 'index.ux')
const source = fs.readFileSync(sourcePath, 'utf8')

const SIZE = 5
const CELL_COUNT = SIZE * SIZE

function loadRuntime(options = {}) {
  const script = source.slice(source.indexOf('<script>') + 8, source.indexOf('</script>'))
    .replace(/^\s*import .*$/gm, '')
    .replace('export default {', 'globalThis.__page = {') + `
globalThis.__test = {
  boardSize: () => BOARD_SIZE,
  cellCount: () => CELL_COUNT,
  copyBoard,
  getBoard: () => board.map(row => row.slice()),
  getCanUndo: () => canUndo,
  getGeometry: () => ({
    capsule: {step: CAPSULE_CELL_STEP, colBase: CAPSULE_CELL_COL_BASE, rows: CAPSULE_CELL_ROW_OFFSETS},
    rect: {step: RECT_CELL_STEP, colBase: RECT_CELL_COL_BASE, rows: RECT_CELL_ROW_OFFSETS},
    watch: {step: WATCH_CELL_STEP, colBase: WATCH_CELL_COL_BASE, rows: WATCH_CELL_ROW_OFFSETS}
  }),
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
        request.success({screenShape: 'circle', screenWidth: 212, screenHeight: 520})
        request.complete()
      }
    },
    file: {
      access(request) {
        request.success()
      },
      mkdir(request) {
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

function board(rows) {
  return rows.map(row => row.slice())
}

function emptyBoard() {
  return Array.from({length: SIZE}, () => new Array(SIZE).fill(0))
}

function saved(map, extra = {}) {
  return JSON.stringify(Object.assign({
    ani: true,
    hs: 0,
    map,
    sc: 0,
    scoreMode: true
  }, extra))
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

test('棋盘与格子数量为 5×5', () => {
  const runtime = loadRuntime()
  assert.equal(runtime.context.__test.boardSize(), SIZE)
  assert.equal(runtime.context.__test.cellCount(), CELL_COUNT)
  assert.equal(runtime.context.__test.getBoard().length, SIZE)
  assert.equal(runtime.context.__test.getBoard()[0].length, SIZE)
})

test('四套布局的 CSS 坐标与动画位移参数一致，且 25 格不溢出面板', () => {
  const runtime = loadRuntime()
  const geometry = runtime.context.__test.getGeometry()
  const layouts = [
    {name: 'capsule', prefix: 'cap', square: 'square', board: 'game-board', tile: 0},
    {name: 'rect', prefix: 'rect', square: 'rect-square', board: 'rect-board-light', tile: 1},
    {name: 'watch', prefix: 'watch', square: 'watch-square', board: 'watch-board', tile: 2}
  ]

  for (const layout of layouts) {
    const spec = geometry[layout.name]
    const cols = cssOffsets(layout.prefix + '-col', 'left')
    const rows = cssOffsets(layout.prefix + '-row', 'top')
    for (let index = 0; index < SIZE; index++) {
      assert.equal(cols[index], spec.colBase + spec.step * index, `${layout.name} 第 ${index} 列偏移`)
      assert.equal(rows[index], spec.rows[index], `${layout.name} 第 ${index} 行偏移`)
    }
    assert.equal(cols[1] - cols[0], spec.step, `${layout.name} 列步长应等于动画步长`)

    const size = cssPx(layout.square, 'width')
    const height = cssPx(layout.square, 'height')
    assert.equal(size, height, `${layout.name} 格子应为正方形`)

    const boardWidth = cssPx(layout.board, 'width')
    const boardHeight = cssPx(layout.board, 'height')
    // 25 格必须落在面板内，且左右、上下留白对称（面板居中）。
    assert.ok(cols[SIZE - 1] + size <= boardWidth, `${layout.name} 末列溢出面板`)
    assert.ok(rows[SIZE - 1] + height <= boardHeight, `${layout.name} 末行溢出面板`)
    assert.equal(boardWidth - cols[SIZE - 1] - size, cols[0], `${layout.name} 左右留白应一致`)
    assert.equal(boardHeight - rows[SIZE - 1] - height, rows[0], `${layout.name} 上下留白应一致`)
    assert.ok(size >= 30, `${layout.name} 格子过窄`)

    // 4/5 位数降号字必须存在，避免窄格溢出。
    cssPx(layout.prefix + '-n4', 'font-size')
    cssPx(layout.prefix + '-n5', 'font-size')
  }
})

test('拒绝不可玩的存档，并恢复结束状态和最高分约束', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const empty = emptyBoard()
  const nonPowerOfTwo = empty.slice()
  nonPowerOfTwo[0] = [3, 2, 0, 0, 0]
  const full = []
  for (let i = 0; i < SIZE; i++) {
    full.push(Array.from({length: SIZE}, (unused, j) => (i + j) % 2 ? 4 : 2))
  }
  const normal = empty.slice()
  normal[0] = [2, 2, 0, 0, 0]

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

test('4×4 旧存档被拒绝，按新局处理且不崩', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const legacy = [[2, 4, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]

  app.onReady()
  runtime.completeRead(0, saved(legacy))
  assert.equal(app.hydrated, true)
  const restored = runtime.context.__test.getBoard()
  assert.equal(restored.length, SIZE)
  assert.equal(restored.flat().filter(Boolean).length, 2)

  app.onHide()
  assert.equal(runtime.writes.length, 1)
  assert.equal(runtime.writes[0].map.length, SIZE)
})

test('新方块只落在空格，填满 25 格后判定无路可走', () => {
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
  const board = runtime.context.__test.getBoard()
  assert.equal(filledLast, true, '只剩一格时应报告棋盘已满')
  assert.equal(board.flat().filter(Boolean).length, CELL_COUNT)
  assert.ok([2, 4].includes(board[SIZE - 1][SIZE - 1]))
  assert.equal(runtime.context.__test.isGameOver(), true)

  // 满盘且相邻无同值时不再产生方块，也不改变棋盘。
  const frozen = runtime.context.__test.getBoard()
  assert.equal(runtime.context.__test.newblock(app), true)
  assert.deepEqual(runtime.context.__test.getBoard(), frozen)
})

test('5×5 棋盘上仍可移动，且合并只发生一次', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const level = emptyBoard()
  level[4] = [2, 2, 2, 2, 2]
  runtime.context.__test.setBoard(level)
  runtime.context.__test.resetPending()

  assert.equal(runtime.context.__test.moveleft({ani: false, sco: 0, hsc: 0}), true)
  assert.deepEqual(runtime.context.__test.getBoard()[4], [4, 4, 2, 0, 0])
  assert.equal(runtime.context.__test.getPendingScore(), 8)

  runtime.context.__test.setBoard(level)
  runtime.context.__test.resetPending()
  assert.equal(runtime.context.__test.moveright({ani: false, sco: 0, hsc: 0}), true)
  assert.deepEqual(runtime.context.__test.getBoard()[4], [0, 0, 2, 4, 4])
})

test('切后台会结算动画中的手势并持久化最终棋盘', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const movable = emptyBoard()
  movable[0] = [0, 2, 2, 0, 0]

  app.onReady()
  runtime.completeRead(0, saved(movable))
  app.move({direction: 'left'})
  assert.equal(runtime.context.__test.getLocked(), true)

  app.onHide()

  const board = runtime.context.__test.getBoard()
  assert.equal(runtime.context.__test.getLocked(), false)
  assert.equal(board.flat().filter(Boolean).length, 2)
  assert.equal(runtime.writes.length, 1)
  assert.deepEqual(runtime.writes[0].map, board)
})

test('销毁页面会结算动画中的手势并持久化最终棋盘', () => {
  const runtime = loadRuntime()
  const app = runtime.createApp()
  const movable = emptyBoard()
  movable[0] = [0, 2, 2, 0, 0]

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
  initial[0] = [2, 2, 0, 0, 0]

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
  expected[0] = [2, 4, 0, 0, 0]
  const stale = emptyBoard()
  stale[0] = [0, 0, 0, 0, 8]

  oldApp.onReady()
  oldApp.onDestroy()
  newApp.onReady()
  runtime.completeRead(1, saved(expected))
  runtime.completeRead(0, saved(stale))

  assert.deepEqual(runtime.context.__test.getBoard(), expected)
})

function collapse(line, reverse) {
  const ordered = reverse ? line.slice().reverse() : line.slice()
  const nonzero = ordered.filter(Boolean)
  const output = []
  let score = 0
  for (let i = 0; i < nonzero.length; i++) {
    if (nonzero[i] === nonzero[i + 1]) {
      const merged = nonzero[i] * 2
      output.push(merged)
      score += merged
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

test('四方向合并在 3125 组 5×5 棋盘行上与参考规则一致', () => {
  const runtime = loadRuntime()
  const values = [0, 2, 4, 8, 16]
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

              assert.deepEqual(runtime.context.__test.getBoard(), boardFor(expected.line, direction),
                `${direction} ${line}`)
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
