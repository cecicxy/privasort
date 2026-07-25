"""核心分类器：把任意支持格式的文件转成图片（全部本地），再交给本地视觉模型，
只拿回一个类别标签。敏感内容从不离开本机，模型输出受 schema 约束无法泄露。
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from .categories import ALLOWED, schema, system_prompt

# 文件扩展名 → 处理方式
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff", ".tif", ".heic", ".heif"}
PDF_EXTS = {".pdf"}
OFFICE_EXTS = {".docx", ".doc", ".xlsx", ".xls", ".pptx", ".ppt"}
SKIP_EXTS = {".md", ".txt", ".csv", ".json", ".7z", ".zip", ".rar", ".gz", ".bz2", ".mp4", ".mov"}


class ClassifyError(Exception):
    pass


# --------------------------------------------------------------------------- #
# 1. 本地格式转换：文件 → 一张 PNG（首页）
# --------------------------------------------------------------------------- #
def _to_png(path: Path, tmpdir: Path) -> Path | None:
    """把 path 转成一张 PNG（多页文档取首页）。返回 PNG 路径；不支持的返回 None。"""
    ext = path.suffix.lower()

    # 直接是图片：HEIC 等用 sips 归一化成 PNG，其余直接用
    if ext in IMAGE_EXTS:
        if ext in {".heic", ".heif"}:
            out = tmpdir / (path.stem + ".png")
            subprocess.run(["sips", "-s", "format", "png", str(path), "--out", str(out)],
                           capture_output=True, check=False)
            return out if out.exists() else None
        return path  # 原图直接喂给模型

    # PDF：pdftoppm 取第一页
    if ext in PDF_EXTS:
        out_prefix = tmpdir / path.stem
        subprocess.run(["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", "1",
                        str(path), str(out_prefix)], capture_output=True, check=False)
        hits = sorted(tmpdir.glob(f"{path.stem}*.png"))
        return hits[0] if hits else None

    # Office：soffice 先转 PDF，再 pdftoppm 取首页
    if ext in OFFICE_EXTS:
        work = tmpdir / "office"
        work.mkdir(exist_ok=True)
        subprocess.run(["soffice", "--headless", "--convert-to", "pdf",
                        "--outdir", str(work), str(path)],
                       capture_output=True, check=False, timeout=120)
        pdf = work / (path.stem + ".pdf")
        if not pdf.exists():
            return None
        out_prefix = work / path.stem
        subprocess.run(["pdftoppm", "-png", "-r", "150", "-f", "1", "-l", "1",
                        str(pdf), str(out_prefix)], capture_output=True, check=False)
        hits = sorted(work.glob(f"{path.stem}*.png"))
        return hits[0] if hits else None

    return None


# --------------------------------------------------------------------------- #
# 2. 调用本地 Ollama（约束输出 + token 限制）
# --------------------------------------------------------------------------- #
def _call_ollama(image_png: Path, model: str, host: str, timeout: int = 300) -> str:
    with open(image_png, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user",
                      "content": system_prompt(),
                      "images": [b64]}],
        "stream": False,
        "format": schema(),                  # 结构化输出：强制只能产出 schema 允许的内容
        "options": {"temperature": 0.0,
                    "num_predict": 12},      # 截断兜底：最多 12 个新 token
    }).encode()
    req = urllib.request.Request(f"{host}/api/chat", data=payload,
                                headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.load(resp)
    except urllib.error.URLError as e:
        raise ClassifyError(f"无法连接 Ollama（{host}）：{e}") from e
    return data["message"]["content"]


# --------------------------------------------------------------------------- #
# 3. 解析 + 白名单兜底
# --------------------------------------------------------------------------- #
def _parse(raw: str) -> str:
    """从模型返回里取出 category，并强制过白名单。不在白名单 → '其他'。"""
    try:
        obj = json.loads(raw)
        cat = obj.get("category", "")
    except Exception:
        cat = raw.strip().strip('"').strip("“”")
    return cat if cat in ALLOWED else "其他"


# --------------------------------------------------------------------------- #
# 对外主接口
# --------------------------------------------------------------------------- #
def classify_file(path: str | Path, model: str = "qwen2.5vl:7b",
                  host: str = "http://localhost:11434") -> tuple[str, str]:
    """对一个文件分类。

    返回 (category, note)：
      - category：必定是白名单内的类别（拿不准返回 '其他'），从不包含敏感信息。
      - note：人读的备注，例如为什么跳过（格式不支持等）。无备注为空串。
    """
    path = Path(path)
    ext = path.suffix.lower()

    if ext in SKIP_EXTS or path.name.startswith("~$"):
        return "其他", "跳过（临时文件或不适合视觉分类的格式）"

    keep_tmp = tempfile.mkdtemp(prefix="privasort_")
    tmpdir = Path(keep_tmp)
    try:
        png = _to_png(path, tmpdir)
        if png is None:
            return "其他", f"不支持的格式：{ext}"
        if not png.exists():
            return "其他", "转换图片失败"
        raw = _call_ollama(png, model, host)
        return _parse(raw), ""
    finally:
        # 临时图用完即删，原图从不被改动
        shutil.rmtree(tmpdir, ignore_errors=True)


def ping(host: str = "http://localhost:11434") -> bool:
    """检查 Ollama 服务是否在线。"""
    try:
        with urllib.request.urlopen(f"{host}/api/version", timeout=5) as r:
            return r.status == 200
    except Exception:
        return False
