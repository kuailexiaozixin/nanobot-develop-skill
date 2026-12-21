#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""download_installer.py — 从 nightly installer 仓库下载最新安装包。

用途：把 kuailexiaozixin/nanobot-develop-skill 的 Releases 中最新 nightly
     安装包下载到本技能的 installer/ 目录，供分发或离线安装。

用法（Agent 直接运行，无需人工干预）：
    python scripts/download_installer.py                    # 下载最新 nightly
    python scripts/download_installer.py --tag nightly-27   # 指定 tag
    python scripts/download_installer.py --force            # 覆盖已存在文件
    python scripts/download_installer.py --list             # 只列 release 不下载
    python scripts/download_installer.py --auto            # 无人值守幂等同步（见 auto()）

设计要点：
- 输出目录默认取本脚本上级的 installer/（技能内相对定位，可整体搬移）。
- 下载走 GitHub 的 browser_download_url（重定向到 release asset）；
  多源回退镜像：**gh-proxy.com（实测最快，首选）+ GitHub 直连垫底**。
- **分段并行**（本机 2026-12-17 实测：单流跨境经 gh-proxy 起伏极大，
  0.06–0.32 MB/s；把文件按 Range 切段并发拉，聚合约 0.25–0.37 MB/s，
  比单流省 30–70% 墙钟时间）：按 `Accept-Ranges: bytes` 分成 `--jobs` 段
  并发写各自的 `.partN`，全部拉齐后按序拼成 `.part` 再原子改名；
  服务端不支持 Range 时自动退回单流。**失败时**保留已下段落（下次重跑
  从已完成段续，不重头来）。
- 已存在同名文件且 --force 未指定时跳过（幂等，重复运行不重复下载）。
- 校验：下载字节数与 release asset 的 size 不一致即报错（防截断）。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path

OWNER = "kuailexiaozixin"
REPO = "nanobot-develop-skill"
API = f"https://api.github.com/repos/{OWNER}/{REPO}/releases"
# 通道优先级（本机实测）：gh-proxy.com 唯一可用加速通道（2026-12-17 实跑
# 68.7MB = 12.8s；同日 ghfast.top 对同一资产返回 0 字节已失效，仅留作兜底，
# 失败即弃）；GitHub 直连跨境极慢，垫底。
MIRRORS = ("gh-proxy.com", "ghfast.top")
JOBS = 4                       # 分段并发数（实测聚合最优区间，见 docstring）
SEGMENT_MIN = 4 * 1024 * 1024  # 单段最小 4MB，小于整体就不再分段
UA = "nanobot-skill/1.0"


def log(msg: str) -> None:
    print(f"[download_installer] {msg}", flush=True)


def _token() -> str | None:
    """取 GitHub token：环境变量 GH_TOKEN / GITHUB_TOKEN 优先；
    都没有则尝试 `gh auth token`（gh CLI 已登录时免交互拿 token）。
    拿不到返回 None → 请求走匿名（有 60 次/小时的 API 限额）。"""
    for var in ("GH_TOKEN", "GITHUB_TOKEN"):
        val = os.environ.get(var)
        if val:
            return val
    try:
        out = subprocess.run(
            ["gh", "auth", "token"], capture_output=True, text=True, timeout=10, check=False
        )
        if out.returncode == 0 and out.stdout.strip():
            return out.stdout.strip()
    except Exception:  # noqa: BLE001 - 没装 gh 或未登录都属正常，匿名降级
        pass
    return None


_TOKEN_CACHE: str | None = None    # ""=已探测无 token；有值=有 token；None=未探测


def _headers(token: str | None = None) -> dict[str, str]:
    """统一请求头：带 token 时给 Authorization Bearer（API 限流从 60/小时
    提到 5000/小时）；下载资产 URL 不带 token（第三方镜像代理不吃它，
    且 GitHub release 资产本来就公开可下）。"""
    global _TOKEN_CACHE
    if _TOKEN_CACHE is None:
        _TOKEN_CACHE = _token() or ""
    h = {"User-Agent": UA}
    tok = token if token is not None else (_TOKEN_CACHE or None)
    if tok:
        h["Authorization"] = f"Bearer {tok}"
    return h


def _probe(url: str, timeout: int = 30) -> tuple[int, bool]:
    """HEAD（跟重定向）拿 size 与是否支持 Range；失败/无 size 时回退 GET Range 探测。"""
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, method=method, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                size = int(r.headers.get("Content-Length") or 0)
                ranges = "bytes" in r.headers.get("Accept-Ranges", "").lower()
                if size:
                    return size, ranges
        except Exception:
            continue
    return 0, False


def _clean_segments(dest: Path) -> None:
    """清掉 dest 的所有分段/临时残留(降级/失败/换源/成功后调用)。
    用 glob 匹配同名前缀族: <name>.part、<name>.partN、<name>.part.tmp;
    不碰主文件, 也不碰其它资产(前缀锚定 dest.name)。"""
    family = dest.name + ".part"
    for p in dest.parent.glob(family + "*"):
        if p.name == dest.name:
            continue  # 绝不动主文件
        try:
            if p.is_file():
                p.unlink(missing_ok=True)
        except OSError:
            pass


def _clean_all_stale_segments(dest_dir: Path) -> None:
    """启动时无条件清理目录里所有上次遗留的分段(.exe.part/.exe.partN/.part.tmp)。

    断点续传的 .partN 在正常完成/异常路径都会被清，但进程被外部强杀
    (超时 SIGKILL、断电)时 cleanup 代码没机会执行，会残留孤儿段。下次脚本
    任何下载入口先跑本函数自愈，确保不留垃圾；只删含 '.part' 的文件，
    绝不碰主 .exe 或其它资产。"""
    if not dest_dir.is_dir():
        return
    for p in dest_dir.iterdir():
        if p.is_file() and ".part" in p.name:
            try:
                p.unlink(missing_ok=True)
                log(f"清理遗留分段：{p.name}")
            except OSError:
                pass


def _get_single(
    url: str,
    dest: Path,
    timeout: int = 120,
    progress: Callable[[int, int], None] | None = None,
) -> None:
    """单流下载 + 断点续传（分段并行不可用时的降级路径）。

    progress(已下载字节, 总字节) 在每个块后回调; 总字节未知时为 -1。
    已存在的 `.part` 按其已写字节数发 Range 续；服务端回 200 全量时
    丢弃半截从头写。写满后 tmp.replace(dest)。
    """
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    tmp = dest.with_suffix(dest.suffix + ".part")
    existing = tmp.stat().st_size if tmp.exists() else 0
    if existing:
        req.add_header("Range", f"bytes={existing}-")
    with urllib.request.urlopen(req, timeout=timeout) as r, tmp.open("ab" if existing else "wb") as fh:
        total = int(r.headers.get("Content-Length") or -1)
        if r.status == 200 and existing:
            fh.close()
            existing = 0
            fh = tmp.open("wb")
            total = int(r.headers.get("Content-Length") or -1)
        done = existing
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            if progress is not None:
                progress(done, total if total > 0 else -1)
    tmp.replace(dest)


def _fetch_range(url: str, start: int, end: int, timeout: int = 120) -> bytes:
    """取 [start, end] 闭区间字节（服务端必须支持 Range）。"""
    req = urllib.request.Request(
        url, headers={"User-Agent": UA, "Range": f"bytes={start}-{end}"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        if r.status != 206:
            raise OSError(f"服务端未按 Range 返回 206（status={r.status}）")
        return r.read()


def _get(
    url: str,
    dest: Path,
    timeout: int = 120,
    progress: Callable[[int, int], None] | None = None,
) -> None:
    """分段并行下载（本机实测最优）；服务端不支持 Range 时自动降级单流。

    - 先 HEAD 探测 size 与 Accept-Ranges；无 size / 不支持 ranges / 文件
      小于 SEGMENT_MIN 时走单流；
    - 否则切成 `JOBS` 段并发拉，各写 `.part0..partN`；段失败重试一次，
      仍失败抛错（已下段落保留下次续，不重头来）；
    - 全部就位后按序拼成 `.part` 校验字节数、原子改名、清段文件。
    """
    size, ranges = _probe(url, timeout=min(timeout, 30))
    if not size or not ranges or size < SEGMENT_MIN:
        _clean_segments(dest)
        _get_single(url, dest, timeout, progress)
        return
    seg_len = -(-size // JOBS)  # 向上取整
    jobs = -(-size // seg_len)
    parts = [dest.with_suffix(dest.suffix + f".part{i}") for i in range(jobs)]
    bounds = [(i, s, min(s + seg_len - 1, size - 1)) for i, s in enumerate(range(0, size, seg_len))]
    fresh = not any(p.exists() for p in parts)  # 全无段文件=新任务, 有则续下
    if fresh:
        for p in parts:
            p.unlink(missing_ok=True)
    done_bytes = sum(p.stat().st_size for p in parts if p.exists())
    if progress is not None:
        progress(done_bytes, size)

    import concurrent.futures as cf

    tmp = dest.with_suffix(dest.suffix + ".part")

    def _one(i: int, s: int, e: int) -> None:
        p = parts[i]
        want = e - s + 1
        if p.exists() and p.stat().st_size == want:
            return  # 已完成段，续下
        try:
            data = _fetch_range(url, s, e, timeout)
        except Exception:
            data = _fetch_range(url, s, e, timeout)  # 一次重试（抖动常见）
        if len(data) != want:
            raise OSError(f"段 {i} 字节数不符 {len(data)} != {want}")
        p.write_bytes(data)

    try:
        with cf.ThreadPoolExecutor(max_workers=jobs) as ex:
            list(ex.map(lambda t: _one(*t), bounds))
        with tmp.open("wb") as out:
            for p in parts:
                if p.exists():
                    out.write(p.read_bytes())
        if tmp.stat().st_size != size:
            raise OSError(f"拼接后字节数不符 {tmp.stat().st_size} != {size}")
    except Exception:
        # 段阶段失败：download() 会换源重试，跨源续段易错，清掉孤儿 .partN
        _clean_segments(dest)
        raise
    for p in parts:
        p.unlink(missing_ok=True)
    tmp.replace(dest)
    _clean_segments(dest)  # 双保险：成功后不应留下任何 .partN


def _fetch_latest_release() -> dict:
    """取最新一个 release。

    注意：GitHub 的 /releases/latest 只返回「正式版」，本仓库只产
    prerelease(nightly)，调用它会 404。所以这里拉列表按 published_at
    排序取最新——对 prerelease 仓库这是唯一正确做法。
    """
    import json

    with urllib.request.urlopen(
        urllib.request.Request(API, headers=_headers()),
        timeout=30,
    ) as r:
        rels = json.load(r)
    if not rels:
        raise SystemExit("仓库没有任何 release")
    rels.sort(key=lambda x: x.get("published_at") or "", reverse=True)
    return rels[0]


def _fetch_release_by_tag(tag: str) -> dict:
    import json

    with urllib.request.urlopen(
        urllib.request.Request(
            f"{API}/tags/{tag}", headers=_headers()
        ),
        timeout=30,
    ) as r:
        return json.load(r)


def list_releases() -> int:
    import json

    with urllib.request.urlopen(
        urllib.request.Request(API, headers=_headers()),
        timeout=30,
    ) as r:
        rels = json.load(r)
    for rel in rels:
        for a in rel.get("assets", []):
            print(f"{rel['tag_name']}  {a['name']}  {a['size']:>12,} bytes")
    return 0


def download(tag: str | None, dest_dir: Path, force: bool) -> int:
    rel = _fetch_release_by_tag(tag) if tag else _fetch_latest_release()
    tag_name = rel["tag_name"]
    assets = rel.get("assets", [])
    if not assets:
        log(f"release {tag_name} 没有资产")
        return 1

    asset = assets[0]
    name = asset["name"]
    size = asset["size"]
    dest = dest_dir / name

    if dest.exists() and not force:
        if dest.stat().st_size == size:
            log(f"已是最新：{dest}（{size:,} bytes），跳过（--force 强制重下）")
            return 0
        log(f"已存在但大小不一致，重新下载：{dest}")

    log(f"下载 {tag_name}/{name}（{size:,} bytes）...")
    url = asset["browser_download_url"]
    # 多源回退: 镜像(快)优先, 直连垫底; 失败或大小不符就换下一个
    candidates = [f"https://{h}/{url}" for h in MIRRORS] + [url]
    dest.unlink(missing_ok=True)
    dest.with_suffix(dest.suffix + ".part").unlink(missing_ok=True)
    last_err: Exception | None = None
    for cand in candidates:
        host = cand.split("/")[2]
        t0 = time.monotonic()

        def _progress(done: int, total: int, _t0: float = t0) -> None:
            if total > 0:
                pct = done / total * 100
                rate = done / (time.monotonic() - _t0 + 1e-6) / 1e6
                print(f"\r[download_installer] {pct:5.1f}%  {done/1e6:.0f}/{total/1e6:.0f} MB  {rate:.1f} MB/s", end="", flush=True)
            else:
                print(f"\r[download_installer] {done/1e6:.0f} MB ...", end="", flush=True)

        log(f"源: {host}")
        try:
            _get(cand, dest, progress=_progress)
        except (urllib.error.URLError, OSError) as exc:
            last_err = exc
            print()
            log(f"{host} 失败（{exc}），换下一个源")
            _clean_segments(dest)
            continue
        print()
        if dest.stat().st_size == size:
            _clean_segments(dest)
            dt = time.monotonic() - t0
            log(f"完成：{dest}")
            log(f"来源 {host}，{size/1e6:.1f} MB 用时 {dt:.0f}s（{size/1e6/max(dt,1e-6):.1f} MB/s）")
            return 0
        log(f"{host} 大小不符，换下一个源")
        dest.unlink(missing_ok=True)

    log(f"所有源失败（{last_err}）")
    return 1


def _clean_stale(dest_dir: Path, keep: Path) -> None:
    """删掉 installer/ 里非当前资产的旧 .exe（版本升级后资产名会变，
    如 0.5.4 → 0.5.5；只保留 keep 指定的当前件）。"""
    # 先清当前资产的同名分段族（.part/.partN/.part.tmp）——下载中断会遗留编号分段，
    # 不能靠 suffix=='.part' 判断（.part0/.part2 的 suffix 是 '.part0'/'.part2'）。
    _clean_segments(keep)
    for f in dest_dir.iterdir():
        if f.name == keep.name or not f.is_file():
            continue
        if f.suffix == ".exe":
            f.unlink(missing_ok=True)
            log(f"清理旧版本资产：{f.name}")


def auto(dest_dir: Path, tag: str | None = None) -> int:
    """幂等同步 installer/：取最新（或指定 tag）nightly，与本地已下载文件比对。

    - 本地已有同名同大小文件 → 安静返回 0（不重新下载、不刷日志），顺手清旧件；
    - 本地缺失或大小不符 → 调 download() 带断点续传重新拉，成功后清旧件；
    - 网络/API 失败 → 保留旧文件、返回 1（定时任务下次再试，不清理旧件）。
    """
    rel = _fetch_release_by_tag(tag) if tag else _fetch_latest_release()
    name = rel["assets"][0]["name"]
    size = rel["assets"][0]["size"]
    dest = dest_dir / name
    if dest.exists() and dest.stat().st_size == size:
        log(f"已是最新：{rel['tag_name']} {name}（{size:,} bytes），跳过")
        _clean_stale(dest_dir, dest)
        return 0
    log(f"installer/ 需更新到 {rel['tag_name']}（{name}，{size:,} bytes）")
    rc = download(rel["tag_name"], dest_dir, force=True)
    if rc == 0:
        _clean_stale(dest_dir, dest)
    return rc


def main() -> int:
    ap = argparse.ArgumentParser(description="下载 nightly nanobot 安装包")
    ap.add_argument("--tag", help="指定 release tag（默认最新）")
    ap.add_argument("--force", action="store_true", help="覆盖已存在文件")
    ap.add_argument("--list", action="store_true", help="只列 release 不下载")
    ap.add_argument(
        "--auto",
        action="store_true",
        help="无人值守模式：与最新 nightly 一致则安静跳过（退出码 0），有新 tag 才带断点续传下载并更新 installer/；幂等，可安全进定时任务",
    )
    ap.add_argument(
        "--dest",
        default=str(Path(__file__).resolve().parent.parent / "installer"),
        help="下载目录（默认技能内 installer/）",
    )
    a = ap.parse_args()

    # 任何入口(含 --list)先自愈清理上次被强杀遗留的分段残留，确保不残留 .partN。
    # 放在最前，因为中断可能发生在任意阶段，下一次调用无论意图为何都先收拾干净。
    dest_dir = Path(a.dest)
    if a.list:
        _clean_all_stale_segments(dest_dir)
        return list_releases()

    dest_dir.mkdir(parents=True, exist_ok=True)
    _clean_all_stale_segments(dest_dir)
    if a.auto:
        return auto(dest_dir, a.tag)
    return download(a.tag, dest_dir, a.force)


if __name__ == "__main__":
    sys.exit(main())