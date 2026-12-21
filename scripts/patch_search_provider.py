"""构建期 patch：把移除 ddgs/primp 后的搜索默认后端从 DuckDuckGo 改为 Keenable。

背景：ddgs(DuckDuckGo) 在国内网络下所有引擎均超时/连接被拒，实测不可用；
裁剪版已卸载 primp(ddgs 的 HTTP 客户端)，若仍默认 ddgs，web_search 会报
ModuleNotFoundError。Keenable 提供无需 key 的 /public 端点，国内实测可达且
返回真实结果，且 nanobot 原生支持该 provider（SEARCH_PROVIDER_OPTIONS 中
credential=optional_api_key）。

用法：python scripts/patch_search_provider.py <upstream_root>
幂等：重复运行不重复改；改前核验锚点存在，改后核验无残留 ddgs fallback。
"""
from __future__ import annotations

import sys
from pathlib import Path

WEB_REL = "nanobot/agent/tools/web.py"
CFG_REL = "nanobot/agent/tools/web_config.py"

# 1) 默认 provider：duckduckgo -> keenable
CFG_OLD = 'provider: str = "duckduckgo"'
CFG_NEW = 'provider: str = "keenable"'

# 2) _effective_provider 两处回退值
EFF_OLD_1 = '        if provider == "searxng" and not self._searxng_base():\n            return "duckduckgo"'
EFF_NEW_1 = '        if provider == "searxng" and not self._searxng_base():\n            return "keenable"'
EFF_OLD_2 = '            return provider if self._api_key(provider) else "duckduckgo"'
EFF_NEW_2 = '            return provider if self._api_key(provider) else "keenable"'

# 4) 已有配置里显式写 duckduckgo 时也要规范化(_refresh_config 会覆盖默认值)
EFF_OLD_3 = '        provider = self.config.provider.strip().lower() or "brave"'
EFF_NEW_3 = ('        provider = self.config.provider.strip().lower() or "brave"\n'
             '        if provider == "duckduckgo":  # patched: ddgs/primp removed\n'
             '            provider = "keenable"')

# 3) 所有 fallback 调用与对应 warning 文本
CALL_OLD = "return await self._search_duckduckgo(query, n)"
CALL_NEW = "return await self._search_keenable(query, n)"


def patch_web(web: Path) -> None:
    s = web.read_text(encoding="utf-8")
    if CALL_NEW in s and CALL_OLD not in s:
        print("[patch] web.py already patched, skip")
        return
    for old, new in ((EFF_OLD_1, EFF_NEW_1), (EFF_OLD_2, EFF_NEW_2), (EFF_OLD_3, EFF_NEW_3)):
        if old not in s:
            raise SystemExit(f"[patch] anchor missing in web.py: {old[:50]!r}")
        s = s.replace(old, new)
    n_calls = s.count(CALL_OLD)
    if n_calls == 0:
        raise SystemExit("[patch] no duckduckgo fallback calls found in web.py")
    s = s.replace(CALL_OLD, CALL_NEW)
    # warning 文本同步（措辞，非功能；避免日志误导）
    s = s.replace("falling back to DuckDuckGo", "falling back to Keenable")
    web.write_text(s, encoding="utf-8")
    print(f"[patch] web.py: 3 effective-provider rules + {n_calls} fallback calls -> keenable")


def patch_cfg(cfg: Path) -> None:
    s = cfg.read_text(encoding="utf-8")
    if CFG_NEW in s:
        print("[patch] web_config.py already keenable, skip")
        return
    if CFG_OLD not in s:
        raise SystemExit(f"[patch] anchor missing in web_config.py: {CFG_OLD!r}")
    cfg.write_text(s.replace(CFG_OLD, CFG_NEW), encoding="utf-8")
    print("[patch] web_config.py: default provider duckduckgo -> keenable")


def verify(web: Path, cfg: Path) -> None:
    w = web.read_text(encoding="utf-8")
    c = cfg.read_text(encoding="utf-8")
    if CFG_OLD in c:
        raise SystemExit("[verify] FAILED: web_config.py still defaults to duckduckgo")
    if CALL_OLD in w or 'return "duckduckgo"' in w:
        raise SystemExit("[verify] FAILED: web.py still has duckduckgo fallback")
    if "_search_keenable" not in w:
        raise SystemExit("[verify] FAILED: _search_keenable missing")
    print("[verify] OK: no duckduckgo default/fallback, keenable present")


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: patch_search_provider.py <upstream_root>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])
    web, cfg = root / WEB_REL, root / CFG_REL
    for p in (web, cfg):
        if not p.is_file():
            print(f"[patch] missing: {p}", file=sys.stderr)
            return 1
    patch_web(web)
    patch_cfg(cfg)
    verify(web, cfg)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
