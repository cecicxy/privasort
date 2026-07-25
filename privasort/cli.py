"""命令行：扫描一个目录，给每个文件分类，可选移动归类。

默认是 dry-run（只打印，不动文件）。确认无误后加 --apply 才真正移动。
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from .classifier import classify_file, ping

CACHE_NAME = ".privasort_cache.json"


def _cache_key(path: Path, model: str) -> str:
    st = path.stat()
    return f"{path}|{st.st_size}|{int(st.st_mtime)}|{model}"


def _load_cache(root: Path) -> dict:
    f = root / CACHE_NAME
    if f.exists():
        try:
            return json.loads(f.read_text("utf-8"))
        except Exception:
            return {}
    return {}


def _save_cache(root: Path, cache: dict) -> None:
    (root / CACHE_NAME).write_text(json.dumps(cache, ensure_ascii=False, indent=2), "utf-8")


def _collect(root: Path, recurse: bool, excludes: set[str] | None = None):
    excludes = excludes or set()
    for p in sorted(root.rglob("*") if recurse else root.iterdir()):
        if not (p.is_file() and not p.name.startswith("~$") and not p.name.startswith(".")):
            continue
        # 路径中任意一段命中排除名 → 跳过该文件及其所在目录
        if any(part in excludes for part in p.relative_to(root).parts[:-1]):
            continue
        yield p


def _dest_for(category: str, base: Path) -> Path:
    safe = category.replace("/", "_")
    return base / safe


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="privasort",
        description="用本地视觉模型给敏感文件分类（内容不出本机）。默认 dry-run。",
    )
    ap.add_argument("directory", help="要整理的目录")
    ap.add_argument("-m", "--model", default="qwen2.5vl:7b", help="Ollama 视觉模型名")
    ap.add_argument("--host", default="http://localhost:11434", help="Ollama 服务地址")
    ap.add_argument("-r", "--recursive", action="store_true", help="递归扫描子目录")
    ap.add_argument("--apply", action="store_true",
                    help="真正移动文件（不加则只打印，即 dry-run）")
    ap.add_argument("--exclude", action="append", default=[],
                    metavar="NAME",
                    help="要跳过的子目录名（可多次指定）。该目录及其下所有文件不参与分类")
    args = ap.parse_args(argv)

    root = Path(args.directory).expanduser().resolve()
    if not root.is_dir():
        print(f"❌ 不是目录：{root}", file=sys.stderr)
        return 2

    excludes = {e.rstrip("/") for e in args.exclude}

    if not ping(args.host):
        print(f"❌ 连不上 Ollama（{args.host}）。请先运行 `ollama serve`。", file=sys.stderr)
        return 3

    if not args.apply:
        print("🔍 DRY-RUN（只打印，不移动文件）。确认无误后加 --apply 真正执行。\n")

    plan: list[tuple[Path, Path]] = []   # (src, dest_dir)
    skip = 0
    cache = _load_cache(root)
    cache_dirty = False
    for src in _collect(root, args.recursive, excludes):
        key = _cache_key(src, args.model)
        if key in cache:                       # 命中缓存：复用上次分类结果，跳过模型调用
            category = cache[key]
            note = ""
            cached = True
        else:
            try:
                category, note = classify_file(src, model=args.model, host=args.host)
            except Exception as e:
                print(f"⚠️  {src.name:40} -> 出错：{e}")
                skip += 1
                continue
            cached = False
            if not note:                       # 只缓存真正跑了模型的结果
                cache[key] = category
                cache_dirty = True
        tag = f"  [{note}]" if note else ("  (缓存)" if cached and not args.apply else "")
        print(f"   {src.name:40} -> {category}{tag}")
        if note:           # 被跳过的（格式不支持等）
            skip += 1
            continue
        dest_dir = _dest_for(category, root)
        plan.append((src, dest_dir))

    if cache_dirty:
        _save_cache(root, cache)

    print(f"\n共 {len(plan)} 个待归类" +
          (f"，{skip} 个跳过" if skip else "") +
          ("。" if args.apply else "。以上为预览，未改动任何文件。"))
    if not args.apply or not plan:
        return 0

    # 真正移动
    moved = 0
    for src, dest_dir in plan:
        dest_dir.mkdir(exist_ok=True)
        target = dest_dir / src.name
        if target.exists():
            # 同名冲突：加 _1 _2 后缀，绝不覆盖
            i = 1
            while True:
                cand = dest_dir / f"{src.stem}_{i}{src.suffix}"
                if not cand.exists():
                    target = cand
                    break
                i += 1
        shutil.move(str(src), str(target))
        moved += 1
    print(f"✅ 已移动 {moved} 个文件到各分类子文件夹。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
