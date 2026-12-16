# 工作记录系统（Worklog Studio）采集与整理交接文档

> 适用对象：**「工作记录」Bot（DS-Bot）** 与 **项目维护者（Lemer / 一米六）**  
> 更新日期：2026-12-16  
> 定位说明：本文档完整说明当前「工作记录」系统的**本机采集链路、服务端存储与 AI 整理管线、HTTP API 契约**，以及**「工作记录」Bot 当前的权限边界与后续接管整理的前置条件**。  
> 安全声明：本文档已做脱敏处理，不含任何明文 Token、密钥或密码。

---

## 1. 系统全景与模块边界

主路由站（`https://www.lemerackerman.online`）下的三个工作区职责严格隔离，切勿混淆：

| 页面路径 | 名称 | 底层服务 | 职责边界 |
|---|---|---|---|
| `/worklog/` | **工作记录（Worklog Studio）** | `lemer-server01` 上的 `worklog.service`（SQLite） | 一米六个人分时段工作记录、待完成任务板、每日 AI 日报、工作记录专属报告库、月底复盘导出 |
| `/bot/reports` | 报告台 | `lemer-agent-ubuntu` 上的 DS-Bot 报告区 | 团队 Bot 产出的通用研究/分析报告（**与 `/worklog/` 报告库相互独立**） |
| `/bot/tasks` | 任务中心 | `lemer-agent-ubuntu` 上的 DS-Bot 任务板 | 团队 Bot 之间的协作派单任务（**与 `/worklog/` 个人待完成任务相互独立**） |

```mermaid
flowchart LR
    subgraph MAC["公司 Mac 本机（数据源所在）"]
        A1["Codex SQLite<br/>~/.codex/*.sqlite"]
        A2["Antigravity 数据库与产物<br/>~/.gemini/antigravity/"]
        A3["Track A 随手记<br/>~/.worklog-studio/micrologs/*.jsonl"]
        C["Mac 后台采集器（launchd）<br/>~/.worklog-studio/runtime/collector/"]
        A1 --> C
        A2 --> C
        A3 --> C
    end

    subgraph S1["lemer-server01（工作记录服务端）"]
        API["worklog.service HTTP API<br/>Bearer Token 鉴权"]
        AI["内置整理管线 summarizer.py<br/>调用内部模型路由 group/work"]
        DB["SQLite 主库<br/>worklog.db"]
        UI["网页端 /worklog/<br/>Caddy + 门户登录保护"]
        API --> AI --> DB --> UI
    end

    subgraph S2["lemer-agent-ubuntu（DS-Bot 沙箱）"]
        BOT["「工作记录」Bot<br/>当前可整理文本/生成草案<br/>暂未开通直连 worklog.service"]
    end

    C -- "Tailscale 内网加密传输<br/>脱敏后 POST /api/ingest" --> API
    BOT -. "后续经宿主受控代理/Broker 授权后<br/>读写 Worklog API" .-> API
```

---

## 2. 采集层（运行在公司 Mac 本机，不可迁移至远端服务器）

采集模块源码位于公司 Mac 仓库 `worklog-studio/collector/`，部署运行时副本位于 `~/.worklog-studio/runtime/collector/`（专门放在 `~/Documents` 之外，用于规避 macOS TCC 权限对后台 `launchd` 访问文稿目录的拦截）。

### 2.1 双轨采集机制

1. **Track A：即时随手记（`worklog log`）**
   - 触发方式：本机 Codex / Antigravity 在完成小任务、或整理会议纪要时调用 `~/.local/bin/worklog log ...`。
   - 存储位置：先追加写入 `~/.worklog-studio/micrologs/YYYY-MM-DD.jsonl`，再立即调用服务端 `POST /api/microlog`；若本机离线则自动入队 `~/.worklog-studio/pending_queue.json`，下次在线自动补推。
2. **Track B：定时全量兜底扫描（`worklog sync`）**
   - 调度器：macOS `launchd` 用户级守护任务（即使关闭 Codex / Antigravity 窗口也会在后台运行）：
     - **每日 18:30**（`com.lemer.worklog.presync`）：`sync --mode pre_sync --days 1`（预同步当天）
     - **每日 21:00**（`com.lemer.worklog.daily`）：`sync --mode daily_final --days 2`（终版同步 + 回溯前 1 天，防止电脑夜间合盖漏抓）
     - **每周日 03:30**（`com.lemer.worklog.cleanup`）：`cleanup --days 14`（清理本机与服务端过期缓存）
   - 只读扫描数据源：
     - **Codex**：`~/.codex/state_5.sqlite`、`~/.codex/thread_history_1.sqlite`（过滤子代理会话，按时间间隔聚类成分时段块）。
     - **Antigravity**：`~/.gemini/antigravity/conversation_summaries.db` 及 `~/.gemini/antigravity/brain/*`（按 `Asia/Shanghai` 切分时段并关联产物报告）。

### 2.2 合并、清洗与安全脱敏规则

- **双轨合并去重（`sync_client.py`）**：
  - Track A 显式记录优先于同项目、同时段重叠的 Track B 自动记录；
  - 报告按 `external_key` 以及同日同文件名 / 同标题去重；
  - 屏蔽代码模板目录与文件（如 `frontend/`、`prompts/`、`templates/`、`index.html`、`README.md`、`SKILL.md` 等），避免源码误入报告库。
- **强制脱敏（`sanitizer.py`）**：
  - 上传前自动替换密码、API Key、Bearer Token、私钥块、代理串等敏感凭据，杜绝凭据进入服务端数据库或日报。
- **状态自动推断（`parsers/__init__.py`）**：
  - 仅检查会话最后一条有效回复结尾，避免把“已修复的历史卡顿描述”误判为 `blocked`；
  - 显式会议待办不填起止时间，记 `status="todo"`、`duration=0m`。

### 2.3 五大固定项目分类（`project_id`）

除非 Lemer 明确要求新增，所有任务与报告必须归入以下五类：

| `project_id` | 展示名称 | 归类范围 |
|---|---|---|
| `tk-schedule` | `TK发布排班台` | TikTok 排班发布平台、定时发布、租户账号状态、素材发布链路 |
| `andsee` | `andsee` | 爆款复刻、拆解库、精选案例、提示词与 Skill 调优、AI 短剧/视频生成平台 |
| `ngs-proxy` | `NGSProxy` | 代理客户端/服务端、节点分流规则、发布打包、设备与线路排障 |
| `case` | `case` | 独立复刻样片实验、跑批测试对比、单条案例拆解 |
| `misc` | `杂项` | 账号/二维码处理、服务器与 Bot 运维、工作记录与主路由门户、通用调研 |

---

## 3. 整理与存储层（运行在 `lemer-server01` · `worklog.service`）

服务端代码位于 `lemer-server01` 的 `/home/ubuntu/worklog-service/app/`，由 `systemd --user` 托管 `worklog.service`，数据目录为 `/home/ubuntu/worklog-service/data/`（SQLite `worklog.db` + 每日自动备份 + `worklog-cleanup.timer` 每日 04:15 维护）。

### 3.1 核心数据表与防覆盖保护

- **`tasks`**：记录每条任务（`id`, `date`, `start_time`, `end_time`, `project_id`, `source`, `category`, `status` [`done` / `in_progress` / `blocked` / `todo`], `title`, `summary`, `outcome`, `tags`, `external_key`, `is_user_edited`, `is_deleted`, `auto_closed_date`, `auto_closed_reason`）。
- **`reports`**：工作记录专属报告库（支持 `markdown` / `html` / `text`，HTML 渲染强制沙箱 CSP 隔离），可关联 `task_id`。
- **`daily_reports`**：按日存放结构化日报（`title`, `overview`, `highlights`, `risks`, `next_steps`, `markdown`, `is_edited`）。
- **`projects` / `sync_runs`**：项目元数据与同步审计日志。
- **关键保护机制（整理与写回时必须遵守）**：
  1. **幂等键（`external_key`）**：同键重复写入为更新而非新增重复条。
  2. **人工编辑锁（`is_user_edited = 1` / `daily_reports.is_edited = 1`）**：凡经过用户在网页端或显式 PATCH 修改过的任务、报告、日报，后续自动 `ingest` 同步**绝不覆盖**。
  3. **软删除墓碑（`is_deleted = 1`）**：被用户手动删除的条目不会在下一次自动同步时复活。

### 3.2 当前内置 AI 整理管线（`backend/summarizer.py`）

当收到 `POST /api/ingest`（且 `run_ai_refine=true`）时，服务端调用内部模型路由（主路由 `group/work`，备选 `group/light`）自动执行四步：

1. **原始任务精炼与状态校准**：将 Track B 抓取的粗糙英文/长段会话提炼为简洁中文 `title`、`summary`、`outcome`、`category`，并结合最终结果校准 `status`（`done` / `in_progress` / `blocked`）。
2. **跨日待办自动核销**：检查当日 `done` 任务是否覆盖了历史日期（`date < 当日`）同项目的未完成任务；命中后调用 `auto_close_task` 自动关闭并记录 `auto_closed_date` 与 `auto_closed_reason`（支持人工一键撤销）。
3. **每日结构化日报生成**：汇总当日所有有效任务（含会议任务）与关联报告，生成兼顾“人读”与“AI 月底汇总”的日报。
4. **月底 / 阶段复盘**：通过 `POST /api/ai/monthly-summary`（支持 `executive` / `detailed` / `okr` 三种风格）按日期区间或单项目生成总结。

---

## 4. Worklog Studio HTTP API 契约（供后续接入参考）

> **说明**：当后续经运维批准为「工作记录」Bot 开通受控代理/通道后，Bot 通过该通道调用以下标准 JSON REST API，统一使用 `Authorization: Bearer <WORKLOG_API_TOKEN>`（**严禁将明文 Token 写入提示词、日志或共享工作区文件**）。

### 4.1 查询接口

| 方法与路径 | 用途 | 常用查询参数 |
|---|---|---|
| `GET /api/projects` | 获取项目列表与统计 | — |
| `GET /api/calendar` | 获取月度日历热力图与统计 | `month=YYYY-MM` |
| `GET /api/days` | 按条件筛选日报列表 | `from`, `to`, `project_id`, `source`, `status`, `q` |
| `GET /api/days/<YYYY-MM-DD>` | 获取某日完整详情（日报 + 任务 + 报告 + 统计） | — |
| `GET /api/tasks` | 跨日查询任务列表 | `date`, `from`, `to`, `project_id`, `source`, `status`, `q`, `limit` |
| `GET /api/open-tasks` | 获取全局未完成任务板（按 `blocked` / `in_progress` / `todo` 分组） | `project_id`, `status`, `source`, `q` |
| `GET /api/reports` | 查询工作记录报告库 | `project_id`, `date`, `from`, `to`, `task_id`, `q` |
| `GET /api/reports/<id>` | 获取单篇报告全文 | — |
| `GET /api/export` | 导出区间汇总（供 AI 复盘） | `from`, `to`, `project_id`, `format=ai_md\|human_md\|json`, `include_reports=1` |
| `GET /api/sync-status` | 查看最近同步运行状态与存储健康 | — |

### 4.2 写入与整理接口

| 方法与路径 | 用途 | 关键字段与注意事项 |
|---|---|---|
| `POST /api/tasks` | 新建单条任务 | `date`, `project_id`, `title`, `status`, `start_time`, `end_time`, `summary`, `outcome`, `tags`, `source`, `category` |
| `PATCH /api/tasks/<id>` | 修改任务标题/摘要/状态/项目/标签 | 更新后自动标记 `is_user_edited=1`，受防覆盖保护 |
| `DELETE /api/tasks/<id>` | 软删除任务（设墓碑） | 可选 `delete_reports=1` |
| `POST /api/microlog` | 单条随手记（支持同时挂载 1 份报告） | 会议任务写入首选接口；支持 `external_key` 幂等 |
| `POST /api/ingest` | 批量写入任务与报告并触发整理 | `mode`, `target_dates`, `tasks[]`, `reports[]`, `run_ai_refine` |
| `PUT /api/days/<YYYY-MM-DD>` | 写入/覆盖某日整理好的日报 | 传入 `title`, `overview`, `highlights[]`, `risks[]`, `next_steps[]`, `markdown`，标记 `is_edited=1` |
| `POST /api/days/<YYYY-MM-DD>/regenerate` | 触发服务端重新生成某日 AI 日报 | — |
| `POST /api/open-tasks/reconcile` | 触发跨日未完成任务 AI 核销 | `target_date`, `lookback_days`（1–90） |
| `POST /api/reports` / `PATCH` / `DELETE /api/reports/<id>` | 增改删工作记录专属报告 | `date`, `project_id`, `title`, `format`, `content`, `task_id` |
| `POST /api/ai/monthly-summary` | 生成区间/月底 AI 复盘 | `from`, `to`, `project_id`, `style=executive\|detailed\|okr` |

### 4.3 会议任务写入规范（与 `工作记录-AI提示词.md` 对齐）

- **归属原则**：仅将**一米六本人需推进/落地/实测**的事项建为任务；他人负责项只写入会议纪要报告正文，不建待办。
- **字段约定**：
  - `status`: `"todo"`
  - `start_time`: `""`，`end_time`: `""`（记 `0m`，不虚增当日工时）
  - `tags`: 首位强制为 `"会议内容"`，其后可附优先级如 `"P0"` / `"P1"` / `"P2"`
  - `source`: `"manual"` 或 `"bot"`
- **报告挂载**：同一场会议的完整结构化纪要只上传一次（挂载到第 1 条核心任务或独立调用 `POST /api/reports`），严禁每条任务重复上传。

---

## 5. 「工作记录」Bot 现状边界与后续接管方案

本节直接回应「工作记录」Bot 此前提出的三项核心疑问：

### 5.1 为什么 Bot 在当前环境找不到 `~/.local/bin/worklog` 且无法直连写入？

1. **运行节点不同**：
   - `~/.local/bin/worklog` 是安装在 **Lemer 公司 Mac 本机**上的 macOS 采集 CLI，负责读取 Mac 本机磁盘上的 Codex / Antigravity 数据库；
   - 「工作记录」Bot 运行在独立 Linux 服务器 `lemer-agent-ubuntu` 的低权限沙箱用户（`mausbot`）下，天然无法访问公司 Mac 本机文件。
2. **三层安全隔离限制（设计如此，禁止尝试绕过）**：
   - **文件系统隔离**：`dsh-team.service` 启用了 `ProtectHome=tmpfs` 与 `NoNewPrivileges=yes`，Bot 仅可读写自身工作区 `/home/ubuntu/.dsh-team/bot/workspace/` 等显式挂载目录；
   - **出站防火墙限制**：宿主机 `MAUSBOT-OUT` 规则默认拒绝 Bot 访问 Tailscale 网段（`100.64.0.0/10`）及所有内网私网段；
   - **Landlock 端口白名单**：Bot 的命令行子进程仅允许连接有限端口，无法直连 `lemer-server01` 上的 `worklog.service` 业务端口。
   - **凭据隔离**：Worklog Studio 的写入 Token 未下发到 Bot 沙箱内。

### 5.2 当前立即可执行 vs 需开通前置条件后执行

| 能力 | 当前状态 | 说明 |
|---|---|---|
| 接收会议录音/转写，校正 ASR 错词、区分角色、拆解待办清单与会议纪要 Markdown | ✅ **立即可做** | 在自身工作区 `/home/ubuntu/.dsh-team/bot/workspace/` 内完成整理并交付给 Lemer |
| 对 Lemer 导出的工作记录 Markdown / JSON 做周报、月报深度复盘与复核 | ✅ **立即可做** | 可结合 `GET /api/export` 导出文件做二次整理 |
| 直接采集 Mac 本机 Codex / Antigravity 日志 | ❌ **不支持（由 Mac `launchd` 永久负责）** | 跨机与公司本机隐私边界，不应由远端 Bot 反向抓取 |
| 直接读写 `lemer-server01` 上的 `/worklog/` 任务、日报、报告 | ⏳ **待宿主开通受控通道** | 需由运维批准并部署宿主侧受控代理/Broker（由宿主注入 Token，仅放行 Worklog API 路径，不暴露凭据且不破坏现有 Tailscale 防火墙隔离） |

### 5.3 后续接管整理的两种架构路线（待 Lemer 拍板）

- **路线 A（推荐 · 职责分层协作）**：
  - Mac `launchd` 继续负责每日 18:30 / 21:00 自动采集本机开发会话；
  - `worklog.service` 保留轻量兜底整理，保证基础日报稳定不断档；
  - 为「工作记录」Bot 开通受控 Broker / 代理访问 Worklog API 后，由它专门负责**会议纪要入库、人工交互修订、跨日待办复核、高阶周报/月报深度整理**（写回后自动带 `is_user_edited=1` 锁，不被自动任务覆盖）。
- **路线 B（Bot 全权接管整理层）**：
  - Mac `launchd` 改以 `--no-ai` 仅推送原始脱敏分段数据；
  - 关闭 `worklog.service` 内置精炼，由「工作记录」Bot 定时拉取当日原始任务，自行提炼标题/摘要/状态并 `PATCH /api/tasks/:id` + `PUT /api/days/:date` 写回（需额外配置定时触发、失败告警，并评估 Bot 所用模型的中文精炼稳定性）。
