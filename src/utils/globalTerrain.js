import { Credit, CustomHeightmapTerrainProvider, EllipsoidTerrainProvider, Event, GeographicTilingScheme, HeightmapTerrainData, TerrainProvider } from 'cesium'

const GRID = 64

export class TiandituTerrainProvider {
  constructor(token = '') {
    this.token = token
    this.tilingScheme = new GeographicTilingScheme()
    this.errorEvent = new Event()
    this.credit = new Credit('天地图 · 国家地理信息公共服务平台')
    this.hasWaterMask = false
    this.hasVertexNormals = false
    this.availability = undefined
    this.geometricError = TerrainProvider.getEstimatedLevelZeroGeometricErrorForAHeightmap(this.tilingScheme.ellipsoid, GRID, 2)
    this.pending = new Map()
    this.rawCache = new Map()
    this.derivedTiles = new Set()
    this.active = 0
    this.readyPromise = Promise.resolve(true)
    this.ready = true
  }
  getLevelMaximumGeometricError(level) { return this.geometricError / 2 ** level }
  getTileDataAvailable(x, y, level) { return level <= 14 }
  loadTileDataAvailability() { return undefined }
  requestTileGeometry(x, y, level, parentRequest = false) {
    if (level < 5) return Promise.resolve(new HeightmapTerrainData({ buffer: new Float32Array(GRID * GRID), width: GRID, height: GRID, childTileMask: 15 }))
    const key = `${level}/${x}/${y}`
    if (this.rawCache.has(key)) return Promise.resolve(new HeightmapTerrainData({
      buffer: this.rawCache.get(key).slice(), width: GRID, height: GRID,
      childTileMask: !this.derivedTiles.has(key) && level < 14 ? 15 : 0,
      createdByUpsampling: this.derivedTiles.has(key)
    }))
    if (this.pending.has(key)) return this.pending.get(key)
    if (this.active >= 6 && parentRequest !== true) return undefined
    this.active++
    // Browser keys are verified by the service from browser request headers.
    // Some Tianditu subdomains intermittently reject CORS; retry another host.
    const request = async () => {
      let lastError
      for (let attempt = 0; attempt < 3; attempt++) {
        const url = this.token
          ? `https://t${((x+y)+attempt)%8}.tianditu.gov.cn/mapservice/swdx?x=${x}&y=${y}&l=${level+1}&tk=${encodeURIComponent(this.token)}`
          : `/api/terrain/tianditu/${key}`
        try {
          const response = await fetch(url, { signal: AbortSignal.timeout(15000) })
          if (response.ok || attempt === 2) return response
        } catch (error) { lastError = error }
      }
      throw lastError || new Error('天地图 DEM 请求失败')
    }
    const promise = request()
      .then(async response => {
        if (!response.ok) {
          const error = await response.json().catch(() => null)
          throw new Error(error?.detail || error?.msg || '天地图 DEM 加载失败')
        }
        let buffer = await response.arrayBuffer()
        // Empty 200 responses mean this region has no tile at that level.
        // Resample a real parent DEM instead of replacing it with a flat tile.
        if (!buffer.byteLength && level > 5) {
          return this.parentTerrain(x, y, level)
        }
        if (this.token) buffer = await decodeTiandituDEM(buffer)
        if (buffer.byteLength !== GRID * GRID * 4) throw new Error('天地图 DEM 网格长度无效')
        this.rawCache.set(key, new Float32Array(buffer.slice(0)))
        this.trimCache()
        return new HeightmapTerrainData({ buffer: new Float32Array(buffer), width: GRID, height: GRID, childTileMask: level < 14 ? 15 : 0 })
      }).catch(error => { this.errorEvent.raiseEvent({ message: error.message }); throw error })
      .finally(() => { this.active--; this.pending.delete(key) })
    this.pending.set(key, promise)
    return promise
  }
  async parentTerrain(x, y, level) {
    // A typical Tianditu INT dataset ends at service level 12 (Cesium level 11).
    let parentLevel = Math.min(level - 1, 11)
    while (parentLevel >= 5) {
      const scale = 2 ** (level - parentLevel), px = Math.floor(x / scale), py = Math.floor(y / scale)
      const key = `${parentLevel}/${px}/${py}`
      let parent = this.rawCache.get(key)
      if (!parent) {
        // Reuse the same request queue; leave one slot for the parent query.
        const data = this.requestTileGeometry(px, py, parentLevel, true)
        if (!data) throw new Error('地形父瓦片请求繁忙，请稍后重试')
        await data
        parent = this.rawCache.get(key)
      }
      if (parent) {
        const source = new HeightmapTerrainData({ buffer: parent, width: GRID, height: GRID })
        const parentRectangle = this.tilingScheme.tileXYToRectangle(px, py, parentLevel)
        const rectangle = this.tilingScheme.tileXYToRectangle(x, y, level)
        const buffer = new Float32Array(GRID * GRID)
        for (let row = 0; row < GRID; row++) for (let col = 0; col < GRID; col++) {
          buffer[row*GRID+col] = source.interpolateHeight(parentRectangle, rectangle.west+col/(GRID-1)*rectangle.width, rectangle.north-row/(GRID-1)*rectangle.height)
        }
        this.rawCache.set(`${level}/${x}/${y}`, buffer.slice())
        this.derivedTiles.add(`${level}/${x}/${y}`)
        this.trimCache()
        return new HeightmapTerrainData({ buffer, width: GRID, height: GRID, childTileMask: 0, createdByUpsampling: true })
      }
      parentLevel--
    }
    throw new Error('该位置暂无可用天地图 DEM')
  }
  trimCache() {
    while (this.rawCache.size > 128) {
      const key = this.rawCache.keys().next().value
      this.rawCache.delete(key)
      this.derivedTiles.delete(key)
    }
  }
}

export async function decodeTiandituDEM(compressed) {
  const raw = await new Response(new Blob([compressed]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer()
  if (raw.byteLength !== 150 * 150 * 2) throw new Error('天地图返回的 DEM 格式无效')
  const view = new DataView(raw)
  const heights = new Float32Array(GRID * GRID)
  for (let row = 0; row < GRID; row++) {
    for (let col = 0; col < GRID; col++) {
      const sourceRow = Math.floor(row * 149 / (GRID - 1)), sourceCol = Math.floor(col * 149 / (GRID - 1))
      const height = view.getUint16((sourceRow * 150 + sourceCol) * 2, true)
      heights[row * GRID + col] = height > 10000 ? 0 : height
    }
  }
  return heights.buffer
}

export function syntheticGroundHeight(east, north) {
  return 3 * Math.sin(east / 80) * Math.cos(north / 70) + 0.015 * east
}

export function createExampleTerrain({ longitude, latitude, height }) {
  const tilingScheme = new GeographicTilingScheme()
  const lon0 = longitude * Math.PI / 180, lat0 = latitude * Math.PI / 180
  return new CustomHeightmapTerrainProvider({ width: GRID, height: GRID, tilingScheme, credit: '合成 DEM · 地上地下可视化测试',
    callback(x, y, level) {
      const rectangle = tilingScheme.tileXYToRectangle(x, y, level)
      const values = new Float32Array(GRID * GRID)
      for (let row = 0; row < GRID; row++) {
        const lat = rectangle.north - row / (GRID - 1) * rectangle.height
        for (let col = 0; col < GRID; col++) {
          const lon = rectangle.west + col / (GRID - 1) * rectangle.width
          const east = (lon - lon0) * 6378137 * Math.cos(lat0), north = (lat - lat0) * 6378137
          const fade = Math.max(0, 1 - Math.max(Math.abs(east), Math.abs(north)) / 20000)
          values[row * GRID + col] = fade * (height + syntheticGroundHeight(east, north))
        }
      }
      return values
    }
  })
}

export const flatTerrainProvider = () => new EllipsoidTerrainProvider()
