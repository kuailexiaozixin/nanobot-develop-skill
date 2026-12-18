#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""nanobot 技能上游漂移跟踪（复用 xlwings/docker 三线机制）。

三线:
  ① 上游 commit 线 —— manifest.json 各路 pinned_sha vs 远端 ref 最新 commit。
     DRIFT 为提示级（同步即消，跑 sync_upstream.py），--strict 时计为失败。
  ② 结构锚点线 —— manifest 登记的稳定结构断言对照本地快照实测
     （子技能目录齐全、根 SKILL.md 分派行齐全、官方文档关键页存在）。
     STALE 为硬漂移：自研文档/台账与快照不符，必须先修再引用。
  ③ 快照指纹线 —— 逐路本地树与 pinned_sha 对应上游 tree 逐 blob 比对。
     不一致为硬问题（目录被手改/半成品覆盖）。

用法:
    python scripts/track_upstream.py             # 三线全查
    python scripts/track_upstream.py --quick     # 线①只查核心三路（docs / development-guide / test-suite）
    python scripts/track_upstream.py --line 2    # 只跑第②线（锚点）
    python scripts/track_upstream.py --strict    # 线①漂移也计为失败

退出码:
    0 = 全绿（或仅线①提示级漂移且未加 --strict）
    1 = 线②锚点 STALE / 线③指纹不一致 / --strict 下线①有漂移 / 检测本身失败

分工纪律:
    - 同步上游后：必须跑本脚本 → 修 STALE 指出的自研文档 → 重跑至 ②③ 全绿。
    - 引用上游行数/文件数前先跑 --quick 确认锚点未破。
    - 新增稳定结构断言时登记进 manifest 的 structure_checks，否则漂移无人知晓。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

import sync_upstream as sync  # noqa: E402  复用 latest_sha / manifest 读取

CORE_SOURCES = ("nanobot-docs", "nanobot-development-guide", "nanobot-test-suite")


# ---------------------------------------------------------------- 线① commit
def line1_commit(quick: bool) -> tuple[list[str], int]:
    """返回 (漂移报告行列表, 漂移路数)。"""
    manifest = json.loads(sync.MANIFEST.read_text(encoding="utf-8-sig"))
    lines: list[str] = []
    drifted = 0
    for src in manifest["sources"]:
        if quick and src["id"] not in CORE_SOURCES:
            continue
        vid, ref = src["id"], src["ref"]
        head = sync.latest_sha(src["repo"], ref)
        pinned = src.get("pinned_sha", "")
        if head is None:
            lines.append(f"    [{vid}] UNREACHABLE（远端不可达，网络间歇，稍后重试）")
        elif head != pinned:
            drifted += 1
            lines.append(f"    [{vid}] DRIFT {pinned[:7]} → {head[:7]}（跑 sync_upstream.py 同步）")
        else:
            lines.append(f"    [{vid}] OK {head[:7]}")
    return lines, drifted


# ---------------------------------------------------------------- 线② 结构锚点
def line2_structure() -> tuple[list[str], int]:
    """manifest structure_checks 登记的稳定结构断言（exists / dir_contains / filecount）。"""
    manifest = json.loads(sync.MANIFEST.read_text(encoding="utf-8-sig"))
    checks = manifest.get("structure_checks", [])
    lines: list[str] = []
    stale = 0
    for fact in checks:
        fid = fact.get("id", "(无 id)")
        kind = fact.get("kind")
        rel = fact.get("path", "")
        target = SKILL_ROOT / rel
        err = None
        if kind == "exists":
            ok = target.exists()
            if ok != fact.get("value", True):
                err = f"存在性 {ok} ≠ 台账 {fact.get('value')}"
        elif kind == "dir_contains":
            want = set(fact.get("value", []))
            if not target.is_dir():
                err = f"目录缺失 {target.name}"
            else:
                have = {p.name for p in target.iterdir() if p.is_dir()}
                if want - have:
                    err = f"缺失子目录 {sorted(want - have)}"
                if have - want:
                    err = f"多余子目录 {sorted(have - want)}" if err is None else err + f"；多余 {sorted(have - want)}"
        elif kind == "filecount":
            if not target.is_dir():
                err = f"目录缺失 {target.name}"
            else:
                n = sum(1 for _ in target.rglob("*") if _.is_file())
                if n != fact.get("value"):
                    err = f"文件数 {n} ≠ 台账 {fact.get('value')}"
        elif kind == "file_blob_sha":
            if not target.is_file():
                err = "文件缺失"
            else:
                import hashlib
                data = target.read_bytes()
                local = hashlib.sha1(b"blob %d\x00" % len(data) + data).hexdigest()
                if local != fact.get("value"):
                    err = "本地 conftest.py 快照与台账 sha 不符（上游可能已更新，人工核对后更新台账）"
        elif kind == "text_contains":
            if not target.is_file():
                err = "文件缺失"
            else:
                text = target.read_text(encoding="utf-8", errors="replace")
                for needle in fact.get("value", []):
                    if needle not in text:
                        err = f"未找到 `{needle}`"
                        break
        else:
            err = f"未知 kind: {kind}"
        if err is None:
            lines.append(f"    [{fid}] OK")
        else:
            stale += 1
            docs = ", ".join(fact.get("docs", [])) or "（无文档指针）"
            lines.append(f"    [{fid}] STALE {err} → 修: {docs}")
    return lines, stale


# ---------------------------------------------------------------- 线③ 指纹
def line3_fingerprint() -> tuple[list[str], int]:
    """逐路本地树与 pinned_sha 上游 tree 逐 blob 比对（复用 sync.verify_local_tree）。"""
    manifest = json.loads(sync.MANIFEST.read_text(encoding="utf-8-sig"))
    lines: list[str] = []
    bad = 0
    for src in manifest["sources"]:
        vid = src["id"]
        target = SKILL_ROOT / src["local_dir"]
        pinned = src.get("pinned_sha", "")
        if not pinned:
            bad += 1
            lines.append(f"    [{vid}] FAIL 无 pinned_sha（先跑 sync_upstream.py 首同步）")
            continue
        trees = sync.index_tree(src["repo"], pinned)
        if trees is None:
            lines.append(f"    [{vid}] UNREACHABLE（trees 接口不可达/截断，稍后重试）")
            continue
        expected = sync.tree_for_subpath(trees, src.get("subpath", ""))
        if expected is None:
            bad += 1
            lines.append(f"    [{vid}] FAIL subpath 非法或不在 tree 中")
            continue
        mismatch = sync.verify_local_tree(target, expected, src.get("keep", ()))
        if mismatch is None:
            lines.append(f"    [{vid}] OK {pinned[:7]}（{len(expected)} 文件逐 blob 一致）")
        else:
            bad += 1
            lines.append(f"    [{vid}] FAIL {mismatch}")
    return lines, bad


# ---------------------------------------------------------------- main
def main() -> int:
    args = sys.argv[1:]
    quick = "--quick" in args
    strict = "--strict" in args
    only_line = None
    if "--line" in args:
        only_line = args[args.index("--line") + 1]

    hard_fail = 0
    print("== 线① 上游 commit（提示级" + ("，--strict 计失败" if strict else "") + "）==")
    if only_line in (None, "1"):
        l1, drift = line1_commit(quick)
        print("\n".join(l1) or "    （无跟踪路）")
        if drift and strict:
            hard_fail += 1
        if drift:
            print("    -> 提示：上游有更新，同步后需跑线②③复核")
    else:
        print("    （跳过）")

    print("== 线② 结构锚点（硬漂移，STALE 必修）==")
    if only_line in (None, "2"):
        l2, stale = line2_structure()
        print("\n".join(l2) or "    （无登记锚点）")
        hard_fail += stale
        print(f"    -> {stale} 条 STALE" if stale else "    -> 全部一致")
    else:
        print("    （跳过）")

    print("== 线③ 快照指纹（硬）==")
    if only_line in (None, "3"):
        l3, broken = line3_fingerprint()
        print("\n".join(l3))
        hard_fail += broken
    else:
        print("    （跳过）")

    print()
    print("结论: " + ("FAIL（硬漂移，先修再引用）" if hard_fail else "PASS（可安全引用自研文档中的上游断言）"))
    return 1 if hard_fail else 0


if __name__ == "__main__":
    sys.exit(main())
