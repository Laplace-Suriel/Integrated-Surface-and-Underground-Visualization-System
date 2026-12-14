import test from 'node:test'
import assert from 'node:assert/strict'
import { deflateSync } from 'node:zlib'
import { decodeTiandituDEM, syntheticGroundHeight, createExampleTerrain, TiandituTerrainProvider } from '../src/utils/globalTerrain.js'
import { Cartographic } from 'cesium'

test('Tianditu compressed INT heights decode with correct row order and resampling', async () => {
  const grid=new Uint16Array(150*150)
  for(let row=0;row<150;row++) for(let col=0;col<150;col++) grid[row*150+col]=row*10+col
  const decoded=new Float32Array(await decodeTiandituDEM(deflateSync(grid)))
  assert.equal(decoded.length,64*64)
  for(const [row,col] of [[0,0],[63,63],[25,40]]) assert.equal(decoded[row*64+col],Math.floor(row*149/63)*10+Math.floor(col*149/63))
  await assert.rejects(()=>decodeTiandituDEM(deflateSync(Buffer.alloc(20))),/格式/)
})

test('example terrain and Tianditu provider expose globe geometry in the same geographic tiling scheme', async () => {
  const anchor={longitude:116.397,latitude:39.908,height:50}
  const provider=createExampleTerrain(anchor)
  const position=Cartographic.fromDegrees(anchor.longitude,anchor.latitude)
  const tile=provider.tilingScheme.positionToTileXY(position,16)
  const terrain=await provider.requestTileGeometry(tile.x,tile.y,16)
  const rectangle=provider.tilingScheme.tileXYToRectangle(tile.x,tile.y,16)
  assert.ok(Math.abs(terrain.interpolateHeight(rectangle,position.longitude,position.latitude)-50)<0.1)
  assert.equal(syntheticGroundHeight(0,0),0)
  const tdt=new TiandituTerrainProvider()
  assert.equal(tdt.getTileDataAvailable(0,0,15),false)
  assert.equal(tdt.getLevelMaximumGeometricError(1),tdt.getLevelMaximumGeometricError(0)/2)
  const low=await tdt.requestTileGeometry(0,0,0)
  assert.equal(low.interpolateHeight(tdt.tilingScheme.tileXYToRectangle(0,0,0),-2,0),0)
})

test('empty high-level DEM uses real parent elevations and cached data stays reusable after mesh creation', async () => {
  const provider = new TiandituTerrainProvider('test-browser-key')
  const original = globalThis.fetch
  const calls = []
  globalThis.fetch = async url => {
    const level = Number(new URL(url).searchParams.get('l')) - 1
    calls.push(level)
    return level === 12 ? new Response(new Uint8Array())
      : new Response(deflateSync(new Uint16Array(150 * 150).fill(48)))
  }
  try {
    const tile = await provider.requestTileGeometry(6744, 1139, 12)
    const rectangle = provider.tilingScheme.tileXYToRectangle(6744, 1139, 12)
    assert.equal(tile.interpolateHeight(rectangle, (rectangle.west + rectangle.east) / 2, (rectangle.north + rectangle.south) / 2), 48)
    assert.equal(tile.wasCreatedByUpsampling(), true)
    assert.equal(tile.isChildAvailable(6744,1139,13488,2278),false)
    const again = await provider.requestTileGeometry(6744,1139,12)
    assert.notEqual(again, tile)
    assert.equal(again.wasCreatedByUpsampling(),true)
    assert.deepEqual(calls,[12,11])
  } finally { globalThis.fetch = original }
})
