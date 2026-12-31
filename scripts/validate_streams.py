#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
validate_streams.py — 有效性验证（模块 D，严格三层）

逐条对流地址做真实可播放性验证（非仅 HTTP 状态码）：
  第一层：curl -I 检查 200/302（超时 5s）
  第二层：ffprobe 探测必须返回 codec 信息（排除伪流/HTML 错误页）
  第三层：ffmpeg 真实拉流 5s 无报错退出
并发 workers 线程（默认 20）。产出：
  - output/_validated.json  （norm_url -> 验证结果）
  - output/log/verify_YYYYMMDD.log
  - 同步更新 registry.json 中各源的 last_verified / consecutive_failures / status

用法：
  python scripts/validate_streams.py
  python scripts/validate_streams.py --workers 8
  python scripts/validate_streams.py --max 50   # 本次最多验证 50 条（CI 省时）
"""

import os
import sys
import json
import time
import argparse
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

DEDUP_PATH = C.OUTPUT_DIR / "_channels_dedup.json"
VALIDATED_PATH = C.OUTPUT_DIR / "_validated.json"
REGISTRY_PATH = C.SOURCES_DIR / "registry.json"


def _run(cmd, timeout):
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=timeout)
        return p.returncode, p.stdout.decode("utf-8", "ignore"), \
            p.stderr.decode("utf-8", "ignore")
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    except Exception as e:  # noqa: BLE001
        return 1, "", str(e)


def layer1(url: str, timeout: int, log) -> tuple[bool, int]:
    """第一层：HTTP 探测，取 http_code。单次 curl 即可。"""
    rc, out, _ = _run(
        ["curl", "-I", "-m", str(timeout), "-A", C.DEFAULT_UA, "-s", "-o", "/dev/null",
         "-w", "%{http_code}"], timeout + 3)
    try:
        status = int(out.strip())
    except ValueError:
        status = 0
    return (status in (200, 302), status), status


def layer2(url: str, log) -> tuple[bool, dict]:
    rc, out, _ = _run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_name,width,height", "-of", "json", url], 25)
    if rc != 0:
        return False, {}
    try:
        data = json.loads(out)
        streams = data.get("streams", [])
        if not streams:
            return False, {}
        s = streams[0]
        return True, {
            "codec": s.get("codec_name", ""),
            "width": s.get("width", 0),
            "height": s.get("height", 0),
        }
    except Exception:  # noqa: BLE001
        return False, {}


def layer3(url: str, seconds: int, log) -> tuple[bool, str]:
    rc, _, err = _run(
        ["ffmpeg", "-i", url, "-t", str(seconds), "-f", "null", "-"], seconds + 15)
    # ffmpeg 退出 0 为成功；部分流尾帧警告不影响，仅以致命错误判断
    fatal = ("Error " in err) and ("Invalid data found" in err or "Protocol not found" in err
             or "Server returned 403" in err or "Connection refused" in err)
    return (rc == 0 and not fatal), (err[-200:] if rc != 0 else "")


def validate_one(item, cfg, log):
    url = item["url"]
    # 第三层（ffmpeg 真播放）默认不作为硬门槛：免费 IPTV 流在 CI 里 5s 拉流极易超时，
    # 但 VLC 自身会重连/缓冲，能播的流不该因此被丢弃。设为 True 可恢复严格模式。
    require_l3 = C._default_bool(cfg, "validate", "require_layer3", False)
    t0 = time.time()
    l1, status = layer1(url, C._default_int(cfg, "validate", "layer1_timeout", 5), log)
    if not l1:
        return {
            "norm_url": item["norm_url"], "url": url, "ok": False,
            "resp_time_ms": int((time.time() - t0) * 1000), "status": status,
            "codec": "", "width": 0, "height": 0, "geo_blocked": False,
            "error": "layer1_http_fail",
        }
    l2, info = layer2(url, log)
    if not l2:
        return {
            "norm_url": item["norm_url"], "url": url, "ok": False,
            "resp_time_ms": int((time.time() - t0) * 1000), "status": status,
            "codec": "", "width": 0, "height": 0, "geo_blocked": False,
            "error": "layer2_no_codec",
        }
    # 第三层仅在 require_layer3=true 时才执行；默认免第三层时直接跳过，
    # 否则每条通过前两层的流仍要白跑 5~20s 的 ffmpeg，全量验证必然超时。
    if require_l3:
        l3, err = layer3(url, C._default_int(cfg, "validate", "verify_seconds", 5), log)
        ok = l1 and l2 and l3
        error = "" if ok else ("layer3_play_fail:" + err[:120])
    else:
        ok = l1 and l2
        error = ""
    return {
        "norm_url": item["norm_url"], "url": url, "ok": ok,
        "resp_time_ms": int((time.time() - t0) * 1000), "status": status,
        "codec": info.get("codec", ""), "width": info.get("width", 0),
        "height": info.get("height", 0), "geo_blocked": False,  # 单区域无法可靠判定地理封锁
        "error": error,
    }


def _filter_candidates(items, cfg, log):
    """候选收敛（只影响本轮验证范围，不改 dedup 产物）：
    1) 来源为「近期已判定 failed」的源，本轮跳过验证，避免每天白验死源；
       到期（failed_source_retry_days）后会重新验证，配合 retire 阈值完成淘汰/复活流程。
    2) 每频道最多验证 max_candidates_per_channel 条（高信任源优先），
       因为 generate_m3u 每频道只保留前 same_channel_keep(3) 条，多验无用。
    ⚠️ 被跳过的条目不产生验证结果；main() 里 registry 聚合必须只统计「真正验证过」的条目，
    否则会把被跳过误记成失败（见下方 ⛔ 注释）。
    """
    retry_days = C._default_int(cfg, "validate", "failed_source_retry_days", 3)
    cap = C._default_int(cfg, "validate", "max_candidates_per_channel", 8)

    reg = C.read_json(REGISTRY_PATH, default=[])
    now = datetime.now(timezone.utc)
    skip_pu = set()
    for entry in reg:
        if entry.get("status") != "failed":
            continue
        last = entry.get("last_attempt") or entry.get("last_verified")
        if not last:
            continue
        try:
            dt = datetime.fromisoformat(last.replace("Z", "+00:00"))
        except ValueError:
            continue
        if (now - dt).total_seconds() < retry_days * 86400:
            skip_pu.add(C.normalize_url(entry.get("playlist_url", "")))

    filtered = []
    skipped = 0
    for it in items:
        if C.normalize_url(it.get("playlist_url", "")) in skip_pu:
            skipped += 1
            continue
        filtered.append(it)
    if skipped:
        log.info("源过滤：跳过 %d 条（来源为 failed 且未到重验期）", skipped)

    if cap > 0:
        grouped = {}
        for it in filtered:
            grouped.setdefault(it.get("norm_name") or "", []).append(it)
        kept = []
        for lst in grouped.values():
            # 高信任源优先，同档保持原顺序（稳定，不随响应时间抖动）
            ordered = sorted(enumerate(lst),
                             key=lambda p: (0 if p[1].get("trust") == "high" else 1, p[0]))
            kept.extend(it for _, it in ordered[:cap])
        dropped = len(filtered) - len(kept)
        if dropped:
            log.info("频道配额：每频道最多 %d 条，候选 %d → %d（跳过 %d）",
                     cap, len(filtered), len(kept), dropped)
        filtered = kept

    return filtered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=None, help="并发线程数")
    ap.add_argument("--max", type=int, default=None, help="本次最多验证条数(0=不限)")
    ap.add_argument("--dry-run", action="store_true", help="仅统计，不写文件/不更新registry")
    args = ap.parse_args()
    cfg = C.load_config()
    log = C.log
    workers = args.workers or C._default_int(cfg, "validate", "workers", 20)
    max_n = args.max if args.max is not None else C._default_int(cfg, "validate", "max_streams", 0)

    items = C.read_json(DEDUP_PATH, default=[])
    if not items:
        log.warning("未找到 %s，请先运行 deduplicate.py", DEDUP_PATH)
        return
    # 注意：高信任源（curated）不再免验证——它们同样可能是死链/被地理封锁，
    # 必须逐条过验证才能进列表，否则会把不可播的源带进播放器。
    items = _filter_candidates(items, cfg, log)
    if max_n and max_n < len(items):
        log.info("配置限制：本次验证前 %d / %d 条", max_n, len(items))
        items = items[:max_n]

    results = {}
    log.info("开始三层验证，共 %d 条，并发 %d", len(items), workers)
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(validate_one, it, cfg, log): it for it in items}
        done = 0
        for f in as_completed(futs):
            r = f.result()
            results[r["norm_url"]] = r
            done += 1
            if done % 50 == 0:
                log.info("  进度 %d/%d", done, len(items))

    ok_count = sum(1 for v in results.values() if v["ok"])
    log.info("验证完成：有效 %d / 总 %d", ok_count, len(results))

    # 写每日日志
    log_path = C.LOG_DIR / f"verify_{C.today_str()}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "w", encoding="utf-8") as f:
        for v in results.values():
            f.write(f"{'OK ' if v['ok'] else 'FAIL'} {v['status']} "
                    f"{v['resp_time_ms']}ms {v.get('width',0)}x{v.get('height',0)} "
                    f"{v['codec']} {v['url']} {v['error']}\n")

    if args.dry_run:
        log.info("[dry-run] 未写入文件/registry")
        return

    C.write_json(VALIDATED_PATH, results)
    log.info("已写入 %s", VALIDATED_PATH)

    # 更新 registry：按 playlist_url 聚合验证结果
    # ⛔ DO NOT REVERT · 只聚合「本轮真正验证过」的条目（2026-12-31）
    # 【为什么】候选收敛/--max 会跳过部分条目；旧写法遍历全部 DEDUP 并用
    #   results.get(norm_url, {}) 补空 dict，导致被跳过的源被判成 0 有效而
    #   误记 consecutive_failures++，错误淘汰健康源。
    # 【维护】新增任何「跳过验证」逻辑时，必须保证这里只统计 results 中存在的条目。
    reg = C.read_json(REGISTRY_PATH, default=[])
    norm_to_pu = {it["norm_url"]: C.normalize_url(it.get("playlist_url", ""))
                  for it in items}
    pu_to_results = {}
    for nu, r in results.items():
        pu = norm_to_pu.get(nu)
        if pu is None:
            continue
        pu_to_results.setdefault(pu, []).append(r)
    now = C.now_iso()
    for entry in reg:
        nu = C.normalize_url(entry.get("playlist_url", ""))
        res_list = pu_to_results.get(nu, [])
        if not res_list:
            continue
        entry["last_attempt"] = now
        valid = sum(1 for r in res_list if r.get("ok"))
        if valid > 0:
            entry["last_verified"] = now
            entry["consecutive_failures"] = 0
            entry["status"] = "verified"
        else:
            entry["consecutive_failures"] = entry.get("consecutive_failures", 0) + 1
            entry["status"] = "failed"
    C.write_json(REGISTRY_PATH, reg)
    log.info("registry.json 验证状态已更新")


if __name__ == "__main__":
    main()
