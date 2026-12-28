# RELAY-6：接力-6 多智能体长程研究架构（`relay-6-research`）

<p align="center">
  <b>Resilient Evidence-Ledger Architecture for Long-Horizon Yield (6-Agent)</b><br/>
  <a href="./README.md">English</a> | <b>简体中文</b>
</p>

由 [TKSBG](https://github.com/TKSBG) 设计与维护 · [项目与致谢](AUTHORS.md) · [引用](CITATION.cff) · [MIT](LICENSE)

> **告别单次对话超时失忆——让 GPT Bot 调用 GPT-6.3 Astra / GPT-6.2 Astra，驱动 6 个智能体（1 主控 + 5 并发子实例）来回协作、反证与接力，实现 24 小时+ 乃至无限长程的复杂课题自主研究。**
>
> **RELAY-6（接力-6）**是一套**可嵌套任意课题的通用多智能体长程研究 Skill**，专为 **GPT Bot（6.3 / 6.2 Astra）**、**Codex**、**Antigravity** 与 **Claude Code** 打造。底层采用纯 Python 标准库确定性状态机账本，内置 SHA-256 证据库、第一性原理 + 离线 TRIZ 失败自动双分叉、新血独立盲审与跨会话断点续传。

---

## 为什么做这个 Skill？

平时拿 AI 做硬核科研或工程攻关，几乎都会撞上三堵墙：
1. **上下文爆炸与会话中断**：聊久了模型忘掉前面算过的公式，单次会话一断就得从头再来。
2. **幻觉与保守的两极陷阱**：自由头脑风暴容易编出违背物理的方案；进入严格审稿模式又会把所有高原创但有瑕疵的新构想一刀切毙掉，最后退回 25 年前的保守老方案。
3. **回音室自嗨**：同一个模型上下文既当运动员又当裁判，缺少真正的独立反证与盲审。

**RELAY-6 的破局思路非常干净：把长程记忆、任务调度、防造假门禁、失败分叉和跨会话接力全部从脆弱的对话上下文里剥离出来，交给一个零依赖的确定性本地状态机（`scripts/research_ledger.py`）。**

AI Bot 变成可随时替换、并发补位的“无状态算力工人”——你可以**一棒接一棒无限调用 Bot 持续推进 24 小时甚至更久**，而且不丢任何推导、代码、版本血缘和负结果。

---

## RELAY-6 核心架构与运转闭环

```mermaid
flowchart TD
    S["种子路线库 (lanes/*.csv)"] --> Q["就绪队列 (next)"]
    Q --> W["派发并发席位 (start)"]
    W -->|阶段交付文件| P["proof (SHA-256 不可变快照 + 计时)"]
    P --> W
    W -->|验证完成/范围排除| D["done (结单释放席位)"]
    W -->|硬算不通过/发现反例| F["fail (TRIZ 死穴靶点卡 -> 自动双分叉)"]
    F --> F1["同线新单: 物理/机制修复"]
    F --> F2["异线新单: 替代原理 (强制换独立实例)"]
    F1 --> Q
    F2 --> Q
    W -->|声称缺数据受阻| B["block -> 自动派新实例 external_check"]
    B -->|核实无解| E["allow (标记外部受阻, 其余主线不停)"]
    B -->|核实可算| R["reject (打回重做)"]
    R --> Q
    D --> REP{"未达目标且路线空闲?"}
    REP -->|是| RES["自动从 reserve.json 补弹 / 阶段解锁反方压力题"]
    RES --> Q
```

### 7 大硬核防作弊与长程机制
1. **跨会话无限接力（`CHECKPOINT_*.zip`）**：每约 2 小时或临近限流前执行 `pack`，导出带全文件 `checkpoint_hashes.json` 校验清单的检查点包（不重复打包大体积只读 `inputs/`）。开新会话上传即可通过 `verify.py --restore --core` → `audit` → `pause` → `next` 无损续跑。
2. **单写者 OS 锁账本 + 多并发席位槽**：主控 `MAIN` 独占写账（`.ledger.lock` 防并发损坏），子实例只写各自隔离目录 `work/<路线>/`，交回即释放席位立刻补位。
3. **内容寻址 SHA-256 证据库**：每次 `proof` / `done` / `fail` 必须提交 `work/` 内真实非空文件，相同内容哈希直接拒收，彻底堵死灌水和改名重交。
4. **防刷时长并集计时**：多路并发重叠时间只计一次；超过心跳上限（默认 30 分钟）的断档保留产物但不计时，支持 `cut` 扣除空档。
5. **失败不停工：离线 TRIZ 自动双分叉**：遇到硬伤严禁只做淘汰，强制调用内置离线 TRIZ 工具（39×39 矛盾矩阵、40 条发明原理、23 条跨学科物理效应）填写《死穴靶点卡》，通过 `fail` 保留负结果并自动派生【物理修复】+【替代机制】（后者强制 `avoid` 换人）。
6. **防摆烂外部阻塞复核（`block` → `external_check`）**：声称“缺实验数据”自动派独立新实例核查是否仍可求上下界或替代观测，防止提前躺平。
7. **新血盲审（`R*`、`Z1`、`Z2`）与终审锁盘**：审查者强制校验为从未在历史记录中出现过的全新实例；`Z1` 开工瞬间锁定 `work/final/` 全目录哈希，审查期间改动任何字节自动作废重审。

---

## 三档额度预设（不乱烧 Token）

通过 `--preset` 一键切换，也随时可在 `project.json` 里按需调整：

| 预设 | 停止条件 | 并发席位 | 路线 | 适用场景 |
|---|---|---|---|---|
| `lean` *(默认推荐)* | 里程碑收敛（不凑时长） | 1 主控 + 3 子实例 | `A, B, E, F` | 日常科研、低额度消耗、快速验证 |
| `standard` | 里程碑 / 6h 目标 | 1 主控 + 4 子实例 | `A, B, E, F` | 论文/专利攻关，带双独立终审 `Z1/Z2` |
| `deep24h` | 24h 净时长 + 18h 反方解锁 | 1 主控 + 5 子实例 | `A–F` | 满血 24 小时对抗式深度研究 |

---

## 快速上手

### 1. 安装为本地 Agent Skill（Antigravity / Codex / Claude Code）
```bash
git clone https://github.com/TKSBG/relay-6-long-horizon-research.git ~/.agents/skills/relay-6-research
```
装好后直接对你的 Agent 说：
> “用 `relay-6-research` 技能，按 `lean` 模式给我起一个【你的课题名称】的多智能体长程研究。”

### 2. 一行命令给任意课题打包（适配 ChatGPT Bot / Codex）
仅需 **Python 3.9+**（纯标准库，无需安装任何第三方依赖）：

```bash
python scripts/scaffold_project.py \
  --id MY_TOPIC \
  --topic "固态电解质界面枝晶抑制机理与新构型" \
  --goal "建立力-电化学耦合控制方程，证伪传统涂层假设，给出最小可验证电芯实验方案。" \
  --preset lean \
  --out "./my_topic_research" \
  --zip
```

脚本会自动生成完整独立工作区及 `MY_TOPIC_lean_starter.zip`，内含 `project.json`、`lanes/*.csv`、`reserve.json`、`01_研究协议.md`、`research_ledger.py`、`verify.py`、离线 `triz/`、`package_hashes.json`，以及直接可粘贴的启动/续跑提示词 `00_START_PROMPT.txt` 和 `00_RESUME_PROMPT.txt`。

### 3. 在 ChatGPT Bot / Codex 上无限接力运行
1. **首次启动**：上传 `MY_TOPIC_lean_starter.zip`，把包内的 `00_START_PROMPT.txt` 发给 Bot。
2. **阶段存盘**：每约 2 小时（或临近会话/配额上限前），下载最新生成的 `exports/MY_TOPIC_CHECKPOINT_*.zip`。
3. **跨会话无限续跑**：新开一个会话，上传最新 `CHECKPOINT_*.zip`，发送 `00_RESUME_PROMPT.txt`，自动校验恢复并继续推进。

---

## 目录结构

```text
relay-6-research/
├── SKILL.md                           # Agent Skill 主入口（YAML 元数据 + 操作流程）
├── README.md                          # 英文文档
├── README_CN.md                       # 简体中文文档（本文件）
├── LICENSE                            # MIT 开源协议
├── scripts/
│   ├── research_ledger.py             # 通用多智能体确定性状态机账本（纯标准库）
│   ├── scaffold_project.py            # 任意课题脚手架与便携启动包生成器
│   └── verify.py                      # SHA-256 启动包与检查点完整性校验器
├── references/
│   ├── protocol_template.md           # 第一性原理 + FBS + TRIZ + Uzzi 90/10 通用协议
│   └── chatgpt_bot_adapter.md         # ChatGPT/Codex 24h 跨会话适配与排错指南
└── resources/
    └── triz/
        ├── lookup.py                  # 离线 TRIZ 矛盾矩阵、发明原理与物理效应查询 CLI
        └── triz_knowledge_pack.json   # 39×39 矛盾矩阵、40 条原理、23 条跨学科物理效应
```

---

## 致谢与开源协议

- 内置离线 TRIZ 矛盾矩阵与原理库参考并吸收了 `TRIZ-Agents`、`Heinrich-The-Inventing-Machine` 与 `AutoTRIZ` 等开源工程 TRIZ 资产，并扩充了跨学科物理效应库。
- 本项目基于 [MIT License](./LICENSE) 开源。
