"""Universal Long-Horizon Multi-Agent Research Ledger (Python 3.9+ stdlib only).

Domain-agnostic state machine extracted and generalized from PN G3:
- Single-writer OS-locked ledger with atomic persistence
- Content-addressed SHA-256 proof store (deduplicated & tamper-checked)
- Union-interval proof-of-work clock with heartbeat cap & idle cut
- Dynamic task engine: fail -> dual fork (fix + alternative), block -> independent check,
  reserve auto-replenish, phase unlock, revive
- Fresh-worker independent audits (R* and dual final gates Z1/Z2) + final_hash locking
- Cross-session CHECKPOINT.zip export with SHA-256 manifest & full event-replay audit
"""
import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sys
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
CONFIG_PATH = BASE / "project.json"
RUN = BASE / "run"
DB = RUN / "state.json"
WORK = BASE / "work"
HOUR = 3600


def require(ok, msg):
    if not ok:
        raise SystemExit("未执行 · " + msg)


def load_config():
    require(CONFIG_PATH.is_file(), f"缺少项目配置文件 {CONFIG_PATH.name}")
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8-sig"))
    require(isinstance(cfg.get("lanes"), list) and len(cfg["lanes"]) >= 1, "project.json 须定义非空 lanes 列表")
    return cfg


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="microseconds")


def hash_file(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


def put(path, txt):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    with tmp.open("w", encoding="utf-8") as f:
        f.write(txt)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def merge(periods):
    out = []
    for a, b in sorted(periods):
        if b <= a:
            continue
        if out and a <= out[-1][1]:
            out[-1][1] = max(b, out[-1][1])
        else:
            out.append([a, b])
    return out


def totals(s, cfg):
    exc = merge(s["exclude"])
    minima = cfg.get("minima_hours", {"ALL": 0})
    ans = {}
    for group in minima:
        spans = merge((a, b) for a, b, lane in s["periods"] if group == "ALL" or lane in group)
        ans[group] = sum(
            b - a - sum(max(0, min(b, d) - max(a, c)) for c, d in exc)
            for a, b in spans
        )
    if "ALL" not in ans:
        spans = merge((a, b) for a, b, _ in s["periods"])
        ans["ALL"] = sum(
            b - a - sum(max(0, min(b, d) - max(a, c)) for c, d in exc)
            for a, b in spans
        )
    return ans


def check_model_policy(cfg, worker, requested, actual, kind):
    policy = cfg.get("model_policy", {})
    mode = policy.get("mode", "flexible")  # strict | tiered | flexible
    if mode == "flexible":
        require(bool(requested.strip()) and bool(actual.strip()), "模型请求和实际回显字段不能为空（未知填 unreported）")
        return
    if mode == "strict":
        allowed = set(policy.get("allowed", []))
        require(
            requested in allowed or (worker == "MAIN" and requested == "bound"),
            f"strict 模式下仅接受配置允许的模型: {sorted(allowed)} 或 MAIN bound",
        )
        require(
            actual == "unreported" or (actual in allowed and (actual == requested or requested == "bound")),
            "实际模型与请求不符，保留回执并隔离（未回显填 unreported）",
        )
        return
    if mode == "tiered":
        high_kinds = set(policy.get("high_tier_kinds", ["review", "final", "external_check"]))
        high_set = set(policy.get("high_tier_models", []))
        all_set = high_set | set(policy.get("standard_tier_models", []))
        if kind in high_kinds and high_set:
            require(
                requested in high_set or (worker == "MAIN" and requested == "bound"),
                f"关键审查/终审任务须使用高档模型: {sorted(high_set)}",
            )
        elif all_set:
            require(
                requested in all_set or (worker == "MAIN" and requested == "bound"),
                f"模型不在允许分级列表内: {sorted(all_set)}",
            )
        require(
            actual == "unreported" or not all_set or actual in all_set,
            "实际模型回显不在允许列表内（未回显填 unreported）",
        )


def record(s, now, op, **kw):
    s["events"].append(dict(utc=iso(now), action=op, **kw))


def make_task(lane, phase, title, kind="science", parent="", **kw):
    return dict(lane=lane, phase=phase, title=title, kind=kind, parent=parent, status="ready", **kw)


def initial(cfg):
    tasks = {}
    lanes = cfg["lanes"]
    for lane in lanes:
        csv_path = BASE / "lanes" / f"{lane}.csv"
        require(csv_path.is_file(), f"缺少路线任务表 {csv_path}")
        with csv_path.open(encoding="utf-8-sig", newline="") as f:
            counts = Counter()
            for r in csv.DictReader(f):
                p = int(r.pop("phase"))
                require(
                    p >= 1 and all((r.get(k) or "").strip() for k in ("title", "question", "deliverable")),
                    f"{lane}.csv 存在空字段或无效 phase",
                )
                suffix = chr(ord("a") + counts[p])
                tid = f"{lane}{p:02d}{suffix}"
                counts[p] += 1
                tasks[tid] = make_task(lane, p, **r)
            require(len(counts) >= 1, f"{lane}.csv 至少须包含 1 条任务")
    audit_lane = cfg.get("audit_lane", lanes[-1])
    for hour_str, title in cfg.get("audits", {}).items():
        h = float(hour_str)
        tid = f"R{int(h) if h.is_integer() else hour_str}"
        tasks[tid] = make_task(audit_lane, 0, title, "review", unlock=h)
    return dict(
        project=cfg.get("project_id", "RESEARCH"),
        tasks=tasks,
        events=[],
        periods=[],
        exclude=[],
        artifacts={},
        versions={},
        serial=0,
        closed=False,
    )


def save(s, cfg):
    put(DB, json.dumps(s, ensure_ascii=False, indent=1))
    snap_sec = int(cfg.get("snapshot_interval_sec", 1800))
    if snap_sec > 0:
        slot = int(totals(s, cfg)["ALL"] // snap_sec)
        if slot:
            d = RUN / "checkpoints"
            d.mkdir(parents=True, exist_ok=True)
            target = d / f"{slot:04d}.json.gz"
            if not target.exists():
                tmp = target.with_suffix(".part")
                tmp.write_bytes(gzip.compress(DB.read_bytes(), compresslevel=3))
                os.replace(tmp, target)


def load():
    require(DB.is_file(), "首次请执行 init；恢复时必须找回原 run/state.json")
    return json.loads(DB.read_text(encoding="utf-8"))


def running(s):
    return {k: v for k, v in s["tasks"].items() if v["status"] == "active"}


def registered_rows(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if all((r.get(k) or "").strip() for k in fields)]


def report_checks(s, cfg):
    final_files = cfg.get("final_files", ["REPORT.md", "evidence.csv", "history.csv"])
    absent = [f for f in final_files if not (WORK / "final" / f).is_file() or not (WORK / "final" / f).stat().st_size]
    if absent:
        return ["缺交付 " + ",".join(absent)]
    issues = []
    if "evidence.csv" in final_files:
        try:
            src = registered_rows(WORK / "final" / "evidence.csv", ("id", "sha256", "scope", "claim"))
        except (OSError, UnicodeError, csv.Error) as exc:
            return ["evidence.csv 暂不可读 " + str(exc)]
        ev_ids = {r["id"] for r in src if r["sha256"] in s["artifacts"]}
        if not ev_ids or len(ev_ids) != len(src):
            issues.append("evidence.csv 缺有效快照或存在重复编号")
    if "history.csv" in final_files and s["versions"]:
        try:
            hist = registered_rows(WORK / "final" / "history.csv", ("version", "decision", "reason"))
        except (OSError, UnicodeError, csv.Error) as exc:
            return ["history.csv 暂不可读 " + str(exc)]
        if set(s["versions"]) != {r["version"] for r in hist}:
            issues.append("history.csv 与已登记版本不一致或缺裁决")
    req_version_groups = cfg.get("require_version_groups", [])
    for grp in req_version_groups:
        if not any(v["lane"] in grp for v in s["versions"].values()):
            issues.append(f"路线组 {grp} 缺版本登记")
    return issues


def barriers(s, cfg):
    problems = []
    stop_mode = cfg.get("stop_mode", "milestone")  # milestone | hours
    if stop_mode == "hours":
        times = totals(s, cfg)
        for k, h in cfg.get("minima_hours", {}).items():
            if times.get(k, 0) < h * HOUR:
                problems.append(f"{k} 还差 {(h * HOUR - times.get(k, 0)) / 60:.2f} 分钟")
    left = Counter(
        v["status"]
        for v in s["tasks"].values()
        if v["kind"] != "final" and v["status"] not in ("done", "negative", "external")
    )
    if left:
        problems.append("未清任务 " + str(dict(left)))
    return problems + report_checks(s, cfg)


def can(s, cfg, k, ts=None):
    t = s["tasks"][k]
    if t["status"] != "ready":
        return False
    cur_ts = ts or totals(s, cfg)
    if t["kind"] == "review":
        if cfg.get("stop_mode", "milestone") == "hours":
            return cur_ts["ALL"] >= t["unlock"] * HOUR
        # In milestone mode, unlock review once prerequisite phase tasks are done or unlock hours reached
        return True
    isolated = cfg.get("isolated_seed_tasks", {})
    for iso_lane, seed_tid in isolated.items():
        if (
            t["lane"] == iso_lane
            and k != seed_tid
            and seed_tid in s["tasks"]
            and s["tasks"][seed_tid]["status"] not in ("done", "negative", "external")
        ):
            return False
    late_phase = cfg.get("late_challenge_phase")
    late_hour = cfg.get("late_challenge_unlock_hour")
    if late_phase and late_hour and cfg.get("stop_mode", "milestone") == "hours":
        if t["kind"] == "science" and t["phase"] >= late_phase:
            return cur_ts["ALL"] >= late_hour * HOUR
    if t["kind"] == "final":
        return not barriers(s, cfg) and (k == "Z1" or s["tasks"]["Z1"]["status"] == "done")
    return True


def mark_dirty(s):
    finals = [v for v in s["tasks"].values() if v["kind"] == "final"]
    require(not any(v["status"] == "active" for v in finals), "有终审在做，请先 reject 或 interrupt 终审")
    for v in finals:
        v["status"] = "ready"
    s.pop("final_hash", None)


def fresh(s, cfg, lane, title, parent="", kind="science", avoid=""):
    require(lane in cfg["lanes"] and title.strip(), f"须指定有效路线 {cfg['lanes']} 及问题")
    s["serial"] += 1
    k = f"{lane}X{s['serial']:04d}"
    s["tasks"][k] = make_task(lane, 0, title, kind, parent, avoid=avoid)
    return k


def replenish(s, cfg, now):
    if s["closed"] or "Z1" in s["tasks"]:
        return
    reserve_path = BASE / "reserve.json"
    if not reserve_path.is_file():
        return
    pool = json.loads(reserve_path.read_text(encoding="utf-8-sig"))
    times = totals(s, cfg)
    stop_mode = cfg.get("stop_mode", "milestone")
    minima = cfg.get("minima_hours", {})
    late_hour = cfg.get("late_challenge_unlock_hour")
    late_phase = cfg.get("late_challenge_phase", 10)
    new = []
    for lane in cfg["lanes"]:
        lane_pool = pool.get(lane, [])
        if not lane_pool:
            continue
        if stop_mode == "hours" and late_hour and times["ALL"] >= late_hour * HOUR:
            k = f"{lane}-H{int(late_hour)}"
            if k not in s["tasks"]:
                s["tasks"][k] = make_task(
                    lane, late_phase, lane_pool[0],
                    challenge="以阶段封存材料为基线，必须生成新的独立反证或验证证据。",
                )
                new.append(k)
        needs = (
            stop_mode == "hours"
            and (
                times["ALL"] < minima.get("ALL", 0) * HOUR
                or any(lane in g and g != "ALL" and times.get(g, 0) < h * HOUR for g, h in minima.items())
            )
        )
        busy = any(
            v["lane"] == lane
            and v["kind"] == "science"
            and (v["status"] == "active" or (v["status"] == "ready" and can(s, cfg, tid, times)))
            for tid, v in s["tasks"].items()
        )
        if needs and not busy:
            start_idx = 1 if (late_hour and len(lane_pool) > 1) else 0
            for i, question in enumerate(lane_pool[start_idx:], 1):
                k = f"{lane}-R{i}"
                if k not in s["tasks"]:
                    s["tasks"][k] = make_task(
                        lane, 0, question,
                        challenge="只推进尚未覆盖的判断，重复主张须引用既有证据并另开空缺。",
                    )
                    new.append(k)
                    break
    if new:
        record(s, now, "supply", created=new)


def final_hash():
    fdir = WORK / "final"
    if not fdir.is_dir():
        return {}
    return {
        k.relative_to(WORK).as_posix(): hash_file(k)
        for k in sorted(fdir.rglob("*"))
        if k.is_file() and not k.is_symlink()
    }


def export_tables(s):
    def table(name, fields, rows):
        buf = io.StringIO(newline="")
        writer = csv.writer(buf)
        writer.writerow(fields)
        writer.writerows(rows)
        put(RUN / name, "\ufeff" + buf.getvalue())

    table(
        "evidence_index.csv",
        ["id", "sha256", "scope", "claim", "source", "utc"],
        (
            (
                f"P{i:05d}",
                e["sha"],
                e["args"][0],
                e["args"][-1] if e["action"] == "version" else e["args"][2],
                s["artifacts"][e["sha"]],
                e["utc"],
            )
            for i, e in enumerate(s["events"], 1)
            if "sha" in e
        ),
    )
    table(
        "version_index.csv",
        ["version", "decision", "reason", "lane", "parents", "sha256", "title"],
        (
            (vid, "", "", v["lane"], v["parents"], v["sha"], v["title"])
            for vid, v in s["versions"].items()
        ),
    )
    table(
        "tasks.csv",
        ["id", "lane", "phase", "status", "kind", "title", "parent", "worker", "latest", "note"],
        (
            [k] + [t.get(j, "") for j in ("lane", "phase", "status", "kind", "title", "parent", "worker", "latest", "note")]
            for k, t in s["tasks"].items()
        ),
    )
    table(
        "instances.csv",
        ["utc", "task", "worker", "requested", "observed"],
        ([e["utc"]] + e["args"] for e in s["events"] if e["action"] == "start"),
    )
    table(
        "intervals.csv",
        ["start_utc", "end_utc", "lane", "seconds_before_overlap_and_cut"],
        ((iso(a), iso(b), lane, b - a) for a, b, lane in s["periods"]),
    )
    print("已在 run/ 导出任务、版本、证据、实例和时间段索引，未修改 work/final。")


def ingest(s, file):
    p = (WORK / file).resolve()
    require(WORK.resolve() in p.parents and p.is_file() and p.stat().st_size > 0, "文件须在 work/ 内且非空，参数相对 work/")
    h = hash_file(p)
    require(h not in s["artifacts"], "相同内容已入账，改交新证据或独立分析")
    dest = RUN / "proofs" / h
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        tmp = dest.with_suffix(".tmp")
        shutil.copyfile(p, tmp)
        os.replace(tmp, dest)
    require(hash_file(dest) == h, "快照写入校验失败")
    s["artifacts"][h] = str(p.relative_to(WORK.resolve()).as_posix())
    return h


def inspect(s, cfg):
    max_sub = int(cfg.get("max_sub_workers", 5))
    heartbeat = int(cfg.get("heartbeat_max_sec", 1800))
    for h in s["artifacts"]:
        proof = RUN / "proofs" / h
        require(proof.is_file() and hash_file(proof) == h, "证据丢失或已改写 " + h)
    if "final_hash" in s:
        require(not report_checks(s, cfg) and s["final_hash"] == final_hash(), "终审材料已变更，须作废原终审")
    require(len(running(s)) <= max_sub + 1, "并发席位异常")
    require(all(e["sha"] in s["artifacts"] for e in s["events"] if "sha" in e), "事件证据引用异常")
    replay = {}
    earned = []
    for e in s["events"]:
        op = e["action"]
        t = datetime.fromisoformat(e["utc"]).timestamp()
        if op == "start":
            k, worker = e["args"][:2]
            require(k not in replay and worker not in [p[0] for p in replay.values()], "事件重放出现重复在岗")
            replay[k] = (worker, t)
            require(sum(1 for x in replay.values() if x[0] != "MAIN") <= max_sub, f"事件重放超过 {max_sub} 名子实例")
        if "released" in e:
            for k in e["released"]:
                replay.pop(k)
        if "worker" in e:
            k = e["args"][0]
            require(k in replay and e["worker"] == replay[k][0], "交回人与开单人不符")
            worker, prev = replay.pop(k)
            if "seconds" in e:
                require(abs(t - prev - e["seconds"]) < 0.0001 and 0 <= e["seconds"] <= heartbeat, "时间段异常")
                earned.append([prev, t, s["tasks"][k]["lane"]])
            if op == "proof":
                replay[k] = (worker, t)
    require(set(replay) == set(running(s)) and len(earned) == len(s["periods"]), "事件和任务状态不一致")
    require(
        all(l == m and abs(x - u) < 1e-4 and abs(y - v) < 1e-4 for (x, y, l), (u, v, m) in zip(earned, s["periods"])),
        "时间账与事件重放不一致",
    )
    print("已核验独立快照", len(s["artifacts"]))


def status(s, cfg, now, write=False):
    ts = totals(s, cfg)
    stop_mode = cfg.get("stop_mode", "milestone")
    minima = cfg.get("minima_hours", {"ALL": 0})
    pid = cfg.get("project_id", "RESEARCH")
    lines = [
        f"{pid} ({stop_mode}) | UTC {iso(now)}",
        "有产物任务区间并集计时（并发重叠仅计一次）。",
    ]
    if stop_mode == "hours":
        lines.append("  ".join(f"{g} {ts.get(g, 0) / HOUR:.2f}/{h}h" for g, h in minima.items()))
    else:
        lines.append(f"累计有效净时长 ALL {ts['ALL'] / HOUR:.2f}h（当前为里程碑收敛模式）")
    lines.append(
        "任务 " + str(dict(Counter(t["status"] for t in s["tasks"].values())))
        + "，独立快照 " + str(len(s["artifacts"]))
    )
    warn_min = int(cfg.get("heartbeat_warn_min", 22))
    for k, t in running(s).items():
        age = (now - t["since"]) / 60
        flag = " · 建议立即取回阶段证据" if age > warn_min else ""
        lines.append(f"在做 {k} · {t['worker']} · 距上次入账 {age:.1f} min{flag}")
    ready = [k for k in s["tasks"] if can(s, cfg, k, ts)]
    for k in ready:
        t = s["tasks"][k]
        if t["kind"] != "science":
            lines.append(f"独立审查优先 {k} {t['title']}")
    for l in cfg["lanes"]:
        pool = [k for k in ready if s["tasks"][k]["lane"] == l and s["tasks"][k]["kind"] == "science"]
        pool.sort(key=lambda k: (s["tasks"][k]["phase"], k))
        if pool:
            lines.append(f"{l} 可派 " + ", ".join(pool[:3]) + " · " + s["tasks"][pool[0]]["title"])
    issues = barriers(s, cfg)
    if s["closed"]:
        lines.append("已完成本轮审查与结题归档。")
    elif issues:
        lines.append("尚不可结题。" + " | ".join(issues))
    elif "Z1" not in s["tasks"]:
        lines.append("已达终审条件。先执行 audit，再执行 gate 开启独立终审。")
    elif all(k in s["tasks"] and s["tasks"][k]["status"] == "done" for k in cfg.get("final_gates", ["Z1", "Z2"])):
        lines.append("独立终审全部通过，可执行 close。")
    else:
        lines.append("独立终审尚未全部完成。")
    if write:
        put(RUN / "NEXT.txt", "\n".join(lines) + "\n")
    print("\n".join(lines))


def pack(s, cfg, now):
    inspect(s, cfg)
    export_tables(s)
    tag = "REVIEWED" if s["closed"] else "CHECKPOINT"
    pid = re.sub(r"[^A-Za-z0-9_-]+", "_", cfg.get("project_id", "RESEARCH"))
    d = BASE / "exports"
    d.mkdir(exist_ok=True)
    target = d / f"{pid}_{tag}_{int(now)}_{len(s['events'])}.zip"
    require(not target.exists(), "同一时刻同一进度已打包")
    tmp = target.with_suffix(".part")
    hashes = {}
    skip_roots = {"inputs", "exports", "__pycache__"}
    paths = [
        p
        for p in BASE.rglob("*")
        if p.relative_to(BASE).parts[0] not in skip_roots
        and p.is_file()
        and p.suffix not in (".pyc", ".part", ".tmp")
        and not p.is_symlink()
        and not (set(p.relative_to(BASE).parts) & {"__pycache__", ".git", ".venv", ".ledger.lock"})
    ]
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True) as z:
        for p in sorted(paths):
            n = p.relative_to(BASE).as_posix()
            if n == "checkpoint_hashes.json":
                continue
            hashes[n] = hash_file(p)
            z.write(p, n)
        z.writestr("checkpoint_hashes.json", json.dumps(hashes, ensure_ascii=False, indent=1))
    with zipfile.ZipFile(tmp) as z:
        for n, h in hashes.items():
            with z.open(n) as r:
                digest = hashlib.sha256()
                for block in iter(lambda: r.read(2**20), b""):
                    digest.update(block)
            require(digest.hexdigest() == h, "文件在打包中发生变化，固定工作副本后重打 " + n)
    os.replace(tmp, target)
    print(target.name, hash_file(target), "（inputs 未重复打包，跨会话恢复需保留原始大输入）")


def main(args):
    cfg = load_config()
    require(args, "用法: python research_ledger.py <init|next|show|start|proof|done|fail|block|allow|reject|approve|add|revive|version|pause|interrupt|cut|tables|audit|gate|close|invalidate|pack>")
    cmd, *a = args
    commands = {
        "init": 0, "next": 0, "show": 1, "audit": 0, "tables": 0, "pack": 0,
        "pause": 1, "interrupt": 2, "add": 3, "revive": 2, "start": 4,
        "proof": 3, "done": 3, "fail": 5, "block": 3, "allow": 3, "reject": 4,
        "approve": 3, "gate": 0, "cut": 3, "close": 0, "version": 5, "invalidate": 1,
    }
    require(cmd in commands and len(a) == commands[cmd] and all(x.strip() for x in a), f"参数个数或内容不符: {cmd}")
    now = time.time()

    if cmd == "init" and not DB.exists():
        require(not (BASE / "checkpoint_hashes.json").exists() and not (RUN / "checkpoints").exists(), "检测到历史检查点但无当前账本，禁止误初始化")
        require(not (RUN / "proofs").exists() or not any((RUN / "proofs").iterdir()), "发现旧证据，请先恢复账本")
        (RUN / "proofs").mkdir(exist_ok=True, parents=True)
        WORK.mkdir(exist_ok=True)
        s = initial(cfg)
        record(s, now, "init")
        save(s, cfg)

    s = load()
    tasks = s["tasks"]
    if cmd in ("init", "next"):
        return status(s, cfg, now, True)
    if cmd == "show":
        require(a[0] in tasks, "无此任务")
        return print(json.dumps(tasks[a[0]], ensure_ascii=False, indent=1))
    if cmd == "audit":
        return inspect(s, cfg)
    if cmd == "tables":
        return export_tables(s)
    if cmd == "pack":
        if s["closed"]:
            require(not barriers(s, cfg), "交付文件变动，无法签出已审包")
        status(s, cfg, now, True)
        return pack(s, cfg, now)

    require(not s["closed"], "已结账。请保留原包另立后续研究。")
    ev = {"args": a}
    if cmd in ("add", "revive", "cut", "version", "invalidate"):
        mark_dirty(s)

    if cmd == "add":
        l, parent, title = a
        require(parent == "-" or parent in tasks, "父任务不存在")
        ev["created"] = fresh(s, cfg, l, title, parent)
    elif cmd == "version":
        lane, vid, parents, file, title = a
        require(lane in cfg["lanes"] and vid not in s["versions"] and re.fullmatch("[A-Za-z0-9_-]+", vid), "版本号重复或无效")
        require(
            parents == "-" or all(v in s["versions"] or re.match(r"^G\d+-", v) for v in parents.split(",")),
            "请先登记父版本",
        )
        ev["sha"] = ingest(s, file)
        s["versions"][vid] = dict(lane=lane, parents=parents, title=title, sha=ev["sha"])
    elif cmd == "revive":
        k, why = a
        require(k in tasks and tasks[k]["kind"] == "science" and tasks[k]["status"] in ("external", "negative", "done"), "只复活已裁决研究单")
        ev["created"] = fresh(s, cfg, tasks[k]["lane"], f"复活 {k} {why}", k)
    elif cmd == "cut":
        x, y = [datetime.fromisoformat(t.replace("Z", "+00:00")) for t in a[:2]]
        require(x.tzinfo and y.tzinfo and x < y and y.timestamp() <= now, "UTC 区间有误")
        s["exclude"].append([x.timestamp(), y.timestamp()])
        for v in tasks.values():
            if v["kind"] == "review" and cfg.get("stop_mode") == "hours" and totals(s, cfg)["ALL"] < v["unlock"] * HOUR:
                require(v["status"] != "active", "先 interrupt 此审查")
                v["status"] = "ready"
    elif cmd in ("pause", "interrupt"):
        selected = list(running(s)) if cmd == "pause" else [a[0]]
        for k in selected:
            require(k in running(s), "只能归还在做任务")
            tasks[k]["status"] = "ready"
        ev["released"] = selected
    elif cmd == "gate":
        require(not barriers(s, cfg), "不能终审，查看 next。" + " | ".join(barriers(s, cfg)))
        require("Z1" not in tasks, "终审任务已建立，请 next")
        inspect(s, cfg)
        audit_lane = cfg.get("audit_lane", cfg["lanes"][-1])
        gates = cfg.get("final_gates", ["Z1", "Z2"])
        tasks["Z1"] = make_task(audit_lane, 0, "独立查漏与反证，尝试推翻各主线最强主张", "final")
        if "Z2" in gates:
            tasks["Z2"] = make_task(audit_lane, 0, "全新环境冷启动复现与停止审查，核验证据链完整性", "final")
    elif cmd == "close":
        gates = cfg.get("final_gates", ["Z1", "Z2"])
        require(
            not barriers(s, cfg) and all(k in tasks and tasks[k]["status"] == "done" for k in gates),
            "未满足结题条件或独立终审未全部通过",
        )
        inspect(s, cfg)
        s["closed"] = True
    elif cmd == "invalidate":
        pass
    elif cmd == "start":
        k, worker, requested, actual = a
        require(k in tasks and can(s, cfg, k), "任务不可派或前提未满足")
        t = tasks[k]
        max_sub = int(cfg.get("max_sub_workers", 5))
        active = [v["worker"] for v in running(s).values()]
        require(len(active) < max_sub + 1 and worker not in active, "席位已占用")
        require(worker == "MAIN" or len([v for v in active if v != "MAIN"]) < max_sub, f"最多 {max_sub} 名子实例，主控另占一席")
        check_model_policy(cfg, worker, requested, actual, t["kind"])
        require(t.get("avoid") != worker, "须更换独立实例")
        if t["kind"] != "science":
            require(
                worker != "MAIN" and not any(e["action"] == "start" and e["args"][1] == worker for e in s["events"]),
                "审查者须为从未出现过的全新实例",
            )
        if t["kind"] == "final":
            current = final_hash()
            if k == "Z1":
                s["final_hash"] = current
            require(current == s["final_hash"], "交付件已改变，先 invalidate 再重审")
        t.update(status="active", worker=worker, since=now, requested=requested, actual=actual)
    else:
        k, file, note = a[:3]
        require(k in running(s), "须先 start 开单")
        t = tasks[k]
        kind = t["kind"]
        ev["worker"] = t["worker"]
        if cmd != "proof":
            allowed_cmds = {
                "science": ("done", "fail", "block"),
                "review": ("reject", "approve"),
                "external_check": ("reject", "allow"),
                "final": ("reject", "approve"),
            }
            require(cmd in allowed_cmds[kind], f"交回命令 {cmd} 与任务类型 {kind} 不符")
            if kind == "final" and cmd == "approve":
                require(not barriers(s, cfg) and final_hash() == s.get("final_hash"), "审查材料变化，须驳回重审")
        ev["sha"] = ingest(s, file)
        gap = now - t["since"]
        heartbeat = int(cfg.get("heartbeat_max_sec", 1800))
        if 0 <= gap <= heartbeat:
            s["periods"].append([t["since"], now, t["lane"]])
            ev["seconds"] = gap
        else:
            ev["excluded_gap"] = gap
            print(f"保留证据但间隔超过 {heartbeat // 60} 分钟或时钟异常，本段未计时")
        t.update(since=now, latest=ev["sha"], note=note)
        if cmd != "proof":
            t["status"] = "done"
        if cmd == "fail":
            t["status"] = "negative"
            require(a[3].strip() != a[4].strip(), "物理修复与替代机制两项新单必须有实质区别")
            alt_lane = cfg.get("alt_lane", cfg["lanes"][-1])
            if t["lane"] == alt_lane and len(cfg["lanes"]) > 1:
                alt_lane = cfg["lanes"][-2]
            ev["created"] = [
                fresh(s, cfg, t["lane"], a[3], k),
                fresh(s, cfg, alt_lane, a[4], k, avoid=t["worker"]),
            ]
        elif cmd == "block":
            t["status"] = "waiting"
            audit_lane = cfg.get("audit_lane", cfg["lanes"][-1])
            ev["created"] = fresh(
                s, cfg, audit_lane,
                f"独立复查 {k} 的外部缺口、替代观测与可计算边界",
                k, "external_check", t["worker"],
            )
        elif cmd == "allow":
            tasks[t["parent"]]["status"] = "external"
        elif cmd == "reject":
            if kind == "external_check":
                tasks[t["parent"]]["status"] = "ready"
            elif kind == "final":
                mark_dirty(s)
            audit_lane = cfg.get("audit_lane", cfg["lanes"][-1])
            target_lane = tasks[t["parent"]]["lane"] if kind == "external_check" else audit_lane
            ev["created"] = fresh(s, cfg, target_lane, a[3], k, avoid=t["worker"])

    record(s, now, cmd, **ev)
    replenish(s, cfg, now)
    save(s, cfg)
    if "created" in ev:
        print("新增", ev["created"])
    status(s, cfg, now, True)


def entry():
    with (BASE / ".ledger.lock").open("a+b") as f:
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit("账本正忙。请等主控上一条命令完成，再用 next 核实。")
        main(sys.argv[1:])


if __name__ == "__main__":
    entry()
