# ChatGPT Bot / Codex 24 小时跨会话长程运行适配指南

本指南说明如何把由 `scaffold_project.py --zip` 生成的通用研究启动包，稳定运行在 **ChatGPT（Code Interpreter / Agent / Deep Research Bot）**、**Codex** 或 **Antigravity** 上，实现低损耗或 24 小时跨会话无限接力研究。

---

## 一、三种配额/额度控制模式（修改 `project.json`）

在 `project.json` 中调整 `stop_mode` 和 `model_policy` 即可精准控制额度消耗：

1. **省额度试跑模式（`lean`，推荐默认）**
   - `"stop_mode": "milestone"`：做完核心任务、关键证伪与终审即可结题，不强行凑时长。
   - `"max_sub_workers": 3`：1 主控 + 3 并发。
   - `"model_policy": {"mode": "tiered", ...}`：核心推理/反例/终审用旗舰推理档，检索/脚本整理/格式核对用常规快速档。
2. **标准科研攻关模式（`standard`）**
   - 保留 4 路并发与双终审 `Z1`/`Z2`，可设 `"stop_mode": "milestone"` 或 `"hours"`（如 6 小时净投入）。
3. **满血 24 小时对抗模式（`deep24h`，对标 PN G3）**
   - `"stop_mode": "hours"`，`"minima_hours": {"ALL": 24, ...}`，18 小时自动解锁反方压力测试，6 路并发 + R6/R12/R18/R22 + Z1/Z2 双终审。
   - 若要硬锁特定模型（如 Codex 最高档），可将 `model_policy.mode` 改为 `"strict"` 并填入 `allowed` 模型名列表。

---

## 二、ChatGPT Bot / Codex 实操接力流程

### 1. 首次启动
1. 本地运行 `scaffold_project.py --id <ID> --topic "<课题>" --preset <lean|standard|deep24h> --out <目录> --zip`。
2. （可选）根据你的课题微调生成目录里的 `lanes/*.csv`、`reserve.json` 和 `project.json`，然后重新打包或直接让脚本生成 `package_hashes.json`。
3. 把 `<ID>_<preset>_starter.zip` 上传给 ChatGPT Bot / Codex，并将包内的 `00_START_PROMPT.txt` 全文发给它。

### 2. 防止单次会话超时/丢文件的关键习惯
- 要求 Bot **每约 1.5–2 小时**（或每完成一个完整阶段）执行一次：
  ```bash
  python research_ledger.py tables
  python research_ledger.py audit
  python research_ledger.py pack
  ```
  并给出 `exports/<ID>_CHECKPOINT_*.zip` 的下载链接。
- **拿到最新 `CHECKPOINT.zip` 就立刻下载到本地保留**（不要只留网页聊天记录）。

### 3. 跨会话无损续跑（无限接力）
1. 开一个全新会话，上传最新有效的 `<ID>_CHECKPOINT_*.zip`（如果有未打包进检查点的大型原始 `inputs/` 数据，一并附上）。
2. 发送包内的 `00_RESUME_PROMPT.txt`。
3. Bot 会自动执行：
   `verify.py --restore --core` $\to$ `research_ledger.py audit` $\to$ `research_ledger.py pause "跨会话恢复"` $\to$ `research_ledger.py next`
   然后从断点继续派工，绝不重复计分、不丢历史版本和证据快照。

---

## 三、常见异常与快速排错

- **提示 `账本正忙`**：说明上一次命令未退出或残留锁；确认无并行脚本后重跑 `next`（OS 文件锁在进程退出后会自动释放）。
- **提示 `相同内容已入账`**：说明子实例交了重复文件；要求其提交真正新增的推导/代码/数据结果。
- **提示 `终审材料已变更`**：终审开启后改动了 `work/final/`；先执行 `python research_ledger.py invalidate "修订说明"`，修订完毕再重新 `start Z1`。
- **单平台不支持多子实例并发**：将 `project.json` 中 `max_sub_workers` 设为 `1` 或由 `MAIN` 串行轮流扮演不同路线，照样享受账本、哈希证据库、TRIZ 失败分叉和跨会话断点接力能力（只需在终审 `Z1`/`Z2` 时开新会话或新实例即可）。
