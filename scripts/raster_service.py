#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
GIS投影向导 · 本地栅格投影转换服务
========================================

作用：把一张 GeoTIFF / IMG / 其他 GDAL 能读的影像，按给定的 PROJ 字符串重投影，
      在**原文件旁边**生成一份新影像，原文件不动。

为什么要本地服务：浏览器读不到本地文件路径，也起不了进程。页面（预览面板里以
http://127.0.0.1:<port> 打开）通过 GET 请求把「文件路径 + 投影参数」交给本服务，
本服务用 GDAL 干活，写完就返回摘要，页面只显示轻量结果（不传影像字节）。

环境策略（缺什么装什么，不污染系统 Python）：
  1. 本机已有 OSGeo4W / GDAL 的 python 绑定 → 直接用
  2. 本机有 ArcGIS Pro → 用它的 python（自带 osgeo）
  3. 都没有 → **不自动装**；等用户点「应用投影」并同意后，才在技能目录建私有
             venv 装 rasterio + pyproj（约 193 MB）。启动阶段绝不联网。
  4. 装不上 → 明确报错并给出手动方案，不静默失败

渐进式披露：地图框选 / 矢量定范围 / 矢量转换 / 读影像文件头 全部不需要引擎；
只有「影像转投影」才需要，且由用户显式同意后才下载。

用法：
    python raster_service.py                 # 按需启动，默认监听 127.0.0.1 的自动端口
    python raster_service.py --port 19910
    python raster_service.py --install-only   # 只准备环境，不启动服务

接口（全部 GET，因为预览面板的 CORS 只放行简单请求）：
    GET /ping                           → {"ok":true,"version":..,"engine":..}
    GET /reproject?path=..&proj=..&resampling=..&mode=..
                                        → 立即开始转换，返回 {"ok":true,"job":".."}
    GET /job?id=..                      → 轮询进度 {"state":"running|done|error",..}
    GET /reveal?path=..                 → 在资源管理器里定位结果文件
    GET /shutdown                       → 用完立即退出

页面托管（关键设计，学 jpg-copy-to-folder-py）：
  GET / 直接返回向导页面（assets/index.html 的副本），服务与页面同生共死；
  present_files 传 http://127.0.0.1:<port>/ 即可在预览面板里用。

常驻策略（与按需启动的关键区别）：
  **不要空闲自杀**。服务必须以后台长任务方式启动（run_in_background），脚本一直挂
  前台运行、生命周期归工具层托管——脱离任务管理的进程会在会话结束时被清理，页面
  随即全部 Failed to fetch（这是 jpg-copy-to-folder-py 实测验证过的结论）。
  退出只有两种途径：对话层调 /shutdown，或用户手动停止该后台任务。
"""
from __future__ import annotations

import argparse
import re
import json
import os
import subprocess
import sys
import threading
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

VERSION = "1.1.0"
HERE = os.path.dirname(os.path.abspath(__file__))

def PAGE_PATH():
    """技能自带的向导页面（assets/index.html）。"""
    for c in (os.path.join(HERE, "..", "assets", "index.html"),      # 技能目录结构
              os.path.join(HERE, "assets", "index.html")):
        c = os.path.normpath(c)
        if os.path.exists(c):
            return c
    return None
VENV_DIR = os.path.join(HERE, "_venv")           # 技能私有环境，删掉它即可彻底清理
STATE_FILE = os.path.join(HERE, "_service.json")  # 端口等状态，供对话层/页面发现

IDLE_TIMEOUT = 180        # 秒：无请求自动退出
DONE_GRACE = 60           # 秒：最后一个任务完成后自动退出

# ---------------------------------------------------------------- 环境探测

def _run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:                                        # noqa: BLE001
        return -1, str(e)


def _probe_gdal_python(exe):
    """这个 python 能不能 import gdal/osr，能否做 Warp。返回 (ok, 版本或原因)。"""
    code = ("import sys;from osgeo import gdal,osr;"
            "print(gdal.VersionInfo());"
            "print('warp' if hasattr(gdal,'Warp') else 'nowarp')")
    rc, out = _run([exe, "-c", code], timeout=45)
    if rc != 0:
        return False, out.strip().splitlines()[-1][:160] if out.strip() else "无法运行"
    lines = [l.strip() for l in out.strip().splitlines() if l.strip()]
    if len(lines) >= 2 and lines[-1] == "warp":
        return True, lines[-2]
    return False, "缺少 gdal.Warp"


def find_gdal_python():
    """按优先级找一个能做栅格重投影的 python 解释器。"""
    cands = []

    # 0) 用户显式指定解释器。GDAL_PYTHON=none / off / 0 表示「忽略本机已装的
    #    GIS 软件」，用于在无 GIS 的机器上复现问题、验证按需安装流程。
    #    注意：它**不影响**已经装好的私有 venv——那是本技能自己的产物，
    #    装完就该能用，否则测试时会误判为「装了不起作用」。
    override = os.environ.get("GDAL_PYTHON", "").strip()
    skip_system = override.lower() in ("none", "off", "0")

    # 1) 技能私有 venv（本技能自己装的 rasterio，优先于系统 GIS）
    venv_py = os.path.join(VENV_DIR, "Scripts", "python.exe")
    if os.path.exists(venv_py):
        ok, why = _probe_rasterio_python(venv_py)
        if ok:
            return {"kind": "rasterio", "python": venv_py, "version": why}

    if skip_system:
        return None                          # 不再探测本机 GIS 软件

    if override:
        if os.path.exists(override) and _probe_gdal_python(override)[0]:
            return {"kind": "gdal", "python": override,
                    "version": _probe_gdal_python(override)[1]}
        return None

    # 2) 本进程自己就能用（用户可能已经在 gdal python 里跑）
    if _probe_gdal_python(sys.executable)[0]:
        return {"kind": "gdal", "python": sys.executable,
                "version": _probe_gdal_python(sys.executable)[1]}

    # 3) OSGeo4W / QGIS / conda 里常见的 gdal python
    for exe in (
        r"C:\OSGeo4W\bin\python3.exe",
        r"C:\OSGeo4W\apps\Python312\python.exe",
        r"C:\Program Files\QGIS 3.34.0\bin\python-qgis.bat",
        r"C:\Program Files\QGIS 3.28.0\bin\python-qgis.bat",
    ):
        cands.append(exe)

    # 4) ArcGIS Pro 自带的 python（osgeo 随 Pro 安装）
    for base in (r"C:\Program Files\ArcGIS\Pro\bin\Python\envs",):
        if os.path.isdir(base):
            for name in sorted(os.listdir(base)):
                cands.append(os.path.join(base, name, "python.exe"))

    for exe in cands:
        if not os.path.exists(exe):
            continue
        ok, ver = _probe_gdal_python(exe)
        if ok:
            return {"kind": "gdal", "python": exe, "version": ver}

    return None


def _probe_rasterio_python(exe):
    code = "import rasterio;from rasterio.warp import reproject;print(rasterio.__version__);print('ok')"
    rc, out = _run([exe, "-c", code], timeout=45)
    if rc == 0 and out.strip().endswith("ok"):
        return True, out.strip().splitlines()[0]
    return False, out.strip()[-160:]


# ---------------------------------------------------------------- 引擎状态
# 渐进式披露：服务启动**不再**准备引擎。地图框选、矢量处理、读影像文件头
# 都在浏览器里完成，根本用不到 GDAL；只有「影像转投影」才需要。
# 因此引擎状态机如下，页面据此决定要不要提示用户下载：
#   unknown   —— 还没探测过（刚启动）
#   ready     —— 有可用引擎
#   missing   —— 探测过，本机没有，且私有环境也没装
#   installing—— 正在装（用户已同意）
#   failed    —— 装过但失败
ENGINE = {"state": "unknown", "info": None, "error": None, "msg": ""}
ENGINE_LOCK = threading.Lock()
ENGINE_EST = {"size_mb": 193, "minutes": "2–3"}


def engine_status():
    """给页面看的精简状态。"""
    st = dict(ENGINE)
    st["hint"] = ("影像转换需要在本机安装约 %d MB 的依赖（首次约 %s 分钟），"
                  "装一次即可长期使用。地图框选、矢量转换不受影响。"
                  % (ENGINE_EST["size_mb"], ENGINE_EST["minutes"]))
    return st


def probe_engine():
    """只探测、不安装。用于启动时快速判断。"""
    found = find_gdal_python()
    if found:
        ENGINE.update(state="ready", info=found, error=None, msg="")
        return found
    ENGINE.update(state="missing", info=None, error=None, msg="")
    return None


def ensure_engine(verbose=True, force_install=False):
    """按需准备引擎。force_install=True 时才允许联网安装。

    默认只探测已有引擎；没有就返回 None，由页面弹窗询问用户是否安装。
    """
    with ENGINE_LOCK:
        if ENGINE["state"] == "ready" and ENGINE["info"]:
            return ENGINE["info"]
        found = find_gdal_python()
        if found:
            ENGINE.update(state="ready", info=found, error=None)
            return found
        if not force_install:
            ENGINE.update(state="missing", info=None)
            return None
        ENGINE.update(state="installing", msg="正在下载依赖…")
    if verbose:
        log("本机没有现成的 GDAL，开始准备私有环境（约 %d MB，%s 分钟）…"
            % (ENGINE_EST["size_mb"], ENGINE_EST["minutes"]))
    installer = _ensure_private_venv()
    if installer:
        ENGINE.update(state="ready", info=installer, error=None, msg="")
        return installer
    ENGINE.update(state="failed", info=None,
                  error="依赖安装失败。可改用矢量数据，或安装 QGIS 后再试。")
    raise RuntimeError(
        "没有可用的栅格引擎，自动安装也失败了。\n"
        "可行的替代方案：\n"
        "  1) 装 QGIS（免费，自带 GDAL）后重试；\n"
        "  2) 手动执行:  " + sys.executable + " -m pip install --target \"" +
        os.path.join(VENV_DIR, "Lib", "site-packages") + "\" rasterio pyproj\n"
        "  3) 用 QGIS 的「栅格 → 投影 → 重投影」菜单完成。"
    )


def _ensure_private_venv():
    """在技能目录建 venv 并安装 rasterio+pyproj（带国内镜像回退）。"""
    py = os.path.join(VENV_DIR, "Scripts", "python.exe")
    try:
        if not os.path.exists(py):
            log("创建私有环境: " + VENV_DIR)
            rc, out = _run([sys.executable, "-m", "venv", VENV_DIR], timeout=180)
            if rc != 0:
                log("创建 venv 失败: " + out[-400:])
                return None
        # 已装过就不再联网
        ok, ver = _probe_rasterio_python(py)
        if ok:
            return {"kind": "rasterio", "python": py, "version": ver}

        idxs = [
            None,                                             # 默认源
            "https://pypi.tuna.tsinghua.edu.cn/simple",       # 清华
            "https://mirrors.aliyun.com/pypi/simple",         # 阿里
        ]
        for idx in idxs:
            cmd = [py, "-m", "pip", "install", "--disable-pip-version-check",
                   "--no-input", "rasterio", "pyproj"]
            if idx:
                cmd += ["-i", idx, "--trusted-host", urlparse(idx).hostname]
            log("安装 rasterio + pyproj" + ("（源: %s）" % idx if idx else "") + " …")
            rc, out = _run(cmd, timeout=900)
            ok, ver = _probe_rasterio_python(py)
            if ok:
                return {"kind": "rasterio", "python": py, "version": ver}
            log("该源安装失败，换下一个…" )
        return None
    except Exception:                                              # noqa: BLE001
        log("私有环境准备失败:\n" + traceback.format_exc()[-800:])
        return None


def log(msg):
    print("[raster-service] " + str(msg), flush=True)


# ---------------------------------------------------------------- 转换执行
# 说明：worker 用「独立的 python 子进程」跑，避免主进程被 GDAL 的全局状态污染，
# 也让页面能在转换期间正常轮询进度。

WORKER = r'''
import json, sys, os
import warnings
warnings.filterwarnings("ignore")

spec = json.loads(sys.argv[1])
src, dst = spec["src"], spec["dst"]
proj, resample, nodata = spec["proj"], spec["resampling"], spec.get("nodata")
mode = spec.get("mode", "reproject")        # reproject | warp
compress = spec.get("compress", "LZW")

# ---------------------------------------------------------------------------
# 两条执行路径：有 GDAL 绑定（ArcGIS / QGIS / OSGeo4W）优先走 gdal.Warp；
# 没有则走 rasterio（私有 venv 自动装的，自带 GDAL 动态库）。
# 早前只写了 osgeo 一条路，导致「自动装 rasterio」的机器上转换必然失败，
# 探测显示引擎就绪、实际 import osgeo 报错。改动时务必保持两条都在。
# ---------------------------------------------------------------------------
RESAMPLE_MAP = {
    "nearest": "near", "bilinear": "bilinear", "cubic": "cubic",
    "cubicspline": "cubicspline", "lanczos": "lanczos", "average": "average",
    "mode": "mode",
}


def _warp_with_osgeo():
    from osgeo import gdal, osr
    gdal.UseExceptions()
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    srs = osr.SpatialReference()
    srs.SetFromUserInput(proj)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    rname = RESAMPLE_MAP.get((resample or "bilinear").lower(), "bilinear")
    opts = gdal.WarpOptions(
        format="GTiff", dstSRS=srs, resampleAlg=rname,
        creationOptions=["COMPRESS=%s" % compress, "TILED=YES", "BIGTIFF=IF_SAFER"],
        warpOptions=["NUM_THREADS=ALL_CPUS"],
        srcNodata=nodata, dstNodata=nodata, multithread=True,
    )
    ds = gdal.Warp(dst, src, options=opts)
    if ds is None:
        raise RuntimeError("GDAL 未能生成输出（源影像可能没有坐标系或不支持该投影）")
    w, h, bands = ds.RasterXSize, ds.RasterYSize, ds.RasterCount
    gt = ds.GetGeoTransform()
    ds = None
    return w, h, bands, gt[1], abs(gt[5])


def _warp_with_rasterio():
    """用 rasterio 完成重投影。rasterio 自带 GDAL，pip 装好即可用。"""
    import warnings as _w
    _w.filterwarnings("ignore")
    import rasterio
    from rasterio.warp import calculate_default_transform, reproject as _rj, Resampling
    from rasterio.crs import CRS

    # rasterio 的 Resampling 名字与 GDAL 略有差异，单独映射
    rmap = {
        "nearest": "nearest", "bilinear": "bilinear", "cubic": "cubic",
        "cubicspline": "cubic_spline", "lanczos": "lanczos",
        "average": "average", "mode": "mode",
    }
    rname = rmap.get((resample or "bilinear").lower(), "bilinear")
    rs = getattr(Resampling, rname)

    with rasterio.open(src) as sds:
        if sds.crs is None:
            raise RuntimeError("源影像没有坐标系信息，无法重投影")
        dst_crs = CRS.from_user_input(proj)
        transform, w, h = calculate_default_transform(
            sds.crs, dst_crs, sds.width, sds.height, *sds.bounds)
        px = abs(transform.a)
        py = abs(transform.e)
        bands = sds.count

        profile = sds.profile.copy()
        profile.update(crs=dst_crs, transform=transform, width=w, height=h,
                       driver="GTiff", compress=compress.upper(),
                       BIGTIFF="IF_SAFER")
        # GeoTIFF 分块要求块的宽高都是 16 的倍数，而 calculate_default_transform
        # 给出的宽高常常不满足（会报 "blocks must be multiples of 16"）。
        # 只在输出足够大时才分块，并显式给合法块尺寸；小图保持条带式。
        if w >= 512 and h >= 512:
            profile["tiled"] = True
            profile["blockxsize"] = 256
            profile["blockysize"] = 256
        else:
            profile["tiled"] = False
        if nodata is not None:
            profile["nodata"] = nodata

        with rasterio.open(dst, "w", **profile) as dds:
            for b in range(1, bands + 1):
                _rj(source=rasterio.band(sds, b), destination=rasterio.band(dds, b),
                    src_transform=sds.transform, src_crs=sds.crs,
                    dst_transform=transform, dst_crs=dst_crs,
                    src_nodata=nodata, dst_nodata=nodata,
                    resampling=rs, num_threads=os.cpu_count() or 1)
    return w, h, bands, px, py


try:
    w, h, bands, px, py = _warp_with_osgeo()
    print(json.dumps({"ok": True, "width": w, "height": h, "bands": bands,
                      "px": px, "py": py}))
except ImportError as e:
    # osgeo 不可用 -> 换 rasterio 再试一次（这是「自动装了 rasterio」的机器）
    if "osgeo" in str(e).lower():
        try:
            w, h, bands, px, py = _warp_with_rasterio()
            print(json.dumps({"ok": True, "width": w, "height": h, "bands": bands,
                              "px": px, "py": py}))
        except Exception as e2:
            raw2 = str(e2)
            low2 = raw2.lower()
            if "no such file" in low2 or "not found" in low2:
                msg = "找不到源影像文件，可能已被移动或删除。"
            elif "crs" in low2 or "coordinate" in low2 or "nodata" in low2 and "none" in low2:
                msg = "源影像没有坐标系信息，无法重投影。请先用 QGIS 给影像定义坐标系。"
            elif "proj" in low2:
                msg = "投影参数无法识别。请在上方重新选一次推荐投影后再试。"
            else:
                msg = "转换失败：" + raw2[:300]
            print(json.dumps({"ok": False, "error": msg, "raw": raw2[:400]}))
            sys.exit(1)
    else:
        print(json.dumps({"ok": False, "error": "转换失败：" + str(e)[:300],
                          "raw": str(e)[:400]}))
        sys.exit(1)
except Exception as e:
    raw = str(e)
    low = raw.lower()
    # 把 PROJ / GDAL 的英文报错翻成人话，小白看得懂
    if "unknown projection" in low or "proj_create" in low:
        msg = "投影参数无法识别。请在上方重新选一次推荐投影后再试。"
    elif "no such file" in low or "not found" in low:
        msg = "找不到源影像文件，可能已被移动或删除。"
    elif "not recognise" in low or "not recognized" in low or "projection" in low and "missing" in low:
        msg = "源影像没有坐标系信息，无法重投影。请先用 QGIS 给影像定义坐标系。"
    elif "memory" in low:
        msg = "内存不足，影像过大。请先降低分辨率或分块处理。"
    elif "no module named" in low and "osgeo" in low:
        msg = ("本机缺少 GDAL 绑定，且 rasterio 也不可用。"
               "请安装 QGIS（免费，自带 GDAL）后重试，或联系技术支持下装依赖。")
    else:
        msg = "转换失败：" + raw[:300]
    print(json.dumps({"ok": False, "error": msg, "raw": raw[:400]}))
    sys.exit(1)
'''


def make_dst_path(src, proj_tag, outdir=None, ext=None):
    d = os.path.abspath(outdir) if outdir else os.path.dirname(os.path.abspath(src))
    stem = os.path.splitext(os.path.basename(src))[0]
    ext = ext or os.path.splitext(src)[1] or ".tif"
    out = os.path.join(d, "%s_%s%s" % (stem, proj_tag, ext))
    if os.path.abspath(out) == os.path.abspath(src):
        out = os.path.join(d, "%s_%s_reproj%s" % (stem, proj_tag, ext))
    k = 2
    while os.path.exists(out):                       # 绝不覆盖已有文件
        out = os.path.join(d, "%s_%s_%d%s" % (stem, proj_tag, k, ext))
        k += 1
    return out


class Jobs:
    def __init__(self):
        self.lock = threading.Lock()
        self.items = {}

    def create(self):
        jid = uuid.uuid4().hex[:12]
        with self.lock:
            self.items[jid] = {"id": jid, "state": "running", "t0": time.time(),
                               "log": "", "msg": "正在转换…", "result": None}
        return jid

    def update(self, jid, **kw):
        with self.lock:
            self.items.setdefault(jid, {}).update(kw)

    def get(self, jid):
        with self.lock:
            it = self.items.get(jid)
            if not it:
                return None
            out = dict(it)
            out["elapsed"] = round(time.time() - it.get("t0", time.time()), 1)
            return out


JOBS = Jobs()
LAST_ACTIVE = time.time()
UPLOADS = {}
UPLOCK = threading.Lock()
LAST_DIR = [""]          # 文件选择器上次停留的目录

def _default_start():
    """文件选择器的初始目录：上次用过的 → 桌面 → 文档 → 下载 → 主目录。"""
    for c in (LAST_DIR[0], os.path.join(os.path.expanduser("~"), "Desktop"),
              os.path.join(os.path.expanduser("~"), "桌面"),
              os.path.join(os.path.expanduser("~"), "Documents"),
              os.path.join(os.path.expanduser("~"), "文档"),
              _download_dir()):
        if c and os.path.isdir(c):
            return os.path.abspath(c)
    return os.path.abspath(os.path.expanduser("~"))


def _safe_path(raw):
    """规整用户给的路径；非法抛 ValueError。"""
    if not raw:
        raise ValueError("路径为空")
    p = os.path.abspath(os.path.normpath(os.path.expanduser(str(raw))))
    return p


def _writable(path):
    """该目录能否作为输出位置：可写，且不是盘符根、不是系统目录。
    只做提示（前端置灰），真正的拒绝在 _reproject 里。"""
    try:
        p = os.path.abspath(path)
        if not os.path.isdir(p):
            return False
        if _blocked_outdir(p):
            return False
        if not os.access(p, os.W_OK):
            return False
        return True
    except Exception:                                              # noqa: BLE001
        return False


_SYS_OUTDIRS = ("C:\\Windows", "C:\\Program Files", "C:\\Program Files (x86)",
                "C:\\ProgramData", "/usr", "/etc", "/bin", "/sbin", "/System", "/Library")


def _blocked_outdir(p):
    """禁止把结果写到盘符根或系统目录（误点一下就散在 C:\\ 里，很难找）。"""
    ap = os.path.abspath(p)
    if os.name == "nt":
        if re.match(r"^[A-Za-z]:[\\/]?$", ap):
            return True
    elif ap == "/":
        return True
    low = ap.lower().replace("/", "\\")
    for s in _SYS_OUTDIRS:
        if low == s.lower().replace("/", "\\") or low.startswith(s.lower().replace("/", "\\") + "\\"):
            return True
    return False


def _crumbs(path):
    """面包屑：C:// → G://testws → ...，每级可点。"""
    parts, cur = [], os.path.abspath(path)
    while True:
        head, tail = os.path.split(cur)
        if tail:
            parts.append({"name": tail, "path": cur})
            cur = head
        else:
            if head:
                parts.append({"name": head, "path": head})
            break
    return list(reversed(parts))


def _drives(cur=""):
    """可用盘符（Windows）；非 Windows 返根目录。"""
    out = []
    if os.name == "nt":
        import string
        for ch in string.ascii_uppercase:
            d = ch + ":\\"
            if os.path.exists(d):
                out.append({"name": ch + ":", "path": d, "on": os.path.abspath(cur).upper().startswith(ch + ":")})
    else:
        out.append({"name": "/", "path": "/", "on": cur == "/"})
    return out


def _places():
    """常用位置。"""
    home = os.path.expanduser("~")
    cands = [("桌面", os.path.join(home, "Desktop")), ("桌面", os.path.join(home, "桌面")),
             ("文档", os.path.join(home, "Documents")), ("文档", os.path.join(home, "文档")),
             ("下载", os.path.join(home, "Downloads")), ("下载", os.path.join(home, "下载")),
             ("主目录", home)]
    seen, out = set(), []
    for name, p in cands:
        if os.path.isdir(p) and os.path.abspath(p) not in seen:
            seen.add(os.path.abspath(p))
            out.append({"name": name, "path": os.path.abspath(p)})
    return out


def _download_dir():
    """用户下载目录（用于上传通道的输出落盘）。"""
    import ctypes
    try:
        buf = ctypes.create_unicode_buffer(260)
        # 0x0008 = CSIDL_MYPICTURES? 不对——DOWNLOADS 实际用 SHGetKnownFolderPath，
        # 这里退一步：直接探测常见目录，命中即用
        for c in (os.path.expanduser("~/Downloads"), os.path.expanduser("~/下载"),
                  os.path.join(os.environ.get("USERPROFILE", ""), "Downloads"),
                  os.path.join(os.environ.get("USERPROFILE", ""), "桌面"),
                  os.path.expanduser("~/Desktop")):
            if os.path.isdir(c):
                return c
    except Exception:                                              # noqa: BLE001
        pass
    return os.path.expanduser("~")


def run_job(jid, spec, pyexe):
    global LAST_ACTIVE
    try:
        p = subprocess.run([pyexe, "-c", WORKER, json.dumps(spec)],
                           capture_output=True, text=True, timeout=3600)
        out = (p.stdout or "").strip().splitlines()
        payload = {}
        for line in reversed(out):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                try:
                    payload = json.loads(line)
                    break
                except Exception:                                  # noqa: BLE001
                    continue
        if payload.get("ok"):
            JOBS.update(jid, state="done", msg="完成", result={
                "path": spec["dst"], "name": os.path.basename(spec["dst"]),
                "width": payload["width"], "height": payload["height"],
                "bands": payload["bands"], "px": payload.get("px"),
                "py": payload.get("py"),
            })
        else:
            err = payload.get("error") or "未知错误"
            raw = (payload.get("raw") or "") or ((p.stderr or "")[-400:]) or ((p.stdout or "")[-300:])
            log("job %s 失败 rc=%s err=%s raw=%s" % (jid, p.returncode, str(err)[:120], str(raw)[:200]))
            JOBS.update(jid, state="error", msg=str(err)[:600], raw=str(raw)[:400])
    except subprocess.TimeoutExpired:
        JOBS.update(jid, state="error", msg="转换超时（超过 1 小时），已中止")
    except Exception as e:                                         # noqa: BLE001
        JOBS.update(jid, state="error", msg=str(e)[:400])
    finally:
        LAST_ACTIVE = time.time()


# ---------------------------------------------------------------- HTTP

CORS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "*",
    "Cache-Control": "no-store, max-age=0",
}


class Handler(BaseHTTPRequestHandler):
    server_version = "ProjWizardRaster/" + VERSION
    engine = None

    def log_message(self, *a):                                     # 静默访问日志
        pass

    def _send(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        for k, v in CORS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        for k, v in CORS.items():
            self.send_header(k, v)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_POST(self):
        global LAST_ACTIVE
        LAST_ACTIVE = time.time()
        u = urlparse(self.path)
        route = u.path.rstrip("/") or "/"
        try:
            if route == "/upload":
                self._upload(u)
            elif route == "/save":
                self._save(u)
            else:
                self._send({"ok": False, "error": "未知接口: " + route}, 404)
        except Exception as e:                                     # noqa: BLE001
            self._send({"ok": False, "error": str(e)[:400]}, 500)

    def _save(self, u):
        """页面在浏览器里生成的成品（矢量转换后的 zip）直接写到用户选的目录。
        走这条路的理由：让浏览器下载，Chrome 只肯往「下载」目录放、还会弹保存框，
        用户没法决定放哪儿。字节送到本机服务就绕开浏览器的下载策略了。"""
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        outdir = unquote(q.get("dir", "")).strip()
        raw_name = unquote(q.get("name", "")).strip() or "output.zip"
        name = os.path.basename(raw_name.replace("\\", "/"))
        if not re.match(r'^[^\\/:*?"<>|]{1,120}$', name):
            return self._send({"ok": False, "error": "文件名不合法"}, 400)
        if not outdir:
            return self._send({"ok": False, "error": "没有指定输出目录"}, 400)
        try:
            outdir = _safe_path(outdir)
        except ValueError as e:
            return self._send({"ok": False, "error": str(e)}, 400)
        if not os.path.isdir(outdir):
            return self._send({"ok": False, "error": "输出目录不存在：%s" % outdir}, 400)
        if _blocked_outdir(outdir):
            return self._send({"ok": False, "error": "不能把结果直接写到盘符根或系统目录，请选一个子文件夹"}, 400)
        if not os.access(outdir, os.W_OK):
            return self._send({"ok": False, "error": "这个目录没有写入权限：%s" % outdir}, 403)
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return self._send({"ok": False, "error": "请求体为空"}, 400)
        if length > 1024 ** 3:
            return self._send({"ok": False, "error": "结果超过 1GB，请改用本机 GDAL 转换影像"}, 413)
        data = self.rfile.read(length)
        dst = os.path.join(outdir, name)
        k = 2
        while os.path.exists(dst):                                 # 绝不覆盖已有文件
            root, ext = os.path.splitext(dst)
            dst = "%s_%d%s" % (root, k, ext)
            k += 1
        tmp = dst + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dst)
        self._send({"ok": True, "path": dst, "name": os.path.basename(dst), "bytes": len(data)})

    def _upload(self, u):
        """页面把影像字节直接发上来（浏览器拿不到磁盘路径，只能传内容）。
        服务把字节写到临时文件，记入 session，后续 /reproject 用 sid 引用。"""
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        raw_name = q.get("name", "upload.tif")
        # parse_qs 默认按 UTF-8 解；若调用方（curl 老控制台）发的是 GBK 字节，会现"·æ"乱码。
        # 试试按 latin-1 取字节再按 GBK 解一次，解出来更像正常中文就采用。
        try:
            fixed = raw_name.encode("latin-1").decode("gbk")
            if sum(1 for ch in fixed if '\u4e00' <= ch <= '\u9fff') > sum(1 for ch in raw_name if '\u4e00' <= ch <= '\u9fff'):
                raw_name = fixed
        except Exception:                                              # noqa: BLE001
            pass
        name = os.path.basename(unquote(raw_name).replace("\\", "/"))
        if not re.match(r'^[^\\/:*?"<>|]{1,120}$', name):
            name = "upload.tif"
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return self._send({"ok": False, "error": "请求体为空"}, 400)
        if length > 2 * 1024 ** 3:
            return self._send({"ok": False, "error": "文件超过 2GB，浏览器通道放不下；把文件路径告诉对话里的助手，由本地服务直接转换"}, 413)
        data = self.rfile.read(length)
        sid = uuid.uuid4().hex[:12]
        updir = os.path.join(HERE, "_uploads")
        os.makedirs(updir, exist_ok=True)
        tmppath = os.path.join(updir, sid + "_" + name)
        with open(tmppath, "wb") as f:
            f.write(data)
        with UPLOCK:
            UPLOADS[sid] = {"path": tmppath, "name": name, "t": time.time()}
        self._send({"ok": True, "sid": sid, "name": name, "bytes": len(data)})

    def do_GET(self):
        global LAST_ACTIVE
        LAST_ACTIVE = time.time()
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
        route = u.path.rstrip("/") or "/"
        try:
            if route == "/" or route == "/index.html":
                page = PAGE_PATH()
                if page and os.path.exists(page):
                    body = open(page, "rb").read()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    for k, v in CORS.items():
                        self.send_header(k, v)
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._send({"ok": True, "warning": "页面文件缺失，仅 API 可用", "page": None})
            elif route == "/ping":
                self._send({"ok": True, "version": VERSION,
                            "engine": {k: v for k, v in (self.engine or {}).items() if k != "python"},
                            "raster": engine_status(),
                            "pid": os.getpid()})
            elif route == "/engine":
                # GET /engine              → 查询状态
                # GET /engine?prepare=1    → 用户已同意，开始装（异步，装完轮询状态）
                if q.get("prepare") == "1":
                    if ENGINE["state"] in ("installing",):
                        return self._send({"ok": True, "raster": engine_status()})
                    if ENGINE["state"] == "ready":
                        return self._send({"ok": True, "raster": engine_status()})
                    def _bg():
                        try:
                            ensure_engine(force_install=True)
                        except Exception:                          # noqa: BLE001
                            pass
                    threading.Thread(target=_bg, daemon=True).start()
                    return self._send({"ok": True, "raster": engine_status()})
                if ENGINE["state"] == "unknown":
                    probe_engine()
                self._send({"ok": True, "raster": engine_status()})
            elif route == "/reproject":
                self._reproject(q)
            elif route == "/job":
                it = JOBS.get(q.get("id", ""))
                self._send({"ok": bool(it), "job": it} if it else {"ok": False, "error": "任务不存在"})
            elif route == "/reveal":
                self._reveal(q.get("path", ""))
            elif route == "/raw":
                self._raw(q)
            elif route == "/siblings":
                self._siblings(q)
            elif route == "/browse":
                self._browse(q)
            elif route == "/mkdir":
                self._mkdir(q)
            elif route == "/shutdown":
                self._send({"ok": True})
                threading.Thread(target=lambda: (time.sleep(0.3), os._exit(0)), daemon=True).start()
            else:
                self._send({"ok": False, "error": "未知接口: " + route}, 404)
        except Exception as e:                                     # noqa: BLE001
            self._send({"ok": False, "error": str(e)[:400]}, 500)

    def _raw(self, q):
        """把文件原始字节发回页面（页面内解析用：GeoJSON / SHP 组件 / 影像头）。
        只允许读文件，不允许列目录穿透；限 300MB 防误点巨大影像。"""
        raw = unquote(q.get("path", ""))
        if not raw:
            return self._send({"ok": False, "error": "缺少路径"}, 400)
        try:
            path = _safe_path(raw)
        except ValueError as e:
            return self._send({"ok": False, "error": str(e)}, 400)
        if not os.path.isfile(path):
            return self._send({"ok": False, "error": "文件不存在：%s" % path}, 404)
        size = os.path.getsize(path)
        if size > 300 * 1024 ** 2:
            return self._send({"ok": False, "error": "文件超过 300MB，页面内解析会占用过多内存；请改用「应用投影」由服务直接转换"}, 413)
        with open(path, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        for k, v in CORS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _siblings(self, q):
        """选 .shp 时自动配同名 .prj/.dbf/.shx——避免让用户在目录浏览器里多选。"""
        raw = unquote(q.get("path", ""))
        if not raw:
            return self._send({"ok": False, "error": "缺少路径"}, 400)
        base, ext = os.path.splitext(raw)
        if ext.lower() != ".shp":
            return self._send({"ok": True, "path": raw, "companions": []})
        out = []
        for e in (".shp", ".shx", ".dbf", ".prj", ".cpg"):
            p2 = base + e
            if os.path.exists(p2):
                out.append({"ext": e, "path": p2, "size": os.path.getsize(p2)})
        missing = [e for e in (".dbf", ".prj") if not os.path.exists(base + e)]
        self._send({"ok": True, "path": raw, "base": base, "companions": out, "missing": missing})

    def _browse(self, q):
        """列目录（页面内文件选择器用）。只返回目录 + 指定扩展名的文件，不做缩略图。"""
        raw = unquote(q.get("path", "")).strip()
        only = [e.strip().lower() for e in q.get("ext", "").split(",") if e.strip()]
        if only == ["."]:            # 特殊值：不过滤（"全部"模式）
            only = []
        # 选目录模式：只列目录（输出目录等场景，文件一律不列，免得用户误点）
        dirs_only = q.get("mode", "") == "dir"
        if dirs_only:
            only = None
        if not raw:
            path = _default_start()
        else:
            path = _safe_path(raw)
        if not path or not os.path.isdir(path):
            return self._send({"ok": False, "error": "无法访问该目录：%s" % (raw or "（空）")}, 400)
        dirs, files = [], []
        try:
            with os.scandir(path) as it:
                for e in it:
                    if e.name.startswith(".") or e.name.startswith("$"):
                        continue
                    try:
                        if e.is_dir():
                            dirs.append({"name": e.name, "path": os.path.join(path, e.name),
                                         "writable": _writable(os.path.join(path, e.name))})
                        elif e.is_file():
                            if dirs_only:
                                continue
                            ext = os.path.splitext(e.name)[1].lower()
                            if only and ext not in only:
                                continue
                            st = e.stat()
                            files.append({"name": e.name, "path": os.path.join(path, e.name),
                                          "size": st.st_size, "mtime": int(st.st_mtime), "ext": ext})
                    except (PermissionError, OSError):
                        continue
        except PermissionError:
            return self._send({"ok": False, "error": "没有权限读取：%s" % path}, 403)
        dirs.sort(key=lambda x: x["name"].lower())
        files.sort(key=lambda x: x["name"].lower())
        parent = os.path.dirname(path.rstrip("\\/")) or path
        LAST_DIR[0] = path
        self._send({"ok": True, "path": path, "parent": parent,
                    "crumbs": _crumbs(path), "dirs": dirs[:400], "files": files[:400],
                    "writable": _writable(path),
                    "truncated": len(dirs) > 400 or len(files) > 400,
                    "places": _places(), "drives": _drives(path)})

    def _mkdir(self, q):
        """在指定目录下新建文件夹（输出目录选择器用）。只建一层，已存在就复用。"""
        base = unquote(q.get("path", "")).strip()
        name = unquote(q.get("name", "")).strip()
        if not base or not name:
            return self._send({"ok": False, "error": "缺少目录或名称"}, 400)
        if re.search(r'[\\/:*?"<>|\r\n\t]', name) or name in (".", ".."):
            return self._send({"ok": False, "error": "名称不能包含 \\ / : * ? \" < > | 这些字符"}, 400)
        base = _safe_path(base)
        if not os.path.isdir(base):
            return self._send({"ok": False, "error": "上级目录不存在：%s" % base}, 400)
        target = os.path.join(base, name)
        try:
            os.makedirs(target, exist_ok=True)
        except Exception as e:                                     # noqa: BLE001
            return self._send({"ok": False, "error": "创建失败：%s" % str(e)[:200]}, 500)
        self._send({"ok": True, "path": target})

    def _reproject(self, q):
        src = unquote(q.get("path", ""))
        proj = q.get("proj", "")
        sid = q.get("sid", "")
        if not proj:
            return self._send({"ok": False, "error": "缺少投影参数（请先在上方选一个推荐投影）"}, 400)
        if sid:
            with UPLOCK:
                up = UPLOADS.get(sid)
            if not up:
                return self._send({"ok": False, "error": "上传的影像已过期，请重新选择文件再试"}, 404)
            src = up["path"]
        if not src:
            return self._send({"ok": False, "error": "没有收到影像路径"}, 400)
        if not os.path.exists(src):
            return self._send({"ok": False, "error": "找不到影像文件：%s" % src}, 400)
        ext = os.path.splitext(src)[1].lower()
        if ext not in (".tif", ".tiff", ".img", ".vrt", ".asc", ".jp2", ".png", ".bmp"):
            return self._send({"ok": False, "error": "暂不支持直接转换 %s 格式，请先用 GDAL/QGIS 转成 GeoTIFF" % ext}, 400)

        tag = q.get("tag") or "proj"
        outdir = unquote(q.get("outdir", "")).strip()
        if outdir:
            # 页面选了输出目录：显式指定就优先（盘符根/系统目录仍拒绝）
            try:
                outdir = _safe_path(outdir)
            except ValueError as e:
                return self._send({"ok": False, "error": str(e)}, 400)
            if not os.path.isdir(outdir):
                return self._send({"ok": False, "error": "输出目录不存在：%s" % outdir}, 400)
            if _blocked_outdir(outdir):
                return self._send({"ok": False, "error": "不能把结果直接写到盘符根或系统目录，请选一个子文件夹"}, 400)
            if not os.access(outdir, os.W_OK):
                return self._send({"ok": False, "error": "这个目录没有写入权限：%s" % outdir}, 403)
        # sid 场景：src 在 _uploads 里，输出放用户选的目录，没选就放下载目录
        if sid:
            outdir = outdir or _download_dir()
            os.makedirs(outdir, exist_ok=True)
            stem = os.path.splitext(os.path.basename(src))[0]
            stem = re.sub("^" + sid + "_", "", stem)               # 去掉上传时拼的 sid 前缀
            dst = make_dst_path(os.path.join(outdir, stem + ".tif"), tag)
        else:
            dst = q.get("dst") or make_dst_path(src, tag, outdir)
        spec = {
            "src": src, "dst": dst, "proj": proj,
            "resampling": q.get("resampling", "bilinear"),
            "nodata": None if q.get("nodata", "") in ("", "null") else float(q.get("nodata")),
            "mode": q.get("mode", "warp"),
            "compress": q.get("compress", "LZW"),
        }
        # 引擎按需准备：没有就返回明确状态，让页面弹「是否下载依赖」
        eng = None
        if ENGINE["state"] == "ready":
            eng = ENGINE["info"]
        if not eng:
            return self._send({"ok": False, "need_engine": True,
                               "error": "影像转换需要先准备栅格引擎（约 %d MB）。"
                                        % ENGINE_EST["size_mb"],
                               "raster": engine_status()}, 200)
        jid = JOBS.create()
        JOBS.update(jid, src=src, dst=dst, proj=proj)
        threading.Thread(target=run_job, args=(jid, spec, eng["python"]), daemon=True).start()
        self._send({"ok": True, "job": jid, "dst": dst})

    def _reveal(self, path):
        path = unquote(path or "")
        if not path or not os.path.exists(path):
            return self._send({"ok": False, "error": "文件不存在"}, 400)
        try:
            if os.name == "nt":
                subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-R", path])
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
            self._send({"ok": True})
        except Exception as e:                                     # noqa: BLE001
            self._send({"ok": False, "error": str(e)[:200]})


def pick_port(preferred=None):
    import socket
    if preferred:
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", preferred))
            s.close()
            return preferred
        except OSError:
            s.close()
    s = socket.socket()
    s.bind(("127.0.0.1", 0))                                       # 让系统给空闲端口
    port = s.getsockname()[1]
    s.close()
    return port


def main():
    ap = argparse.ArgumentParser(description="投影向导 · 本地栅格转换服务")
    ap.add_argument("--port", type=int, default=0, help="指定端口（默认自动选择）")
    ap.add_argument("--install-only", action="store_true", help="只准备环境，不启动服务")
    args = ap.parse_args()

    # 关键：启动只做「探测」，绝不联网安装。
    # 页面打开、地图框选、矢量转换都不需要 GDAL，不能让用户为此等几分钟。
    engine = probe_engine()
    if engine:
        log("栅格引擎: %s %s (%s)" % (engine["kind"], engine["version"], engine["python"]))
    else:
        log("未发现现成 GDAL 引擎。影像转换时页面会提示按需安装（约 %d MB）。"
            % ENGINE_EST["size_mb"])
    if args.install_only:
        engine = ensure_engine(force_install=True)
        log("引擎就绪: %s %s" % (engine["kind"], engine["version"]))
        return 0

    Handler.engine = engine
    port = pick_port(args.port or None)
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)

    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"port": port, "pid": os.getpid(), "version": VERSION,
                       "engine": engine["kind"], "started": time.strftime("%Y-%m-%d %H:%M:%S")}, f)
    except Exception:                                              # noqa: BLE001
        pass

    log("就绪: http://127.0.0.1:%d  (pid=%d)" % (port, os.getpid()))

    # 注意：不做空闲退出。常驻（见文件头说明）；退出只靠 /shutdown 或停掉后台任务。
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            os.remove(STATE_FILE)
        except Exception:                                          # noqa: BLE001
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
