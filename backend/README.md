# FastAPI + SQLite 后端

后端与 Vue/Cesium 前端独立运行，SQLite 由 Python 标准库提供，无须安装数据库服务。
当前提供本地资产上传、后台切片、文件发布、点云分析及数据集元信息管理。
另支持采空区顶底板网格土方量计算，见下方接口说明。
前端已使用本地资产服务，移除了 ion 资产接口、S3 上传和 ion 全球地形/影像依赖。

## 安装

使用 Conda 环境 **`mine-backend`**，Python 3.10。在项目根目录的 Anaconda PowerShell 中执行：

```powershell
conda env create -f backend\environment.yml
conda activate mine-backend
```

环境文件会自动安装 `requirements-dev.txt` 中的后端与测试依赖。
环境设置了 `PYTHONNOUSERSITE=1`，避免读取 Windows 用户目录中其他项目的 Python 包。
后续更新依赖可在激活环境后执行 `python -m pip install -r backend\requirements-dev.txt`。
仅部署运行时可使用 `backend\requirements.txt`。后端使用独立依赖文件，原有点云脚本的
根目录 `requirements.txt` 保留不变。

## 启动

```powershell
powershell -ExecutionPolicy Bypass -File .\backend\start.ps1
```

脚本通过 `conda run -n mine-backend` 启动，不需要预先激活环境。
优先使用 `CONDA_EXE` 或 PATH 中的 Conda，并兼容本机安装位置 `D:\Anaconda`；
其他安装位置可追加 `-CondaExecutable '完整的conda.exe路径'`。
开发时可追加 `-Reload`，其他端口可追加 `-Port 8001`。默认只监听本机 `127.0.0.1:8000`。
也可以激活环境后直接执行：

```powershell
conda activate mine-backend
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

- 接口文档：<http://127.0.0.1:8000/docs>
- 健康检查：<http://127.0.0.1:8000/api/health>
- 数据集列表：<http://127.0.0.1:8000/api/datasets>

数据库首次启动时自动创建在 `backend/data/app.db`，启动与重启不会清空已有数据。
可通过环境变量 `MINE_DATABASE_PATH` 指定其他数据库文件。
数据库与本地源码备份已加入 `.gitignore`。Conda 环境位于 Conda 的环境目录，
可通过 `conda env list` 查看，不放在项目源码目录中。

## 与前端连接

Vite 已将 `/api` 代理到 `http://127.0.0.1:8000`。启动后端后，在另一终端执行 `npm run dev`。
前端可以通过 `fetch('/api/datasets')` 请求本地接口。修改 Vite 配置后需要重启前端开发服务。
如果更改后端端口，需要同时修改 Vite 代理地址。生产部署需要在 Web 服务器中另行配置 `/api` 转发。

「本地数据」和「上传数据」均连接下面的本地资产接口。Cesium 继续承担前端渲染。
资产分类使用已有字段 `assets.kind`：`point_cloud`（点云）、`model`（模型）、`terrain`（DEM）。`GET /api/assets` 返回全部未移除资产，增加 `?kind=point_cloud`、`?kind=model`、`?kind=terrain` 可筛选对应类别；非法类别返回 422。分类不会改变原始文件、已有 ID 或处理状态。
`POST /api/assets` 的 multipart 字段 `kind` 接收上述三种类型，保存前校验文件扩展名及 PLY 是否含面；格式或内容与类型不符返回 400。界面要求选择类型；兼容旧接口调用时省略 `kind` 仍自动判断。

## 采空区土方量接口

| 接口 | 行为 |
| --- | --- |
| `POST /api/goaf-volumes` | JSON `asset_id`、`grid_size_m`（默认 0.5）、`min_thickness_m`（默认 0.2），返回 202 后台任务 |
| `GET /api/goaf-volumes` | 最近 20 条计算记录，包含参数、状态、进度、结果和错误 |
| `GET /api/goaf-volumes/{id}` | 查询单条任务，状态为 QUEUED / PROCESSING / COMPLETE / ERROR |
| `GET /api/goaf-volumes/demo.xyz` | 下载生成的 L 形采空区测试点云（米） |

仅接受 `COMPLETE` 状态的本地点云，读取完整原始文件而非显示预览。计算与切片共用单线程队列，
同时最多一个未完成的土方量任务；重复提交返回 409。任务与结果存入 SQLite `goaf_volumes` 表，
异常退出的未完成任务在启动时标记为失败，可重新计算。源文件与瓦片不改写。

结果含 `volume_m3`、`footprint_area_m2`、`mean_thickness_m`、净高范围、有效源点数、
有效网格数、源坐标原点（米）以及最多 1600 个网格的 XY 预览。网格四角均具有顶底板且净高达标才计入，
不对缺测区补齐。面积占比的分母是源数据 XY 包围矩形，不代表测量完整率。每任务最多 25 万节点，
使用两遍流式读取与有界网格内存；不缓存完整点集（PLY 读取沿用现有解析器）。

算法为 Z 向单层顶底板包络积分：节点按最近 XY 网格归并，取最低/最高 Z，
每四边形沿固定对角线分为两个三角形后积分净高。适用于已隔离、清理的单个采空区；
不支持多层叠置和悬垂结构，也不能证明点云闭合。过粗网格、离群点可高估，缺测可低估。
结果为原位几何方量，不含松散、压实系数。

运行 `python -m backend.examples.generate_goaf --verify` 可重新生成箱体和 L 形空腔点云及误差报告。
运行 `python -m unittest backend.tests.test_goaf_volume -v` 验证已知体积、凹部、单位、缺测、
退化数据、网格上限、接口和持久化。示例理论体积分别为 960 m³、735 m³，默认网格下误差小于 1e-6 m³。
这仅验证无噪声网格对齐模拟数据的算法行为，不作为实际测量精度指标。

## 本地资产服务

| 接口 | 行为 |
| --- | --- |
| `POST /api/assets` | multipart `file` + `coordinate_unit`，保存文件并返回 202，后台处理 |
| `GET /api/assets` | 本地目录，包含进度、状态、错误和已发布的瓦片地址 |
| `GET /api/assets/{id}` | 单项状态（UPLOADING / QUEUED / PROCESSING / COMPLETE / ERROR） |
| `GET /api/assets/{id}/preview` | 完成的点云统计与有限预览点，用于大屏图表 |
| `GET /api/assets/{id}/tiles/{path}` | 发布本地 tileset 与依赖文件 |
| `GET /api/assets/{id}/source` | 下载原始文件 |
| `DELETE /api/assets/{id}` | 软删除目录记录，源文件和瓦片保留；处理中不允许移除 |

上传文件保存在 `backend/data/assets/<id>/source.<扩展名>`，瓦片在该目录的 `tiles/` 下，
SQLite 的 `assets` 表保存目录、源文件单位、统计、处理状态与错误。该目录已被 Git 忽略。
如配置 `MINE_DATABASE_PATH`，默认资产目录随数据库一起位于其父目录的 `assets/`。
部署为单个后端进程，内部使用单线程任务队列处理切片，避免多个大任务同时占用内存。
正常退出会等待已有任务完成；异常中断的未完成任务在重启后标记为失败，源文件保留，需重新上传。

### 格式与处理范围

- **PCD / LAS / LAZ / PLY / XYZ / TXT / CSV**：全量有效点统计，生成空间二叉树和 PNTS 瓦片；
  内层为粗层采样，叶层保留全部有效点，使用 `REPLACE` 层级逐步细化。
  各瓦片包围盒、局部坐标和字节对齐由新后端生成，不调用根目录旧的实验转换脚本。
  顶点减去源点云重心并按 m/cm/mm 换算，根节点 `transform` 加回以米计的源坐标重心，
  `extras.coordinateMode=source_cartesian`；多个点云按原坐标对齐。
  前端只减去共用显示基准再应用 ENU，保留相对位置、距离及高差。
  旧版 `centered_local` 瓦片通过 `extras.sourceCenter/sourceUnit` 恢复同样位置，无需重新切片。
  统计保留源坐标；不自动识别 CRS 或地理配准，不同坐标系须先统一。
  瓦片按高度渐变着色，原始颜色与其他字段保留在原始文件中，未写入生成瓦片。
- **GLB**：自包含的静态 glTF 2.0 模型，包装为 3D Tiles 1.1，处理 Y-up 与节点变换并居中；
  不支持骨骼、GPU 实例变换或外置贴图/缓冲，需先烘焙并嵌入依赖。
- **OBJ / PLY 网格**：PLY 根据文件头的非零 `face` 数自动识别网格，无面 PLY 继续按点云处理；支持 ASCII、大小端二进制 PLY。
  保留法向量与顶点色，将多边形转换为三角面；源坐标按 Z-up 解释并按所选单位换算为米。
  在双精度下先减去源包围盒中心，再转换为 glTF Y-up 并导出自包含 GLB，根节点恢复源坐标中心，
  与点云共用 `source_cartesian` 显示基准，避免大坐标精度损失与各模型单独居中重叠。
  转换为 3D Tiles 1.1 单瓦片，暂不生成网格分块或 LOD；最多 512 MiB、300 万顶点、500 万三角面。
  单个 OBJ 不解析外置 MTL 或贴图；带纹理模型请先导出自包含 GLB。
  网格元数据保存到 SQLite `mesh_info_json`，自动迁移旧数据库，不占用点云分析字段。
- **3D Tiles ZIP**：导入已经切片的完整显式 tileset 包，可有一层外包装目录，
  包内须含主 `tileset.json` 与全部依赖；校验路径、重复文件、缺失依赖和 JSON 外部地址。
  已有包保持其原始坐标和比例。隐式切片模板暂不支持。
- **DEM GeoTIFF**：保存并通过本地源文件接口交给原有前端 DEM 预览器；不转换为全球 quantized-mesh 地形服务，
  DOM 多波段影像和其他栅格服务尚未迁移，需另行接入本地影像切片。

单文件默认上限 2 GiB，资产上传、单独分析和默认点云读取使用同一上限，前端通过 `GET /api/config` 读取。
可在启动后端的 PowerShell 中配置，例如提高到 4 GiB：

```powershell
$env:MINE_MAX_UPLOAD_MIB = '4096'
powershell -ExecutionPolicy Bypass -File .\backend\start.ps1
```

该变量须为正整数，单位 MiB；修改后需重启后端。移除该变量后恢复默认 2048 MiB。
点云自动切片默认上限为 5000 万个有效点，可单独设置正整数环境变量 `MINE_MAX_TILING_POINTS`，重启后端生效：

```powershell
$env:MINE_MAX_TILING_POINTS = '50000000'
powershell -ExecutionPolicy Bypass -File .\backend\start.ps1
```

上传大小、切片点数和 ZIP 解压上限是独立限制；ZIP 解压仍最多 2 GiB / 20000 个文件。
LAS/LAZ 以 10 万点为一块读取，保存内部 XYZ 磁盘缓存，PCA、预览和切片共用缓存，只解码一次源文件。
切片按空间位置分成磁盘子块，每次仅处理一个缓冲区；精细叶瓦片最多 5 万点且覆盖全部有效点，
内部层抽样最多 2000 点，Cesium 使用 REPLACE 按视距加载。大量重复坐标时按记录数分半，保证划分终止。
预览最多 10 万点，随资产持久保存，重新加载无需重新分析或解压 LAZ。
临时目录 `.processing-*`、`.tiling-*` 在正常完成或捕获异常后清理；强制终止进程可能留下临时目录。
LAS/LAZ 处理前根据点数估算磁盘需求（每点约 92 bytes 加余量，源文件另计）；其他格式同样需要缓存与输出空间。
分块切片不会将整个点集复制到 RAM，但 PLY 的读取仍由 plyfile 库负责，ASCII PLY 可能整体载入。
提高上限后的实际处理时间和容量仍需结合机器、磁盘和数据验证。
暂不支持 `binary_compressed` PCD；FBX 等模型请先导出自包含 GLB，或使用完整 3D Tiles ZIP。
全球场景支持天地图 DEM 与影像，未配置 Key 时使用椭球底面。原有 ion 资产不会自动导入，请重新上传原文件或完整瓦片 ZIP。

天地图浏览器端 Key 在本机 `backend/data/tianditu.json` 的 `token` 字段或环境变量 `MINE_TIANDITU_TOKEN` 配置，`GET /api/config` 的 `terrain.browser_key` 提供给前端。浏览器端 Key 必须由浏览器直连，不能作为服务端代理凭据；Key 不写入源码和 Git。天地图控制台需放行应用域名及 DEM/影像服务权限。
兼容服务端类型 Key 的 DEM 转换接口为 `GET /api/terrain/tianditu/{level}/{x}/{y}`，接收 `X-Tianditu-Key`，返回 64×64 little-endian Float32 高程（米）；浏览器端默认不使用该代理。DEM 缓存位于数据库同级的 `terrain-cache`。
地上地下合成示例：`POST /api/scene-examples` 生成两组共用 WGS84/ENU 锚点的 XYZ 与 PNTS；响应包含位置、点数和相对地面高度。`GET /api/scene-examples/{surface|underground}/{tileset.json|cloud.pnts|source.xyz}` 读取结果。文件保存在 `backend/data/scene-examples`，独立于用户资产。
源码和 SQLite 迁移前快照位于项目 `_backups/`。

## ICP 配准接口

依赖 SciPy 的 `cKDTree` 与 NumPy SVD，安装更新后的 `requirements-dev.txt` 后重启后端。

- `POST /api/registrations`：提交固定资产、待配准资产与参数，返回 202 和任务 ID。
- `GET /api/registrations/{id}`：查询 QUEUED / PROCESSING / COMPLETE / ERROR 状态、进度及结果。
- `GET /api/registrations`：最近 20 条配准任务，包括保存的参数及结果。

示例请求：

```json
{
  "fixed_asset_id": 3,
  "moving_asset_id": 4,
  "voxel_size_m": 0.2,
  "max_distance_m": 1.0,
  "max_iterations": 60,
  "sample_limit": 30000,
  "trim_fraction": 0.8,
  "initial_translation_m": [0, 0, 0],
  "initial_rotation_deg": [0, 0, 0]
}
```

每次从源坐标开始，利用资产持久预览点恢复米制坐标，在共同平移基准下计算以避免大坐标数值问题。
初始位姿先绕待配准采样点重心按 XYZ 顺序旋转，再沿源坐标轴平移。
三层体素和对应距离倍率分别为 4、2、1，`max_iterations` 为每层上限；最终评估采用最细层样本和原始对应距离。
默认对应点中保留最近的 80%，SVD 求刚体旋转和平移并限制旋转行列式为 +1，不估计尺度。
结果 `matrix` 为行主序 4×4：`p_fixed_m = R @ p_moving_source_m + t`，适用于原坐标先换算为米后的点。
初始位姿已包含在结果矩阵中。`before` 指初始位姿之后、ICP 之前；`after` 指 ICP 之后。
RMSE 仅统计阈值内近邻，fitness 为待配准样本命中比例，mean_distance_m 为全部待配准样本的平均最近邻距离。
三项均为采样配准指标，不能替代独立检核；收敛仅表示变换增量达到阈值，不证明正确匹配。
ICP 需要初始位置接近且有足够重叠，长直重复巷道可能产生错误局部最优，不提供自动全局粗配准。

任务与切片共用单工作线程队列，一次只允许一个未完成配准任务，重启将未完成任务标记为 ERROR。
结果存在 SQLite `registrations` 表中；前端应用变换只影响显示，不改写源数据、瓦片或分析指标。
预览可撤销，重新打开页面需从历史记录重新应用；暂不导出变换后的点云文件。

## 巷道点云基本信息

### 默认展示目录

项目根目录的 `point_clouds/` 用于放置当前展示的点云。启动平台时会自动读取该目录，
三维展示和信息面板使用同一份源文件；左侧属性表自动显示源点数、预览点数、主轴跨度和高差。
初次附带的 `demo_straight_tunnel_100m.xyz` 是合成样例，放入实际点云后会优先选择实际文件。
多个点云时可编辑 `point_clouds/config.json` 指定 `filename` 和 `coordinate_unit`（m/cm/mm）。
完整规则见 [point_clouds/README.md](../point_clouds/README.md)。修改后刷新页面或点击「重新加载默认点云」。

`GET /api/point-cloud/default` 返回同一源文件的全量统计和最多 100000 点的预览。
未放置点云时返回 `status: empty`，配置无效或文件损坏时明确报错。
展示时把重心平移至局部原点并换算为米，不代表实际地理定位；统计保留原坐标和完整点数。
结果在后端进程中缓存，文件、单位或配置选中的文件变化时重新计算，不重复写入上传分析历史。

### 手动分析文件

启动前后端后，点击右侧「分析工具 → 点云信息」，选择点云并确认坐标单位，点击「读取基本信息」。
支持 PCD（ASCII/Binary）、LAS/LAZ、PLY（ASCII/Binary）、XYZ、TXT 和 CSV，单文件默认最大 2 GiB，可用 `MINE_MAX_UPLOAD_MIB` 调整。
暂不支持 `binary_compressed` PCD。文本格式前三列为 X/Y/Z，可有 `x,y,z` 表头和 `#` 注释行。

- `POST /api/point-cloud/analyze`：multipart 文件字段 `file` 和单位字段 `coordinate_unit`（`m`、`cm`、`mm`）。
- `GET /api/point-cloud/analyses`：最近 20 次分析结果，保存在 SQLite 的 `point_cloud_analyses` 表中。

结果包含原始记录数、有效点数、无效记录数、文件大小、XYZ 范围、轴向跨度、点云重心、PCA 主轴跨度。
有效点要求 XYZ 均为有限数；文本中无法解析的非空记录也计入无效记录。指标使用完整点集，不抽样、不自动去噪。
PCD/LAS 声明点数与实际记录不一致时拒绝分析。

**主轴跨度不是巷道中心线长度**：算法取所有有效点在 PCA 第一主轴上的投影最大值与最小值之差，
仅供单一直巷参考；弯曲、分叉、离群点和局部扫描都会影响结果。Z 向高差不是巷道净高。
坐标系未自动识别，需使用局部/投影笛卡尔坐标，Z 为竖直方向；经纬度或地心坐标须先转换。
坐标范围保持源单位，长度统一换算为米。

文件仅传到本地 FastAPI 后端，处理后删除临时文件，不上传 ion、不加载三维模型。分析历史在刷新后仍可查看。
第一版同步分析请求，大文件需要等待处理完成。

可用 `backend/examples/straight_tunnel_100m.xyz` 试用：这是人工生成的 168 点、100 米直巷样例，
非实际矿山数据；选择「米」后应得到 100.00 m 主轴跨度、4.00 m Z 向高差。

## 数据集登记示例

在 Swagger 的 `POST /api/datasets` 中提交：

```json
{
  "name": "一号巷道",
  "kind": "point_cloud",
  "tileset_url": "/data/tunnel-01/tileset.json",
  "description": "示例：请填写实际已发布的瓦片地址"
}
```

`kind` 支持 `point_cloud`、`model`、`terrain`、`imagery`。`tileset_url` 可省略；
当前接口仅保存地址，不检查、发布或下载该地址。删除接口只删除数据库登记，不删除源文件。

## 泊松重建

依赖 `open3d==0.19.0`，通过 `requirements.txt` 安装。`POST /api/reconstructions` 接收 `asset_id`、`depth`（5–10）、`voxel_size_m`（0 表示关闭）、`sample_limit`（100–500000）、`normal_neighbors`（10–100）、`density_trim`（0–0.3）、`crop_to_bounds` 与 `max_triangles`（1000–2000000）。返回 202 任务；`GET /api/reconstructions` 查询最近 20 条记录，`GET /api/reconstructions/{id}` 查询状态、百分比、阶段及结果。一次只允许一个重建任务，排入本地处理队列。

原始文件分块读取，按有效记录均匀抽样，不使用前端预览。CPU 子进程估计并统一法线、执行 Open3D Poisson、按密度和包围范围裁剪后简化。原生计算隔离于 API 进程，15 分钟超时终止；重启时将未完成任务标为失败。工作进度与日志保存在 `backend/data/reconstructions/<id>/`。结果生成独立模型资产，包含双精度源坐标米制 PLY、自包含 GLB/3D Tiles、网格统计及源定位快照。模型与任务记录保存在 SQLite；源文件不修改。

结果包含实际计算点数、网格顶点/三角面数、水密检查和结果限制说明。纯平面、直线、重复点或降采样后不足 100 点会明确报错。当前不保留点颜色与纹理，不应用 ICP 场景预览。

## 点云全球定位

点云资产接口返回 `georeference`：优先使用资产配置的 `source_crs`，否则读取 LAS/LAZ 自带投影坐标系（依赖 pyproj）。缺少定义返回 `unlocated`，不猜分带。`PATCH /api/assets/{id}/location` 接收 `{"source_crs":"EPSG:4544","note":"定位依据或待核实说明"}`，持久化定义和备注并返回更新资产；空字符串清除手动定义，恢复文件定义。原始文件及瓦片保持不变。当前通过场地中心的局部仿射变换将投影坐标转为 ECEF，支持跨度 5 km 内米制投影数据，考虑投影收敛角与比例；源 Z 暂作为椭球高，尚未进行高程基准改正。前端全球视图隐藏未定位点云；局部视图可继续浏览。

## 导线控制点解析

`POST /api/control-points/parse` 接收 multipart `file`，返回工作表名及表格行，供前端自动识别点名与坐标列、预览和调整映射。支持 TXT / CSV / TSV / XYZ（UTF-8、GBK、UTF-16）与 XLSX / XLS；Excel 解析依赖 `openpyxl` 和 `xlrd`，包含在 `requirements.txt` 中。只读取文件与缓存公式结果，不执行公式、不保存源文件或建立点云资产。上限为 20 MiB、20 张工作表、每表 10,000 个点及 30 行表头、64 列。场景中的控制点当前为会话数据。

## 验证

```powershell
conda run -n mine-backend python -m unittest discover -s backend\tests -v
```

测试使用临时数据库，覆盖跨应用重启持久化、查询、删除以及无效输入，不写入实际业务数据库。
