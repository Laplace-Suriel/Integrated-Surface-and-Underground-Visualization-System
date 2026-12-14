import test from 'node:test'
import assert from 'node:assert/strict'
import { ASSET_FILE_ACCEPT, ASSET_CATEGORIES, validateAssetFile, validateAssetCategory } from '../src/utils/assetCategories.js'

test('automatic upload accepts every supported extension without category selection', () => {
  for (const category of ASSET_CATEGORIES) for (const ext of category.extensions) {
    assert.doesNotThrow(() => validateAssetFile(`data${ext.toUpperCase()}`))
    assert.ok(ASSET_FILE_ACCEPT.split(',').includes(ext))
  }
  for (const name of ['data.exe', 'data.xlsx', 'data', 'data.las.exe']) assert.throws(() => validateAssetFile(name), /不支持/)
})

test('file selection requires a category and accepts only compatible file types', () => {
  for (const name of ['a.las','a.LAZ','a.xyz','a.pcd','a.ply']) assert.doesNotThrow(() => validateAssetCategory(name,'point_cloud'))
  for (const name of ['a.obj','a.glb','a.zip','a.ply']) assert.doesNotThrow(() => validateAssetCategory(name,'model'))
  for (const name of ['a.tif','a.TIFF','a.geotiff']) assert.doesNotThrow(() => validateAssetCategory(name,'terrain'))
  for (const [name,kind] of [['a.las',''],['a.obj','point_cloud'],['a.xyz','model'],['a.glb','terrain']]) {
    assert.throws(() => validateAssetCategory(name,kind),/类型/)
  }
})
