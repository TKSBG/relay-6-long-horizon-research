"""Scaffold a universal, self-contained Long-Horizon Multi-Agent Research workspace for ANY topic.

Supports 3 budget presets:
  - lean     : Milestone-driven, tiered models, 1 main + 3 workers, 4 lanes (A,B,E,F)
  - standard : 6h net or milestone, tiered models, 1 main + 4 workers, 4 lanes (A,B,E,F)
  - deep24h  : 24h net + 18h adversarial unlock, 1 main + 5 workers, 6 lanes (A-F)

Can also export a portable .zip ready to upload directly to ChatGPT / Codex / Antigravity.
"""
import argparse
import csv
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parent.parent


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(2**20), b""):
            h.update(chunk)
    return h.hexdigest()


PRESETS = {
    "lean": {
        "stop_mode": "milestone",
        "max_sub_workers": 3,
        "lanes": ["A", "B", "E", "F"],
        "alt_lane": "E",
        "audit_lane": "F",
        "minima_hours": {"ALL": 0},
        "audits": {"2": "中期核验来源、计算一致性与反例缺口"},
        "final_gates": ["Z1"],
        "late_challenge_phase": None,
        "late_challenge_unlock_hour": None,
        "model_policy": {
            "mode": "tiered",
            "high_tier_kinds": ["review", "final", "external_check"],
            "high_tier_models": [],
            "standard_tier_models": [],
        },
        "isolated_seed_tasks": {"E": "E01a"},
    },
    "standard": {
        "stop_mode": "milestone",
        "max_sub_workers": 4,
        "lanes": ["A", "B", "E", "F"],
        "alt_lane": "E",
        "audit_lane": "F",
        "minima_hours": {"ALL": 6, "AB": 3, "E": 1.5, "F": 1.5},
        "audits": {
            "3": "中期独立核验来源、硬算边界与最小反例",
        },
        "final_gates": ["Z1", "Z2"],
        "late_challenge_phase": None,
        "late_challenge_unlock_hour": None,
        "model_policy": {
            "mode": "tiered",
            "high_tier_kinds": ["review", "final", "external_check"],
            "high_tier_models": [],
            "standard_tier_models": [],
        },
        "isolated_seed_tasks": {"E": "E01a"},
    },
    "deep24h": {
        "stop_mode": "hours",
        "max_sub_workers": 5,
        "lanes": ["A", "B", "C", "D", "E", "F"],
        "alt_lane": "E",
        "audit_lane": "F",
        "minima_hours": {"ALL": 24, "AB": 8, "CD": 8, "E": 3, "F": 3},
        "audits": {
            "6": "核验来源、计时、去重与可计算缺口",
            "12": "对抗最强候选，用最小反例打破一项核心假设",
            "18": "锁定主研究基线，审查弃案并解锁 6 项反方压力测试",
            "22": "复查留出测试、评分口径、失败留存与冷启动可复现性",
        },
        "final_gates": ["Z1", "Z2"],
        "late_challenge_phase": 10,
        "late_challenge_unlock_hour": 18,
        "model_policy": {
            "mode": "tiered",
            "high_tier_kinds": ["review", "final", "external_check"],
            "high_tier_models": [],
            "standard_tier_models": [],
        },
        "isolated_seed_tasks": {"E": "E01a"},
    },
}


def default_lane_tasks(lane: str, topic: str, deep: bool):
    """Generate structured domain-agnostic seed tasks for each lane."""
    base_map = {
        "A": [
            (1, "第一性原理与 FBS 5层解构", f"针对「{topic}」剥离既有形态，拆出目的/功能动词/媒质/机理/时空边界及隐含默认假设", "work/A/001/deconstruct.md", "找出至少 2 个被默认锁死的耦合自由度"),
            (2, "主路线硬算门禁与可行域边界", f"为「{topic}」主路线建立控制方程与数量级硬算脚本，计算核心指标上下界", "work/A/002/hardcalc.md", "若不达标禁止淘汰，输出标准《死穴靶点卡》并执行 fail 分叉"),
            (3, "TRIZ 破局改写与候选冻结", f"针对「{topic}」主路线死穴调用 triz/lookup.py 重写失效方程项并登记冻结版本", "work/A/003/frozen.md", "证明新构型相对旧基线有可复算的实质改善"),
        ],
        "B": [
            (1, "寄生耦合与最坏工况排雷", f"系统梳理「{topic}」中的环境干扰、寄生通道与失配漂移", "work/B/001/parasitics.md", "构造导致误判的最小定量反例"),
            (2, "主动调制/闭环/时间互易改造", f"探索主动参考场、时间互易或零位闭环以消元「{topic}」核心干扰项", "work/B/002/active_design.md", "核算新引入寄生耦合与信噪比代价"),
            (3, "鲁棒容差与最小验证方案", f"在参数容差与噪声下复核「{topic}」改进版，给出最便宜的可否决台架/原型实验", "work/B/003/bench_plan.md", "写明出现什么实测数字就立刻推翻本路线"),
        ],
        "C": [
            (1, "替代工程路线基线建模", f"建立「{topic}」主流工程替代路线的独立物理/数学基线模型", "work/C/001/alt_baseline.md", "标出证据层级，区分实测事实与模型假设"),
            (2, "制造/成本/尺度极限评估", f"评估替代路线在真实制造容差、寿命与成本约束下的联合可行域", "work/C/002/feasibility.md", "给出可落地的最低成本首版试件规格"),
        ],
        "D": [
            (1, "跨结构/多模态融合对比", f"探索「{topic}」多模态解耦或复合结构能否同时解决主矛盾", "work/D/001/hybrid.md", "量化新增复杂度是否换回净收益"),
            (2, "最坏动态工况与交付延迟测试", f"在真实因果延迟、突发扰动与多源干扰下压力测试候选架构", "work/D/002/stress_test.md", "记录全部越界窗口，不得删帧粉饰"),
        ],
        "E": [
            (1, "隔离盲题：远域新原理初稿", f"不看旧方案细节，仅从「{topic}」底层物理/抽象动词出发提出 2-3 条跨学科新原理", "work/E/001/blind_proposals.md", "说明核心物理量如何变化及跨界同源文献"),
            (2, "开封比对与查重定位", f"将 E01a 新原理与主路线/既有文献查重比对，标出真正空白交叉口", "work/E/002/novelty_audit.md", "用 1-2 笔数量级硬账筛掉纸上谈兵构想"),
            (3, "高原创候选冻结与证伪实验", f"保留最强 1 条高原创突破线并设计最小证伪实验", "work/E/003/breakthrough.md", "符合 Uzzi 90/10 准则：扎实定量底座 + 精准异域机制"),
        ],
        "F": [
            (1, "统一考题与防虚高评分器", f"为「{topic}」制定统一量化考题、误差门限与独立评分脚本", "work/F/001/benchmark.md", "确保同一冻结版本接受全部必测项，禁止拼分"),
            (2, "独立反例攻击与跨线仲裁", f"独立构造异真值同观测反例，复算各路线关键数值并仲裁争议", "work/F/002/counterexamples.md", "复核所有关键脚本可复现性"),
            (3, "双轨收敛与交付底表核验", f"汇总高原创主线与稳健对照线，生成 work/final/ 交付底表并准备终审", "work/F/003/final_prep.md", "核查所有版本（含废案）与证据 SHA-256 闭环"),
        ],
    }
    rows = base_map.get(lane, base_map["A"])
    if deep:
        # Add late adversarial challenge tasks at phase 10 for deep24h mode
        rows = list(rows) + [
            (10, f"{lane} 线 18h 压力挑战：换假设反证", f"以 18h 冻结版本为靶子，更换物理假设/噪声模型/边界条件尝试推翻 {lane} 线最强主张", f"work/{lane}/010/challenge.md", "提交独立失败输入、完整修复或有条件排除证明"),
            (11, f"{lane} 线跨作者冷启动独立复建", f"在干净子目录独立重建 {lane} 线最关键结果并核验统计与边界条件", f"work/{lane}/011/rebuild.md", "暴露隐含前提与遗留风险"),
        ]
    return rows


def write_prompts(dest: Path, cfg: dict, topic: str, goal: str, preset: str):
    pid = cfg["project_id"]
    lanes_str = ", ".join(cfg["lanes"])
    max_sub = cfg["max_sub_workers"]
    stop_desc = (
        f"净有效投入 ≥ {cfg['minima_hours'].get('ALL', 24)} 小时且满足各分线时长、终审与交付要求"
        if cfg["stop_mode"] == "hours"
        else "完成全部核心研究单、关键假设证伪/冻结、交付底表及独立终审（里程碑收敛模式，不强行凑时长）"
    )
    start_txt = f"""请立即接手研究项目【{pid}：{topic}】，按本工作包内的多智能体长程研究协议开工。

【研究目标】
{goal}

【启动步骤（严格按序执行）】
1. 在独立可持久化目录解压本包，先核对完整性：
   python verify.py --core
2. 阅读 `project.json` 与 `01_研究协议.md`，确认路线（{lanes_str}）、停止条件（{stop_desc}）和模型分级策略。
3. 仅在全新工作区首次执行：
   python research_ledger.py init
   python research_ledger.py next
   （若已有 `run/state.json` 或恢复检查点，严禁重置，改按 `00_RESUME_PROMPT.txt` 恢复！）
4. 角色与并发：主控（worker=`MAIN`）独占执行 `research_ledger.py` 记账并负责主路线；最多再并发 {max_sub} 名子实例并行推进其他路线。`E01a` 须先隔离出题，未完成前不看旧案。
5. 铁律：
   - 每个任务交回前必须产出 `work/` 内真实非空文件（推导/代码/数据/反例），严禁空口结论、造数据或重复提交相同文件。
   - 遇到硬伤或硬算不通过时，**禁止只做淘汰或退回保守老方案**！先运行 `python triz/lookup.py` 查物理矛盾与跨界效应，整理《死穴靶点卡》，用 `fail` 命令强制分叉出【物理修复单】与【替代机制单】。
   - 活跃任务每约 20 分钟提交一次增量证据（`proof` / `done` / `fail`），超过 30 分钟无证据段不计入净时长。
   - 每约 2 小时或会话预计中断/触及上下文与配额上限前，必须执行：
     python research_ledger.py tables
     python research_ledger.py audit
     python research_ledger.py pack
     并把 `exports/` 下最新生成的 `CHECKPOINT_*.zip` 交付给用户下载保存。
   - 结题前必须生成 `work/final/` 全部交付文件，经 `gate` 触发从未参与过本项目的全新独立实例终审通过后，方可 `close` 并导出 `REVIEWED` 包。

现在先执行 `verify.py --core`、`init`、`next`，简报校验结果、可用并发能力与首批派单，然后直接开始执行第一批任务。
"""
    resume_txt = f"""继续长程研究项目【{pid}：{topic}】。

【跨会话/中断恢复步骤】
1. 若原工作区仍在：直接运行 `python research_ledger.py audit` 和 `python research_ledger.py next`。
2. 若跨会话恢复：把最新有效的 `{pid}_CHECKPOINT_*.zip` 解压到全新空目录，在产生任何新记账前先校验：
   python verify.py --restore --core
   （若校验失败，退回上一份有效检查点并隔离异常文件。）
3. 依次运行：
   python research_ledger.py audit
   阅读 `run/NEXT.txt` 与 `01_研究协议.md`。
4. 确认上一会话的所有子实例已停止后，释放旧在岗席位（不会丢失已计时段与证据）：
   python research_ledger.py pause "跨会话恢复，旧会话实例已停止"
   （若仅部分任务中断，改用 `python research_ledger.py interrupt <单号> "原因"`。）
5. 运行 `python research_ledger.py next`，按建议继续派工；切勿重置账本或重做已入账证据。每约 2 小时或临近限流前务必执行 `pack` 交付新检查点。
"""
    (dest / "00_START_PROMPT.txt").write_text(start_txt, encoding="utf-8")
    (dest / "00_RESUME_PROMPT.txt").write_text(resume_txt, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Scaffold a universal long-horizon research workspace.")
    parser.add_argument("--id", required=True, help="Short project ID (alphanumeric, e.g. MYPROJ)")
    parser.add_argument("--topic", required=True, help="Research topic title")
    parser.add_argument("--goal", default="从第一性原理出发完成机理建模、定量反证、TRIZ 破局创新与最小可验证实验设计。", help="Core research objective")
    parser.add_argument("--preset", choices=list(PRESETS.keys()), default="lean", help="Budget preset: lean | standard | deep24h")
    parser.add_argument("--out", required=True, help="Output workspace directory path")
    parser.add_argument("--zip", action="store_true", help="Also bundle the workspace into a portable starter .zip")
    args = parser.parse_args()

    pid = re.sub(r"[^A-Za-z0-9_-]+", "_", args.id)
    dest = Path(args.out).resolve()
    dest.mkdir(parents=True, exist_ok=True)

    preset_cfg = json.loads(json.dumps(PRESETS[args.preset]))
    cfg = {
        "project_id": pid,
        "topic": args.topic,
        "goal": args.goal,
        "preset": args.preset,
        "heartbeat_max_sec": 1800,
        "heartbeat_warn_min": 22,
        "snapshot_interval_sec": 1800,
        "final_files": ["REPORT.md", "evidence.csv", "history.csv"],
        "require_version_groups": ["A", "E"],
        **preset_cfg,
    }
    (dest / "project.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

    # Copy core scripts & protocol
    shutil.copy2(SKILL_ROOT / "scripts" / "research_ledger.py", dest / "research_ledger.py")
    shutil.copy2(SKILL_ROOT / "scripts" / "verify.py", dest / "verify.py")
    proto_src = SKILL_ROOT / "references" / "protocol_template.md"
    if proto_src.is_file():
        shutil.copy2(proto_src, dest / "01_研究协议.md")

    # Copy offline TRIZ resources if present
    triz_src = SKILL_ROOT / "resources" / "triz"
    if triz_src.is_dir():
        shutil.copytree(triz_src, dest / "triz", dirs_exist_ok=True)

    # Create lanes/*.csv
    lanes_dir = dest / "lanes"
    lanes_dir.mkdir(exist_ok=True)
    deep = args.preset == "deep24h"
    for lane in cfg["lanes"]:
        rows = default_lane_tasks(lane, args.topic, deep)
        with (lanes_dir / f"{lane}.csv").open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["phase", "title", "question", "deliverable", "challenge"])
            w.writerows(rows)

    # Create reserve.json
    reserve = {}
    for lane in cfg["lanes"]:
        reserve[lane] = [
            f"以阶段冻结版为靶点，对「{args.topic}」{lane} 线最强主张构造独立反例或最坏工况压力测试",
            f"审查「{args.topic}」{lane} 线所有隐含物性/边界假设，给出保守上下界与敏感度排序",
            f"尝试用 SIT 封闭世界法将「{args.topic}」{lane} 线的关键短板转化为有用信号或简化结构",
        ]
    (dest / "reserve.json").write_text(json.dumps(reserve, ensure_ascii=False, indent=2), encoding="utf-8")

    # Create templates/
    tpl = dest / "templates"
    tpl.mkdir(exist_ok=True)
    (tpl / "evidence.csv").write_text("\ufeffid,sha256,scope,claim\n", encoding="utf-8")
    (tpl / "history.csv").write_text("\ufeffversion,decision,reason\n", encoding="utf-8")
    (tpl / "failure_card.md").write_text(
        "# 死穴靶点卡\n\n"
        "- **关联任务 / 版本**：\n"
        "- **失效的具体物理/数学方程项**：\n"
        "- **数量级缺口**：\n"
        "- **核心物理矛盾（既要 A 又要非 A）**：\n"
        "- **TRIZ 查表命令与结果**：`python triz/lookup.py ...`\n"
        "- **分叉去向**：\n"
        "  1. 同线物理修复单：\n"
        "  2. 异线替代机制单：\n",
        encoding="utf-8",
    )

    write_prompts(dest, cfg, args.topic, args.goal, args.preset)

    # Write package_hashes.json
    hashes = {}
    for p in sorted(dest.rglob("*")):
        if p.is_file() and p.name != "package_hashes.json":
            hashes[p.relative_to(dest).as_posix()] = sha256_file(p)
    (dest / "package_hashes.json").write_text(json.dumps(hashes, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"已生成通用长程研究工作区: {dest} (preset={args.preset}, lanes={cfg['lanes']}, files={len(hashes)})")

    if args.zip:
        zip_path = dest.parent / f"{pid}_{args.preset}_starter.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=5) as zf:
            for p in sorted(dest.rglob("*")):
                if p.is_file():
                    zf.write(p, p.relative_to(dest).as_posix())
        print(f"已打包便携启动包: {zip_path} ({zip_path.stat().st_size} B)")


if __name__ == "__main__":
    main()
