import { Cartesian3, Matrix4 } from 'cesium'
import { sourceCenterMeters } from './pointCloudPlacement.js'

const ALIASES = {
  name: ['点名', '点号', '测点', '测点编号', '控制点', '控制点名', '控制点编号', '编号', '名称', 'name', 'point', 'pointname', 'pointid', 'id', 'no'],
  x: ['x', 'x坐标', '坐标x', '东坐标', 'e', 'east', 'easting', '北坐标', 'n', 'north', 'northing'],
  y: ['y', 'y坐标', '坐标y', '北坐标', 'n', 'north', 'northing', '东坐标', 'e', 'east', 'easting'],
  z: ['z', 'z坐标', '坐标z', '高程', '标高', '高度', 'h', 'height', 'elevation']
}
const header = value => String(value ?? '').trim().toLowerCase().replace(/[（(][^）)]*[）)]/g, '').replace(/[\s_\-.:：]/g, '')

export function suggestControlColumns(rows) {
  for (let index = 0; index < Math.min(rows.length, 30); index++) {
    const values = rows[index].map(header)
    const mapping = {}
    for (const field of ['name', 'x', 'y', 'z']) {
      mapping[field] = -1
      for (const alias of ALIASES[field]) {
        const col = values.indexOf(alias)
        if (col >= 0 && !Object.values(mapping).includes(col)) { mapping[field] = col; break }
      }
    }
    if (mapping.x >= 0 && mapping.y >= 0 && mapping.z >= 0) return { ...mapping, startRow: index + 2 }
  }
  const index = rows.findIndex(row => row.length >= 3)
  const first = rows[Math.max(index, 0)] || []
  const hasName = first.length >= 4
  return { name: hasName ? 0 : -1, x: hasName ? 1 : 0, y: hasName ? 2 : 1, z: hasName ? 3 : 2, startRow: Math.max(index, 0) + 1 }
}

export function parseCoordinate(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null
  const text = String(value ?? '').trim().replace(/，/g, ',')
  if (!/^[+-]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(text)) return null
  const number = Number(text.replace(/,/g, ''))
  return Number.isFinite(number) ? number : null
}

export function extractControlPoints(rows, mapping) {
  const columns = ['x', 'y', 'z'].map(axis => Number(mapping[axis]))
  if (columns.some(col => !Number.isInteger(col) || col < 0) || new Set(columns).size !== 3) throw new Error('X、Y、Z 必须选择三个不同的坐标列。')
  if (Number(mapping.name) >= 0 && columns.includes(Number(mapping.name))) throw new Error('点名列不能与坐标列相同。')
  const start = Number(mapping.startRow)
  if (!Number.isInteger(start) || start < 1 || start > rows.length) throw new Error('起始行超出当前工作表范围。')
  const points = [], invalid = [], names = new Set(), duplicates = []
  for (let index = start - 1; index < rows.length; index++) {
    const row = rows[index]
    const coords = columns.map(col => parseCoordinate(row[col]))
    if (coords.some(value => value === null)) { invalid.push(index + 1); continue }
    const name = Number(mapping.name) >= 0 ? String(row[Number(mapping.name)] ?? '').trim() : ''
    const pointName = name || `K${points.length + 1}`
    if (names.has(pointName)) duplicates.push(pointName)
    names.add(pointName)
    points.push({ name: pointName, x: coords[0], y: coords[1], z: coords[2], row: index + 1 })
  }
  if (points.length > 10000) throw new Error('每次最多导入 10,000 个控制点。')
  return { points, invalid, duplicates: [...new Set(duplicates)] }
}

// The source table uses original coordinates, while legacy tiles store centered vertices.
export function controlPointSourceFrame(primitive, analysis) {
  const mode = primitive.extras?.coordinateMode
  if (mode === 'source_cartesian' || mode === 'georeferenced_enu') return Matrix4.clone(primitive.modelMatrix)
  const center = sourceCenterMeters(primitive.extras, analysis)
  return Matrix4.multiply(primitive.modelMatrix, Matrix4.fromTranslation(Cartesian3.negate(center, new Cartesian3())), new Matrix4())
}

export function controlPointPositions(points, { unit }, frame) {
  const scale = { m: 1, cm: 0.01, mm: 0.001 }[unit]
  if (!scale) throw new Error('请选择有效的坐标单位。')
  return points.map(point => {
    if (![point.x, point.y, point.z].every(Number.isFinite)) throw new Error('控制点坐标必须为有限数值。')
    const position = Matrix4.multiplyByPoint(frame, new Cartesian3(point.x * scale, point.y * scale, point.z * scale), new Cartesian3())
    if (![position.x, position.y, position.z].every(value => Number.isFinite(value) && Math.abs(value) < 1e12)) throw new Error('控制点坐标超出可视化范围，请检查坐标数值和单位。')
    return position
  })
}
