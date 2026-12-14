export const ASSET_CATEGORIES = [
  { kind: 'point_cloud', label: '点云', extensions: ['.pcd','.las','.laz','.ply','.xyz','.txt','.csv'] },
  { kind: 'model', label: '模型', extensions: ['.obj','.ply','.glb','.zip'] },
  { kind: 'terrain', label: 'DEM', extensions: ['.tif','.tiff','.geotiff'] }
]

export const ASSET_FILE_EXTENSIONS = [...new Set(ASSET_CATEGORIES.flatMap(category => category.extensions))]
export const ASSET_FILE_ACCEPT = ASSET_FILE_EXTENSIONS.join(',')

export function validateAssetFile(filename) {
  const extension = '.' + filename.split('.').pop().toLowerCase()
  if (!ASSET_FILE_EXTENSIONS.includes(extension)) throw new Error(`不支持该文件格式，支持 ${ASSET_FILE_EXTENSIONS.join(' / ')}。`)
}

export function validateAssetCategory(filename, kind) {
  const category = ASSET_CATEGORIES.find(item => item.kind === kind)
  if (!category) throw new Error('请先选择数据类型：点云、模型或 DEM。')
  const extension = '.' + filename.split('.').pop().toLowerCase()
  if (!category.extensions.includes(extension)) throw new Error(`所选文件不属于${category.label}类型，支持 ${category.extensions.join(' / ')}。`)
}
