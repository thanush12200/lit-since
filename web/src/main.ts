import './style.css'
import { type Bench, bench } from './bench'
import { type Camera, limit, viewOf } from './camera'
import { END, type Scene, scene, SECONDS } from './film'
import { frame, type Name } from './frames'
import type { Screen } from './globe'
import { type Globe, Hands } from './hands'
import { Line } from './line'
import { type MapFile, readMap } from './map'
import { Meter } from './meter'
import { Pace } from './pace'
import { Renderer } from './renderer'
import { Stock } from './stock'

const FOLDER = 'data/map/'
const TILES = 48 // about 32 MB on the graphics chip
const FINEST = 3 // pixels of the glass per CSS pixel. More cannot be seen
const PIXELS = 8.3e6 // and never more than a screen of 3840 x 2160

const query = new URLSearchParams(location.search)
const root = document.documentElement
const quiet = matchMedia('(prefers-reduced-motion: reduce)')

class App implements Globe {
  camera: Camera
  screen: Screen
  private home: Camera // where the globe stands until somebody moves it
  private canvas: HTMLCanvasElement
  private readonly map: MapFile
  private readonly line: Line
  private readonly hands: Hands
  private readonly pace = new Pace()
  private readonly meter: Meter | null
  private readonly view: Name
  private renderer!: Renderer
  private stock!: Stock
  private scene: Scene = END
  private film: number | null = null // seconds since the opening began
  private bench: Bench | null = null
  private running = false
  private last = 0
  private stale = true // something has changed since the last drawing
  private asked = 0

  constructor(map: MapFile, canvas: HTMLCanvasElement) {
    this.map = map
    this.canvas = canvas
    const wanted = query.get('view')
    this.view = wanted === 'down' || wanted === 'low' ? wanted : 'start'
    ;({ camera: this.home, screen: this.screen } = frame(this.view, canvas.clientWidth, canvas.clientHeight))
    this.camera = this.home
    this.go(query.get('at'))
    this.meter = query.has('fps') ? new Meter(document.body) : null
    this.line = new Line(document.querySelector('.line')!, (now) => {
      this.touched()
      this.scene = { ...END, now }
      this.wake()
    })
    this.hands = new Hands(this, document.querySelector('main')!)
    new ResizeObserver(() => this.resize()).observe(document.querySelector('main')!)
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState === 'visible') this.revive()
    })
  }

  get calm(): boolean {
    return quiet.matches
  }

  /** Loads the first pictures and shows them, with the opening when there is still time for it. */
  async begin(): Promise<void> {
    const { canvas } = this
    const once = { once: true }
    canvas.addEventListener('webglcontextrestored', () => this.begin().catch(report), once)
    canvas.addEventListener(
      'webglcontextlost',
      (event) => {
        event.preventDefault() // only then the browser gives it back
        this.stock.end()
        root.dataset.state = 'still'
      },
      once,
    )
    this.renderer = new Renderer(canvas, this.map, TILES)
    this.stock = new Stock(this.renderer, this.map, FOLDER, TILES, () => this.wake())
    await this.stock.begin()

    const film = query.get('film') // ?film=2.5 stops the opening after 2.5 seconds, for a look at it
    if (film) this.show(Number(film))
    else if (inTheDark() && !query.has('at') && !query.has('bench')) this.film = 0
    root.classList.remove('dark')
    root.dataset.state = this.film === null ? 'ready' : 'film'
    this.wake()
    if (query.has('bench')) this.bench = bench(this.screen, () => this.renderer.chip)
  }

  touched(): void {
    if (this.film === null) return
    this.film = null
    this.scene = END
    this.settle()
    this.wake()
  }

  wake(): void {
    this.stale = true
    if (this.running) return
    this.running = true
    this.last = 0
    requestAnimationFrame((time) => this.tick(time))
  }

  private tick(time: number) {
    const ms = this.last ? time - this.last : 0
    this.last = time
    const before = this.camera
    let moving = this.hands.step(ms)
    if (this.film !== null) {
      this.show((this.film += Math.min(ms, 100) / 1000))
      if (this.film >= SECONDS) this.touched()
      moving = true
    }
    if (this.bench) {
      const camera = this.bench.step(ms, this.pace.scale)
      if (camera) this.camera = camera
      else this.bench = null
      moving = true
    }
    if (time - this.asked > 100 || !moving) {
      this.asked = time
      this.stock.ask(viewOf(this.camera, this.screen), this.screen, this.ratio, this.camera === this.home)
    }
    const fading = this.stock.fade(ms)
    if (this.stale || fading || !moving || this.film !== null || this.camera !== before) {
      this.stale = false
      if (moving && ms) this.pace.frame(ms)
      this.draw(moving ? this.pace.scale : 1)
      this.meter?.frame(ms, this.canvas, this.pace.scale, this.renderer.chip)
    }
    if (moving || fading) {
      requestAnimationFrame((next) => this.tick(next))
    } else {
      // The last picture stays on the screen without any work, in the full resolution.
      this.running = false
      this.pace.rest()
      root.dataset.busy = String(this.stock.busy)
    }
  }

  /** One moment of the opening. The words come with the lights they speak of. */
  private show(seconds: number) {
    this.scene = scene(seconds)
    this.line.show(this.scene.now)
    root.dataset.words = this.scene.now > 0 ? 'both' : seconds > 1.2 ? 'amber' : 'none'
  }

  private draw(scale: number) {
    const { canvas, screen } = this
    const width = Math.round(screen.width * this.ratio * scale)
    const height = Math.round(screen.height * this.ratio * scale)
    if (canvas.width !== width || canvas.height !== height) {
      canvas.width = width
      canvas.height = height
    }
    this.renderer.draw(viewOf(this.camera, screen), screen, width / screen.width, this.scene)
  }

  private get ratio(): number {
    const { width, height } = this.screen
    return Math.min(devicePixelRatio, FINEST, Math.sqrt(PIXELS / (width * height)))
  }

  private resize() {
    const { clientWidth, clientHeight } = this.canvas
    if (!clientWidth || (clientWidth === this.screen.width && clientHeight === this.screen.height)) return
    const { camera, screen } = frame(this.view, clientWidth, clientHeight)
    const distance = (this.camera.distance * screen.lens) / this.screen.lens
    this.screen = screen
    // Untouched, India is framed again. Otherwise the place in the middle and the scale stay.
    if (this.camera === this.home) this.camera = this.home = camera
    else this.camera = limit({ ...this.camera, distance }, screen)
    this.wake()
  }

  /** ?at=25.6,85.1,300 opens with 300 km across the shorter side of the window. */
  private go(at: string | null) {
    const [lat = NaN, lon = NaN, across = NaN] = (at ?? '').split(',').map(Number)
    if (!Number.isFinite(lat + lon + across) || across <= 0) return
    const { width, height, lens } = this.screen
    const distance = (across * lens) / Math.min(width, height)
    this.camera = limit({ ...this.camera, lat, lon, distance }, this.screen)
  }

  private settle() {
    root.dataset.state = 'ready'
    root.dataset.words = 'both'
    this.line.show(this.scene.now)
  }

  /** A phone may throw the picture away while the page sleeps, and not always give it back. */
  private revive() {
    if (!this.renderer?.gl.isContextLost()) return this.wake()
    setTimeout(() => {
      if (!this.renderer.gl.isContextLost()) return
      const fresh = this.canvas.cloneNode() as HTMLCanvasElement
      this.canvas.replaceWith(fresh)
      this.canvas = fresh
      this.begin().catch(report)
    }, 1000)
  }
}

/** The page begins in the dark and waits for the opening, but not for long. Then the still picture comes up. */
function inTheDark(): boolean {
  return root.classList.contains('dark') && getComputedStyle(document.querySelector('.still')!).opacity === '0'
}

/** Without WebGL or without the map, the still picture and the words stay. */
function report(error: unknown) {
  console.warn('The globe does not move here:', error)
  root.classList.remove('dark')
  root.dataset.state = 'still'
}

readMap(FOLDER)
  .then((map) => new App(map, document.querySelector('canvas')!).begin())
  .catch(report)
