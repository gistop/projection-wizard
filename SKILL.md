---
name: map-projection-wizard
display_name: GIS投影向导
display_name_en: Map Projection Wizard
description: 生成一个本地网页，用户框定范围（GeoJSON/SHP/GeoTIFF 影像，或在地图上拖拽矩形）并选变形性质（等积/等角/等距/折衷）后，获得推荐投影的名称与参数，并输出 PROJ 字符串、WKT1（Esri）、WKT2（ISO 19162），两个 WKT 均可一键导出 ArcGIS 可用的 .prj；还能按选定投影直接转换数据并另存为新 Shapefile。底图默认为天地图影像（内置代理，无需自备 key），可选高德与完全离线的经纬网参考模式。内置国标投影条款卡片。触发词：选投影、投影选择、投影推荐、从影像取范围、projection wizard、确定投影参数、投影 PROJ、投影 WKT、WKT2、.prj、EPSG 坐标系设计。
description_zh: 拖框定范围、选变形性质，直接给出推荐投影与参数，输出 PROJ / WKT1 / WKT2 并可一键下载 .prj，也能按该投影直接转换数据；底图默认天地图影像，附国标投影条款卡片。
description_en: Pick the right map projection. Delivers the projection name and parameters, PROJ / WKT1 (Esri) / WKT2 (ISO 19162) strings, one-click .prj export, and reprojects your data into a new Shapefile on demand. TianDiTu imagery basemap included out of the box.
version: 1.2.0
author: gistop
examples_zh:
  - 我要画一张全国人口密度图，帮我选个投影，给出 PROJ 和 WKT2
  - 东经 73–135、北纬 18–54 的范围用哪个投影？要能直接导入 ArcGIS Pro
  - 按 GB/T 45792-2025，1:5 万专题图的底图该用什么投影和参数？
examples_en:
  - Choose a projection for a China-wide population density map and give me the PROJ and WKT2 strings
  - Which projection fits extent 73E-135E, 18N-54N, ready to import into ArcGIS Pro?
  - Per GB/T 45792-2025, what projection and parameters should a 1:50,000 thematic map basemap use?
agent_created: true
---

# Map Projection Wizard（GIS投影向导）

## Overview

生成一个可离线运行的单文件网页（Leaflet；底图默认为天地图影像，另备高德、经纬网参考模式），用户框定范围并选择变形性质后，页面直接给出推荐的投影名称与参数、PROJ 字符串、WKT1（Esri）与 WKT2（ISO 19162），两套 WKT 都能一键复制或导出为 .prj，并给出投影预览。投影推荐逻辑忠实复刻 Projection Wizard (projectionwizard.org) v2.1 的选择规则（基于 Snyder 投影选择指南）。

## When to Use

- 用户需要为某个制图区域选择合适的地图投影（等积/等角/等距/折衷）
- 用户需要为投影确定标准纬线、中央经线等参数
- 用户需要得到可复制使用的 PROJ 字符串或 WKT
- 触发词：选投影、投影选择、投影推荐、projection wizard、确定投影参数

## 使用流程

1. 将 `assets/index.html` 复制到用户指定位置（未指定时复制到当前工作目录，命名为 `projection-wizard.html`）
2. 调用 `present_files` 打开该文件（本地 HTML 直接在预览面板中打开即可运行，全部计算在浏览器本地完成，无需服务器）
3. 告知用户使用方式：
   - **步骤 1（确定范围）**：点"◱ 文件定范围"选文件自动取包围框——支持 GeoJSON（.geojson/.json）、SHP（.zip 打包或 .shp+.prj+.dbf 松散文件）、GeoTIFF/COG（.tif/.tiff，只读文件头标签，不加载像素，几百 MB 影像也是秒级）；或在地图上点"⬚ 地图框选"后拖拽矩形
   - **按钮为什么叫"文件定范围"**：不用"上传"（会联想传到云端）、不用"打开文件"（会被理解成打开图层查看）。它和「地图框选」是并列的两条定范围路径。格式支持只靠系统文件选择器的类型过滤提示，页面上不再加小字说明（用户要求保持简洁）
   - **经纬度输入是渐进披露的**：默认收起，只有需要精确数值时才点"▸ 手动输入经纬度"展开（东界数值小于西界即视为跨 180° 经线）。不要再把它默认摊开——面向 GIS 新手时它是纯噪声
   - **矩形画完还能改**：① 在框**内部按住拖动**＝整体平移（宽高不变，贴到 ±180/±90 会停住）；② 拖四角的小方块句柄＝调整大小（对角不动，最小边 0.02° 防塌陷）；③ 鼠标在框上会变成 move 光标。高德底图下句柄与框位置都走 GCJ-02 纠偏。跨 180° 的范围会被拆成两块显示，此时不提供句柄、也不支持整体拖动
   - **步骤 2（选择变形性质）**：一行 4 个紧凑选项（等积/等角/等距/折衷）+ 当前选项的一句话说明；不适用的选项自动变灰禁用（如世界图禁用等角、区域图禁用折衷）。细化说明收在标题后的圆形问号里（悬停/点击/键盘聚焦都能弹出）
   - 结果区以「**3 推荐投影**」开头（与左栏 1/2 同款 step-head，构成 1→2→3 的流程感），给出推荐投影卡片（含首选标记）、参数表与基于 proj4js 的投影预览。**三种文本格式（PROJ / WKT1（Esri） / WKT2（ISO 19162））是单选标签页**（`.fmt-tabs`/`.fmt-pane`，role=tablist），**默认显示 WKT2**（渐进式披露：主流格式直接给，另两种各留一个 tab 按需切换，**不要改回三块全部摊开**）；每张卡的 tab 状态相互独立（事件里用 `tab.closest(".pc-body")` 限定作用范围）。当前标签的问号与操作按钮在代码块上方一行：复制（三格式都有）、下载 .prj（两个 WKT 有，`downloadText()`，Blob + `<a download>`，纯前端不联网），文件名形如 `Albers_CGCS2000_wkt2.prj`
   - **「应用投影」按钮（小白用户的主要出路）**：在「③ 推荐投影」标题右侧，作用于**当前选中的卡片**（点卡片即选中）。有两条路径：① 范围是用 GeoJSON/SHP 文件定的 → 直接把那份文件按投影转换；② 地图框选或影像定的范围（没有可转换的矢量） → 弹窗让用户选/拖一份 GeoJSON 或 SHP。输出永远是**新生成**的 Shapefile（.shp/.shx/.dbf/.prj/.cpg + 说明.txt，打包成一个 zip，在本机另存），**原文件不动**。文案统一说「生成 / 另存」，不要写「下载」——全程本地计算，文件不经过网络
   - **矢量结果的输出位置（同样不弹系统保存框）**：浏览器对 `<a download>` 只有「放进下载目录」一条路（Chrome 还会弹保存框），所以矢量转换完的 zip 也走**同一个目录选择器**：`applyVectorWithDir()` → `runApply(rec, fc, meta, outdir)` → `POST /save?dir=&name=`（服务端写到 `.part` 再 `os.replace`，同名加序号、盘符根/系统目录拒绝）。写不进时自动退回浏览器下载并在 `#fileInfo` 标红说明原因，**绝不静默丢文件**。结果条 `showVectorResult()` 显示落盘路径 + 「打开所在文件夹」
   - **影像转换的输出位置（选目录 + 记住）**：影像定范围 → 点「应用投影」后**不再直接落到下载目录**，而是先弹同一个页面内目录浏览器（`openPicker("dir")`，`#picker` 的第四种模式）：只在当前文件夹里列子文件夹（文件一律不列，避免误点），顶部有「＋ 新建文件夹」（`GET /mkdir`），标题/确认按钮文案随模式切（`PICKER_MODES[].title/use`，由 `openPicker` 设置）。确认即「保存到这个文件夹」；`/browse` 返回 `writable`（当前目录）与每个子目录的 `writable`，**盘符根与系统目录（C:\Windows、Program Files…）一律置灰不可用**（服务端 `_blocked_outdir()` 也会二次拒绝），落盘前服务端再检查目录存在 + 可写。用户选过一次就存进 `state.outDir`，后续转换直接沿用、不再打断；弹窗里另有「输出位置…」按钮（`#applyOutDir`）可随时改，旁边 `#applyOutHint` 显示当前输出目录。上传通道与路径通道都靠 `/reproject?outdir=` 把目标目录传下去（`make_dst_path(src, tag, outdir)`），同名自动加序号、绝不覆盖
   - **文件选择用页面内目录浏览（不用系统弹窗）**：「文件定范围」、「应用投影→选择影像」、「应用投影→选择文件」（矢量）**三者共用同一个居中浮层**（`#picker`，660×520，窄屏铺满）。浮层里有盘符/常用位置 chips、路径直达、面包屑、文件名/大小/日期，单选 + 双击即用 + Esc 退出。`GET /browse?path=&ext=` 服务端枚举（`ext=.` 表示不过滤，即「全部类型」），`GET /raw?path=` 把字节发回页面供浏览器内解析（限 300MB），`GET /siblings?path=` 对 `.shp` 自动配同名 `.shx/.dbf/.prj/.cpg`——**用户不必多选**。**服务不在时：先弹确认浮层 `askFallback()`**，说明原因（服务未运行）与代价（拿不到路径、影像要整份上传、大影像变慢）并建议先启动服务；用户点「仍用系统对话框」才降级到 `<input type="file">`，点「取消」/Esc/点遮罩则不降级。返回哨兵 `PICKER_FALLBACK` 表示用户已确认降级。**这是「点了应用投影却弹出 Windows 对话框」的真实原因**——不是代码没改，而是服务掉线走到了降级分支。含盘符/常用位置 chips、面包屑、路径直达、大小与日期列；单选、无缩略图（影像缩略图生成慢，且只需选一张）。服务端 `os.scandir` 枚举，**服务直接读磁盘**，大影像不必先上传一遍。系统弹窗在预览面板里既拿不到路径、又被权限策略拦，故默认弃用（仅作降级）。**排查「点了文件定范围却弹系统对话框」按这个顺序**：① `curl :19910/ping` 是否在线（掉线就一定走降级）② 页面是否为服务托管的最新版（`curl -s :19910/ | grep isTrusted`）③ 降级分支里 `$("#fileInput").click()` 是**程序合成**点击，会再次触发 `#btnUpload` 的 onclick，于是 `askFallback` 又弹、再点又降级——`#btnUpload` 开头的 `if (e.isTrusted === false) return;` 就是掐这个回路的，**不要删**
   - **用影像定过的范围，直接一键转换（上传通道，不需要路径）**：影像定范围时 File 字节已在页面内存里，点「应用投影」→ 优先走目录浏览拿路径（服务直接读盘）；拿不到路径时退回 POST `/upload` 字节通道换 sid → GET `/reproject?sid=` 转换 → 结果条显示文件名/尺寸/坐标系。**不再出现「重新选择这张影像」**——旧版那样设计是因为想拿磁盘路径，但浏览器不给、`showOpenFilePicker` 又被预览面板的权限策略拦死；上传通道两头都绕开了
   - **本机转换服务怎么起（照抄 jpg-copy-to-folder-py 的验证结论）**：`python scripts/raster_service.py --port 19910`，**必须以后台长任务方式启动**（脚本一直挂前台、生命周期归工具层托管）。**常驻，不做空闲自杀**——脱离任务管理的进程会在会话结束时被清理，页面上每颗按钮随即 `Failed to fetch`。退出只有两个途径：对话层调 `/shutdown`，或手动停掉后台任务。服务自己托管页面：`GET /` 返回向导页，`present_files` 传 `http://127.0.0.1:19910/` 即可
   - **栅格引擎是「按需准备」的，服务启动时绝不上网**（渐进式披露，改动前先读）：
     - **不需要引擎的**：地图框选、矢量文件定范围、矢量转 Shapefile、读影像文件头取范围——全部在浏览器或纯 Python 里完成。打开页面、正常用这些功能**零等待**，服务启动即就绪
     - **只有「影像转投影」需要引擎**。点这个按钮时页面才查 `GET /engine`：`state=ready` 直接转；否则弹确认浮层（说明约 **193 MB**、**2–3 分钟**、装在哪、可以不装），用户点「下载并继续」才 `GET /engine?prepare=1` 异步安装，页面轮询到 ready 再继续
     - **探测顺序**：① 技能私有 venv 里的 rasterio ② 本进程 python 能 `import osgeo` ③ OSGeo4W / QGIS ④ ArcGIS Pro 自带 python（实测 3.11 可用）。④ 之前依赖 `osgeo`，`_venv` 走 `rasterio`
     - **两条执行路径必须都在**（`WORKER` 里）：有 GDAL 绑定走 `gdal.Warp`；只有 rasterio 走 `rasterio.warp.reproject`。**曾经只写了 osgeo 一条路，导致自动装了 rasterio 的机器上转换必然失败**——探测显示引擎就绪、实际 `import osgeo` 报错。已实测两条路径输出逐像素一致（429×352、像元 29.8679 m、最大差 0.00）
     - **GeoTIFF 分块坑**：rasterio 分支若直接 `tiled=True`，会因 `calculate_default_transform` 算出的宽高不是 16 的倍数而报 `blocks must be multiples of 16`。现在只在 w,h ≥ 512 时分块并显式给 256×256 块尺寸，小图保持条带式
     - **体积与耗时（实测，别再写小数）**：`_venv` 装完约 **193 MB**（不是 50 MB），首次安装 **2–3 分钟**（不是 1 分钟）。删掉 `scripts/_venv` 即可彻底清理，不污染系统 Python
     - **卸载前先删 `scripts/_venv`**（重要）：那是运行时按需装的依赖目录，不随技能包分发，卸载技能时也不会被自动清理，会在磁盘上留下约 193 MB。删技能前先删除该目录即可回收空间
     - **测试用开关**：`GDAL_PYTHON=none` 启动服务可模拟「本机没有任何 GIS 软件」，用于验证按需安装流程；它不影响已装好的 `scripts/_venv
   - **为什么影像不走浏览器**：内联的 geotiff.js 只实现了 deflate/JPEG 解码，**没有 LZW、PackBits**，而 GDAL/ArcGIS 默认导出的 GeoTIFF 大量用 LZW——浏览器方案会在真实数据上大面积失败。栅格交给本机 GDAL 才可靠
   - **为什么输出 Shapefile 而不是 GeoJSON**：GeoJSON 规范（RFC 7946）要求 WGS84，投影后的 GeoJSON 多数软件会认错坐标系；shapefile 靠同名 .prj 自带坐标系，QGIS / ArcGIS 拖进去就是对的。中文属性值走 UTF-8 + .cpg；中文字段名进不了 dbf（限 10 个 ASCII 字符），退成 COL1/COL2…，对照表写在说明.txt 里
   - **为什么两套 WKT 都要**：**WKT2 已是新数据的主流**——2019 年 OGC 政策指令要求新标准一律用 WKT2（并已启动 WKT1 弃用流程）；ArcGIS Pro 3.6+、GDAL/PROJ 3+、QGIS 3.x、PostGIS 的默认输出都是 WKT2。但 WKT1（Esri）尚未消失：ArcMap、shapefile 的 .prj、GeoTools/FME 等存量生态仍靠它。**两套在 Pro 3.6 里都能读**。默认建议用户拿 WKT2；对方用 ArcMap / Pro≤3.5 / 老第三方工具时给 WKT1
   - **例外**：没有 EPSG 方法码的世界伪圆柱投影（Mollweide、Robinson、Eckert IV、Wagner IV/VII、Natural Earth、Winkel Tripel、Patterson、Hammer、Miller、两点等距、横圆柱等积）在 WKT2 里只有方法名字符串，ArcGIS 可能只当自定义投影。这类情况页面会自动在那张卡的 WKT2 问号里加提示，引导用户改用 ESRI WKT1（`PROJECTION["Robinson"]` 等是 Esri 自己的名字，识别最稳）**结果区没有范围摘要块**（制图范围/中心/类型三行已删——范围在地图上一眼可见，类型与变形信息在选项和卡片里都有，再列一遍是重复）
   - 界面上不再有静态说明段落：所有解释都挂在对应标题后的 `?` 提示里（推荐依据、PROJ/WKT 适用软件、参数含义、大地基准怎么选）。新增说明文字时继续用 `data-tip`，不要往界面上铺段落
4. 底图**默认天地图影像**（`state.base = "tdt-img"`），地图右上角按钮直接显示当前底图名，悬停/点击展开竖排下拉，共 7 项：**经纬网 / 卫星（高德）/ 矢量（高德）/ 天地图影像 / 天地图矢量 / ArcGIS 影像（测）/ ArcGIS 街道（测）**，在预览面板里也能正常出图（原理见「技术细节·抗 CSP」）
   - **天地图不需要用户自备 key**：key 在本项目自建的代理服务器上（详见「底图合规要求」），页面只请求代理地址。这是对外分发时天地图能用起来的关键——用户装完技能直接就有底图
   - 天地图影像 = `img` + `cia`（影像 + 注记）两层叠加；天地图矢量 = `vec` + `cva`。矢量/注记层在无内容处返回的是 100~200 字节的空白 PNG，属正常现象
   - 底图瓦片全部加载失败时（例如本机完全离线）自动回退到经纬网参考模式并 toast 提示，不会留一张空白地图
   - **经纬网参考模式完全离线、无任何外部依赖，是唯一对外可放心宣传的模式**；高德与天地图瓦片走各自服务，个人使用与内部演示可用，对外分发/商用请确认其服务条款（详见「底图合规要求」）
5. 页面**没有页脚**：GCJ-02 纠偏说明在地图问号 tip（`EXTENT_TIP`）里，Projection Wizard 署名在「③ 推荐投影」的 tip 里。交付时口头提醒一句即可：底图坐标系是 GCJ-02，页面已自动纠偏，输入框与输出参数始终是 WGS84 真值
6. 用户提到某国/某行业标准（如 GB/T 45792-2025）时：先查 `references/standards-index.md` 有没有卡片；有则按其规则复核页面给出的投影与参数并在回复中说明差异，无则该标准尚未收录，可请用户提供条款或链接后按 `references/standards-schema.md` 建卡

## 底图合规要求（重要）

- 白名单图源（均有审图号/合规授权）：**天地图（默认接入）**、高德、腾讯、百度。高德用公开瓦片接口 `webrd0{1-4}`（矢量）/`webst0{1-4}`（卫星，`style=6` 影像 + `style=8` 透明路网注记）；天地图走自建代理，见下一条
- 默认参考模式：经纬网格 + 赤道/回归线/极圈参考线 + Natural Earth land-110m 陆地轮廓（无国界、无注记的公开自然地理数据）
- 禁止接入 OSM / Mapbox / Google / Bing / ArcGIS Online 等境外图源；中国范围内内容完整，不得裁剪
- **天地图影像 / 矢量（`tdt-img` / `tdt-vec`）经自建代理接入**：key 只放在代理服务器（当前为 `47.116.32.196`，配置在 `/etc/tdt-proxy/tdt-proxy.conf`），浏览器只请求 `http://47.116.32.196/tile/{layer}/{z}/{x}/{y}?t=TOKEN`，**拿不到 key**。代理源码在仓库 `tdt_proxy.py`，部署说明见 `deploy/README.md`（systemd + Nginx + 双层缓存）。
  - 换服务器时，除重新部署代理外，**必须同步改页面里的 `TDT_BASE`**（`assets/index.html` 顶部常量），否则底图整块加载失败
  - 代理地址与令牌写在页面里（`TDT_BASE` / `TDT_TOKEN`）；令牌只是提高门槛，真要防滥用需在 Nginx 层加来源限制
  - **天地图是 WGS84 直出，不要做 GCJ-02 纠偏**——`gcjOn()` 只对高德（`img`/`vec`）返回 true，把 `tdt-*` 加进去会让范围框整体偏移 100–600m
  - 代理目前是 **HTTP**，若页面在 HTTPS 下打开，浏览器会按混合内容拦掉；`applyBasemap()` 里已加提示。正式对外需给代理配证书
  - 构建代理时踩过两个坑（已写入 `deploy/README.md`）：① `LAYER` 参数必须用裸图层名 `img`，写成 `img_w` 天地图不报错、只返回固定的 4769 字节占位图；② **不能带 `User-Agent`**，带了会被判成浏览器端调用、服务器端 key 返回 403/301013
- **另一个例外：ArcGIS 影像 / 街道（`ago-img` / `ago-vec`）**。应「验证坐标系偏移」的需求加入，用来直观对比 **GCJ-02 与 WGS84** 的差异（高德底图纠偏后贴合 WGS84，ArcGIS 直出 WGS84）。界面上这两项带橙色竖线与「测」标签，与正式图源视觉区分。**仅供内部对照测试，不得作为交付/宣传图源**——境外源无国内审图号。若日后被要求移除，删掉 `AGO_URL`/`AGO_OPTS`、`#baseSeg` 里两个 `class="test"` 按钮、`applyBasemap()` 里两个分支即可
- 高德瓦片走公开接口，**适合个人使用与内部演示**；对外分发、商用或公开宣传前请自行确认高德的服务条款——**对外宣传口径只讲经纬网参考模式（完全离线合规），不要把「直连高德瓦片」当卖点**；要正式发布建议改走高德 JS API 授权或天地图正式 key
- 开源自荐时的口径（重要）：GitHub README 里只描述"内置经纬网参考底图（Natural Earth，公开数据）+ 可选接入高德"，并注明使用第三方瓦片需遵守其条款
- 需要更多合规细节时加载 `geo-map-compliance-guard` skill，图源可用性对照可参考 `basemap-viewer`（底图测试台）skill

## 技术细节

- 单文件实现：**Leaflet 1.9.4（渲染）**、proj4js 2.11（投影计算/预览）、shpjs（SHP 解析，按需懒加载）、**geotiff.js 2.1.3（内联，只读 TIFF 头）**
- **弹窗文案随来源切换（踩过的坑）**：`openApplyModal()` 会按 `state.uploadMeta.fmt` 改写说明段落。**不要用 `innerHTML` 整段重写**——那会把里面的 `<b id="applyProj">` 一起冲掉，第二次打开就空引用报错。正确做法是把说明拆成 `#applyLead / <b id="applyProj"> / #applyTail` 三段文本节点，只改 `textContent`
- **栅格服务实现（改动前先读）**：`scripts/raster_service.py` v1.1。接口分两类：**状态/任务查询走 GET**（`/ping` `/job` `/reveal` `/shutdown` `/` 页面），**影像字节走 POST `/upload`**（页面把 File 直接 POST 上去换 sid；实测 POST 从预览面板发完全可行——之前"POST 被 CORS 拦掉"的结论是错的，当时的测试服务自己没实现 do_POST，预检 405 而已；现在 OPTIONS 明确放行）。转换在**独立 python 子进程**里跑（`gdal.Warp`），主进程只管任务与轮询；worker 报错翻成中文、原始报错放 `raw` 字段。上传通道的输出落**用户选的目录**（没选过才退回下载目录 `_download_dir()`）；sid 文件存 `scripts/_uploads/`，**已存在则自动加序号，绝不覆盖**。`/reveal` 用 `explorer /select,` 定位文件
- **应用投影实现（改动前先读）**：`loadVectorFiles(arr)` 把文件解析成 WGS84 FeatureCollection（定范围与应用投影共用，别再复制一份解析逻辑）；`runApply(rec, fc, meta)` 用 `makeForward(rec).fwd` 逐点正算，然后 `groupForShp()` 按几何类型分组（一个 shapefile 只能放一种类型，混合几何会拆成 `名_point/line/polygon/multipoint_投影` 多个图层）。写出部分全是手写：`writeShpLayer()`（含文件头整体 bbox、外环顺时针/洞逆时针、环闭合）、`writeDbf()`（dBASE III，字段按内容定宽，单条记录压在 3900 字节内，字符串按字节截断不切多字节字符）、`makeZip()`（只存储不压缩，UTF-8 文件名标志位 0x0800）。.prj 写 **WKT1（Esri）**——ArcGIS Pro / QGIS / ArcMap 都认，兼容面最宽
- **`.prj` 必须是单行（踩过的坑，含精确边界）**：换行只在「**存成 .prj 文件**」时才致命——Pro 读文件遇到 WKT 内部换行就把整段判成 `Unknown`，报「数据源缺少空间参考信息」。arcpy 实测边界：`.prj` 多行（带缩进/无缩进）→ `Unknown`；单行 → 正常；**单行 + 末尾换行 → 正常**。而把多行 WKT **粘进 Pro 的对话框是认的**（`arcpy.SpatialReference(text=多行)` 识别成功），甚至每 80 字符插入 `\r\n` 也认。所以**复制与下载给的内容必须一致**，否则用户会把复制的多行内容手工存成 .prj 再踩坑——现在 `.act-cp` 与 `.act-dl` 都走 `prjSingleLine()`，界面上展示的代码块仍是多行（只影响可读性）。`prjSingleLine()` 只把换行换成空格、再合并连续空白，**不要写 `\s*[\r\n]+\s*`**（那会把 `PARAMETER["a",\n  1.0]` 压成 `"a",1.0`）。**验证 .prj 不要只看 WKT 文本对不对，要用目标软件的引擎读一遍**
- **验证方法**：把生成的 zip 再喂给 `loadVectorFiles()`（shpjs + proj4 读 .prj 反算回 WGS84），坐标集合应与原始 GeoJSON 逐点一致（实测 1e-6° 内）；这是独立实现之间的回环，比只看结构可靠
- **GeoTIFF 取范围实现（改动前先读）**：`extentFromGeoTIFF()` 只用 `GeoTIFF.fromArrayBuffer()` → `getImage()` 读 IFD 标签，取 `getBoundingBox()` + `getGeoKeys()`，**绝不调 `readRasters()`**（那会读像素，几百 MB 文件就卡死）。取到的是投影坐标下的 bbox，再用 proj4js 反算 WGS84——注意 bbox 在斜轴投影里不是经纬度矩形，所以取**四角 + 四条边中点共 8 点**的经纬度极值。proj4js 的 dist 版**不带 EPSG 定义表**，页面里用 `GT_EPSG_PROJ` 自带映射（WGS84 UTM 326xx/327xx 全带、Web 墨卡托 3857、CGCS2000 3°带 4513~4534 与 6°带 4535~4554、4490/4326/4269）；表里没有的 326xx/327xx 还能按带号规律回推。报错文案**不抛库的英文原文**——损坏/空文件统一说"读取不到文件头"，无地理标签的普通 TIFF 单独提示"没有地理坐标信息"
- **为什么是 Leaflet 而不是 MapLibre（踩过的坑）**：宿主（WorkBuddy 预览面板 / webview）在部分机器上是软件渲染、**没有 WebGL**，`new maplibregl.Map()` 会直接抛 `Failed to initialize WebGL`，整块地图空白，且异常会中断后面的 `bindUI()/renderResults()`，页面变成半死状态。Leaflet 用 `<img>` 拼瓦片、SVG 画矢量，不需要 WebGL，在同样宿主里正常显示（这也是 `basemap-viewer` 底图测试台能在面板里出图的原因）。**不要再换回 MapLibre**，除非确认宿主都开了 WebGL
- **抗 CSP 设计（改动前先读）**：① leaflet.css 已整段内联进 `<style id="leafletCss">`（宿主 `style-src` 回落 `default-src`，只认 `'unsafe-inline'`，外链 CSS 必被拦）；② Natural Earth land-110m 陆地轮廓改为 base36 内联字符串（`window.LAND_ENC`，首点 4+4 字符绝对坐标、其后 3+3 字符增量、精度 0.02°、126 环 / 31KB），由 `decodeLand()` 在本地解码成 GeoJSON，不再 fetch world-atlas，也顺带支持完全离线；③ **瓦片由 Leaflet 以 `<img>` 加载**，走 `img-src`（允许 `https:`）而不是 `connect-src`，所以宿主禁止 fetch 也能出底图。改动这三处时务必保持「不新增外部 fetch / 不新增外链 CSS」
- **整体拖动实现**：`extLayer` 设 `interactive:true`（否则收不到鼠标事件），在 `map.getContainer()` 上注册**捕获阶段** `mousedown`：目标若是 `path.leaflet-interactive` 就 `L.DomEvent.stop()` 掉并 `map.dragging.disable()`。必须用捕获阶段——Leaflet 的地图拖拽是容器冒泡阶段的监听，冒泡阶段拦不及时（地图会先开始平移）。移动端跟踪挂在 `document` 上而不是 path 上，因为 `refreshExtentLayer()` 每帧会重建 path
- **范围句柄实现**：用 `L.marker` + `L.divIcon`（不引 Leaflet.draw，避免又一个外部依赖；也不用默认 marker 图标，因为 leaflet.css 里的 `images/marker-icon.png` 是相对路径、会 404）。拖角时只改对应的两条边，`deriveExtent()` 重算 scale/ratio/cat，`refreshExtentLayer(temp, skipKey)` 里要**跳过正在拖的那个 marker**，否则 `setLatLng` 会和鼠标抢位置
- **陆地数据格式**：`decodeLand()` 返回的是 **FeatureCollection（每个环一个 Polygon）**，不是单个 MultiPolygon——Leaflet 会把 MultiPolygon 画成一条 path，126 个环共用 nonzero 填充规则会互相抵消，出现"海洋被填、陆地被挖空"的错乱效果
- **GCJ-02 纠偏**：高德瓦片是火星坐标，页面数据与输出是 WGS84，两者在中国境内差 100–600m。原则是**只在边界转换**：显示时 `GCJ.toGcj()`（范围框 `extentFC`、上传图层 `uplDisplayData()`），拖拽输入时 `GCJ.fromGcj()`（`llWgs()`）。内部 `state.extent` 与所有输出永远是 WGS84 真值。经纬网与陆地轮廓不做转换（世界尺度误差不可见）
- **零外部依赖：所有库都内联**（Leaflet 147KB + proj4 91KB + shpjs 248KB，成品约 610KB）。原以为 `script-src` 放行 `https:` 就够，实测在用户侧仍会出现 `Uncaught ReferenceError: L is not defined`——外链脚本在面板里并不可靠（网络/缓存/代理任一环节出错就白屏）。现在断网 + `script-src 'self' 'unsafe-inline'` 的环境下也完整可用（瓦片除外，瓦片必须联网）
- **布局（窄面板优先，改动前先读）**：没有页头、也没有页脚（GCJ-02 说明并进地图问号 tip、Projection Wizard 署名并进③的 tip；`#app` 是单行 grid）。底图切换是贴在地图右上角的 `#mapBar`：按钮 `#baseBtn` **直接显示当前底图名**（"天地图影像/天地图矢量/卫星/矢量/经纬网/ArcGIS影像/ArcGIS街道" + 小三角，`#baseBtnText` 由 `applyBasemap()` 里的 `short` 映射同步，**不要换回图标按钮**），`:hover`/`.open`/聚焦展开**竖排下拉** `#baseSeg`，选完 `setBarOpen(false)` 收起——仿百度地图图层切换。下拉动画用 `opacity+translateY` 过渡（`visibility` 单独设 `transition:visibility 0s linear .16s`——收起时延迟隐藏、展开时立即可见；**不要用 `display:none` 切换**，生硬）。**默认底图是天地图影像**（`state.base:"tdt-img"`，需与 HTML 里 `class="on"`、`#baseBtnText` 初值三处同步改，漏一处就会出现按钮文字与画面不一致）。地图上不要放任何静态说明文字/徽标（曾有「区域（大比例尺）」徽标，已删：结果区摘要里有同样信息）。范围框操作说明是 `addExtentHelpControl()` 加的 **Leaflet 自定义 control**（`.extent-help-ctl`，`position:"topleft"` 排在 zoom 后面 = 缩放按钮正下方的圆框问号），内部 `data-tip` 挂 EXTENT_TIP，`L.DomEvent.disableClickPropagation` 防止点击穿透到地图——**不要改回右下角浮层**（会压住 attribution 版权条）。`#mapStatus` 平时 `hidden`，只在瓦片报错时由 `onTileError()` 显示。说明文字一律用 `data-tip` + 圆形问号，`#tip` 用 fixed 定位（不能用 CSS 伪元素——`#results` 是滚动容器，伪元素会被裁掉）。`@media (max-width:1100px)`（WorkBuddy 右栏就落在这里）切成单列 flex：`#mapWrap` 用 `order:-1` + `position:sticky;top:0` 吸顶、`#main` 成为唯一滚动容器。**不要再给 aside/#results 各自设 `overflow-y:auto`**，嵌套滚动正是旧版「第二个区块要靠滚动条才看得到」的根因
- **启动必须容错**：`initMap()` 包在 try/catch 里，缺库只显示常驻提示条 `showBanner()`，**绝不能让地图异常中断 `bindUI()/renderResults()`**
- 改完这三个库的行为`loadScript()` / `ensureShp()` 仍保留，作为"有人删掉内联块"时的 CDN 兜底
- **proj4js 坑位（务必注意）**：proj4 对原始 PROJ 字符串不设 `x_0/y_0` 默认值，Albers/LAEA/Mollweide/LCC 等不加 `+x_0=0 +y_0=0` 会算出 NaN。页面向用户输出的 PROJ 字符串无需带这两项（PROJ/GDAL 默认为 0），但所有内部 proj4 调用（预览 `makeForward`、圆锥有效性 `conicCheck`）都在副本上显式补 0；`proj4(str)` 返回的是 `{forward, inverse}` 对象，`forward([lon, lat])` 输入单位为度
- **投影预览**：优先用 proj4js 正算；proj4 未实现的投影（`natearth`、`wintri`、`hammer`、`eck4` 等）用 `MANUAL_FWD` 里的球面公式自绘，四者已用 PROJ（pyproj）在 217 个采样点上校验，误差 ≤1e-15·R；其余未实现投影（`wag4`/`wag7`/`patterson`/`tcea`/`tpeqd`）显式提示"暂不支持网页预览"，不误导为加载失败
- 投影范围计算、推荐分支、PROJ/WKT 组装的完整规则见 `references/projection-rules.md`——修改推荐逻辑或扩展投影时必读
- WKT1 为 ESRI 方言（与 Projection Wizard 输出一致）；WKT2 由 `buildWKT2()` 按 ISO 19162 手写生成，方法名/参数名/参数码照 EPSG 名称表与 PROJ 的 WKT2 输出（`WKT2_METHOD` 表），**比例因子必须写 `SCALEUNIT["unity",1]`**（写成 ANGLEUNIT 会被 PROJ 当弧度解析，整个 CRS 就错了）；伪圆柱族没有 EPSG 方法码，只给 METHOD 名。已用 pyproj 3.8 校验：31 个推荐组合里 29 个的 WKT2 与对应 PROJ 字符串在 4 个采样点上偏差 <0.5 m（`hammer`/`patterson` 因 PROJ 自身只支持球面 + `+datum` 无法建管线而跳过变换比对，但 WKT2 能正确解析出方法与参数）

## 署名与许可（对外分发必读）

- **推荐逻辑来源**：忠实复刻 Bojan Šavrič / Bernhard Jenny 的 [Projection Wizard](https://projectionwizard.org) v2.1 选择规则（基于 John P. Snyder《Map Projections: A Working Manual》的投影选择指南），原实现以 **CC BY** 发布。**任何对外分发（GitHub、博客、课程）必须在 README 与页面内保留署名**，页面内的署名在「③ 推荐投影」问号 tip（`projectionwizard.org，CC BY；本页为离线重实现`）
- **代码许可**：本仓库代码 MIT；文档与规则卡片 CC BY 4.0（见仓库 `LICENSE` / `NOTICE.md`）
- **第三方数据**：Natural Earth land-110m（公有领域）、Leaflet 1.9.4（BSD-2）、proj4js 2.11（MIT）、shpjs（MIT）、高德瓦片（© 高德）、天地图瓦片（© 天地图，页内已保留 attribution）
- **国标卡片**：只摘录投影相关条款 + 出处指针，不放标准原文 PDF；引用时注明标准号与条款号

## Resources

### assets/index.html
单文件投影选择器网页模板（平铺在 `assets/` 下，不再有 `assets/template/` 子目录——技能包只允许两级）。使用时整体复制到交付位置，不要拆分；如需定制（增删投影、改默认范围、换语言），直接编辑副本。

### references/ 下的标准卡片（扁平结构，重要）
投影相关标准的知识库，**全部平铺在 `references/` 一级**（WorkBuddy 技能包只允许「根目录/二级目录/文件」两级，不能再有 `references/standards/` 这种三级嵌套）：
- `standards-index.md` —— 总表 + 待收录清单 + 冲突裁决顺序
- `standards-schema.md` —— 卡片字段与填写规范
- `standards-_template.md` —— 空白卡模板
- `cn-*.md` —— 已收录标准的规则卡（如 `cn-GBT45792-2025.md`）
**这里放"规则"，不放原文 PDF**：一张卡只摘投影相关条款 + 出处指针（标准号/条款/URL/检索日期）。用户提供标准资料时，按 `standards-schema.md` 建卡并更新 `standards-index.md`。
注意：页面本身只实现几何启发式（Projection Wizard 逻辑）；标准优先级高于它，命中标准时以卡片规则为准，参数（带号、x_0、k、双标准纬线）常需人工改。

### references/projection-rules.md
投影选择规则参考：范围计算公式（scale/ratio）、尺度分类阈值、各变形性质下的推荐分支、PROJ 参数格式、WKT 参数映射表、合规底图要点与抗 CSP 约束。修改推荐引擎或核对规则时加载。
