# AGENTS.md — Worklog Studio & LEMER // WORKSPACE 工程交接指南

> 本文档面向**在新电脑或新会话中接手维护的 AI Agent 与开发者**。  
> 读完本文档即可掌握完整仓库结构、线上部署拓扑、换机一键装机流程、门户统一视觉规范与高频运维禁忌。

---

## 1. 仓库组件地图

```text
worklog-studio/
├── AGENTS.md                       # 本文件：工程交接与运维总指南
├── SPEC.md                         # Worklog Studio 架构、SQLite Schema 与 API 规范
├── README.md                       # 项目概览与使用说明
├── backend/                        # 服务端（Python 3 标准库零外部依赖）
│   ├── config.py                   # 环境变量配置解析（数据目录、端口、Token 文件、模型路由）
│   ├── db.py                       # SQLite WAL 持久化、幂等入库、is_user_edited 锁与软删除墓碑
│   ├── summarizer.py               # 内置 AI 精炼管线（任务精炼、跨日核销、日报、月底复盘）
│   ├── exporter.py                 # ai_md / human_md / json 多格式导出
│   ├── cleanup.py                  # 过期缓存/旧备份清理与 SQLite WAL checkpoint
│   ├── server.py                   # HTTP 服务、/worklog 前缀剥离、静态资源 ETag/缓存、CSP 沙箱
│   └── tests/test_backend.py       # 后端单测与 HTTP 集成测试（12 用例）
├── frontend/                       # Worklog Studio 单页应用（0% GPU，纯原生 HTML/CSS/JS）
│   ├── index.html                  # 静态阻塞样式 + 防 FOUC 兜底 + 主题同步脚本
│   ├── styles.css                  # LEMER // WORKSPACE Architectural Quartz 样式系统
│   ├── markdown.js                 # 安全 Markdown 渲染器
│   └── app.js                      # 待完成任务看板 / 日报时间轴 / 项目看板 / 报告库 / AI 复盘
├── collector/                      # 本机双轨采集器与 macOS launchd 安装器
│   ├── worklog_cli.py              # CLI 入口（init-config / log / sync / backfill / status / cleanup）
│   ├── sync_client.py              # Track A + B 合并去重、Tailscale 绕过系统代理直连、离线补推队列
│   ├── classifier.py               # 五大项目分类与任务类别识别
│   ├── sanitizer.py                # 凭据/密钥/代理串上传前强脱敏
│   ├── install_launchd.py          # 将 collector 同步到 ~/.worklog-studio/runtime/ 并安装 launchd
│   ├── parsers/                    # Codex / Antigravity / Microlog 解析器与状态推断
│   └── tests/test_collector.py     # 采集器单测（10 用例）
├── deploy/                         # lemer-server01 systemd 与 Caddy 配置模板
├── portal-theme/                   # 主路由站 7 页统一 UI 设计规范与已部署模板
│   ├── DESIGN-SYSTEM.md            # 霜雾白 / 虹彩黑双主题规范、跨页同步键与动效守则
│   ├── index.html                  # 主路由页（唯一含低功耗 WebGL2 光场 + 一键纯静态开关）
│   ├── tasks.html / reports.html / report-view.html / files.html
│   └── reading.css / reading.js / portal_adapter.py
├── prompts/                        # Track A 随手记提示词与会议纪要录入 SOP
└── docs/
    └── worklog-collector-and-organizer-handoff.md  # 给团队 Bot / 协作者的架构与 API 交接文档
```

---

## 2. 线上部署拓扑（`lemer-server01`）

### 2.1 Worklog Studio 服务
- **部署目录**：`/home/ubuntu/worklog-service/`
  - `app/`：同步 `backend/` 与 `frontend/`
  - `data/`：`worklog.db`（WAL 模式）、`backups/`、`cache/`
  - `worklog.env`：运行期环境变量（如 `WORKLOG_BIND_HOSTS`、`WORKLOG_PORT`、`WORKLOG_LLM_URL`、`WORKLOG_LLM_MODEL=group/work,group/light`，**不入库**）
  - `api_token.txt`：Bearer Token 文件（`chmod 600`，**不入库**）
- **服务托管**（`systemd --user`）：
  - `worklog.service`（常驻服务）
  - `worklog-cleanup.timer` / `worklog-cleanup.service`（每日 `04:15` 自动备份、清理过期缓存与 WAL checkpoint）
- **反向代理与门户入口**：
  - Caddy 路由配置位于 `/etc/caddy/domains/omb-domain.caddy`（`/worklog` 308 跳转 `/worklog/`，`/worklog/*` 转发至上游，由门户 `lemer-id` `forward_auth` 保护）
  - 主路由卡片配置位于 `/home/ubuntu/.config/omb-portal/apps.json`
  - **重要运维禁忌**：服务器 `/etc/caddy/Caddyfile` 启用了 `admin off`，执行 `systemctl reload caddy` 会失败；修改 Caddy 配置后必须先校验再重启：
    ```bash
    sudo caddy validate --config /etc/caddy/Caddyfile && sudo systemctl restart caddy
    ```

### 2.2 日常更新服务端代码步骤
1. 本地先跑测试通过：
   ```bash
   python3 -m unittest discover -s backend/tests -v
   python3 -m unittest discover -s collector/tests -v
   ```
2. 同步 `backend/` 与 `frontend/` 至 `lemer-server01:/home/ubuntu/worklog-service/app/`（排除 `__pycache__`、`tests`），重启 `systemctl --user restart worklog.service`；
3. 若修改了 `frontend/styles.css` 或 `.js`，顺手递增 `frontend/index.html` 中资源查询版本号 `?v=...`，确保浏览器立即刷新缓存；
4. 验证服务状态 `systemctl --user is-active worklog.service` 及 `/worklog/`、`/worklog/assets/styles.css` 响应头。

### 2.3 主路由 7 页统一 UI 约束（`portal-theme/`）
- **覆盖页面**：主路由（`/`）、工作记录（`/worklog/`）、任务中心（`/bot/tasks`）、报告台（`/bot/reports` & `/bot/reports/view`）、知藏精选（`/zhicang/knowledge`）、AI 学习（`/learn`）、文件（`/files`）。
- **默认主题与持久化**：默认浅色「霜雾白」（`data-theme="light"`），可切深色「虹彩黑」（`data-theme="dark"`）；所有页面必须同步读写 4 个键：`lemer_theme`、`portal_theme`、`lemer-theme`、`worklog_theme`，并尊重 `lemer_static_mode === '1'`（`html.is-static`）。
- **性能守则**：全站仅主路由 `/` 保留一处低功耗 WebGL2 光场（切后台自动暂停 + 提供纯静态开关）；其余所有功能子页必须保持 **100% 静态（0% GPU）**。
- **顶部操作栏规范**：主题切换仅保留图标不带文字，右侧固定 GitHub 图标链接 `https://github.com/Lemer-Ackerman`；页面不加冗余说明文案与 emoji。

---

## 3. 新电脑（macOS）一键接手与装机流程

换到新 Mac 后，按以下 4 步即可恢复全自动采集与本地开发：

1. **克隆仓库**
   ```bash
   git clone https://github.com/Lemer-Ackerman/worklog-studio.git
   cd worklog-studio
   ```
2. **初始化本机采集配置**（填入 `lemer-server01` Tailscale 地址与服务端 `api_token.txt` 中的 Token，权限自动 `chmod 600`）
   ```bash
   python3 collector/worklog_cli.py init-config \
     --server-url "http://<lemer-server01-tailscale-ip>:<port>" \
     --token "<WORKLOG_API_TOKEN>"
   ```
3. **安装 TCC 安全的运行时与 `launchd` 定时任务**
   ```bash
   python3 collector/install_launchd.py --apply
   ```
   > **关键设计**：macOS TCC 会拦截后台 `launchd` 进程读取 `~/Documents/` 下的脚本（`Operation not permitted`）。`install_launchd.py --apply` 会自动将 `collector/` 同步到 `~/.worklog-studio/runtime/collector/`，并将 `~/.local/bin/worklog` 及 3 个 LaunchAgent（18:30 预同步、21:00 终版+2天补抓、周日 03:30 清理）指向该目录。**每次修改 `collector/` 代码后，重新运行一次 `install_launchd.py --apply` 即可刷新运行时副本。**
4. **验收自检**
   ```bash
   ~/.local/bin/worklog status
   launchctl kickstart -k gui/$(id -u)/com.lemer.worklog.cleanup
   cat ~/.worklog-studio/logs/cleanup.log
   cat ~/.worklog-studio/logs/cleanup.err.log   # 应为空
   ```

---

## 4. 关键机制与开发红线

- **代理绕过**：macOS `urllib` 默认继承系统代理，访问 Tailscale 网段会超时；`collector/sync_client.py` 已对 Tailscale CGNAT（`100.64.0.0/10`）及内网地址显式绕过代理，修改网络请求时切勿移除。
- **防覆盖保护**：网页端或 `PATCH/PUT` 修改过的任务（`is_user_edited=1`）和日报（`is_edited=1`）不会被后续自动 `ingest` 覆盖；软删除条目（`is_deleted=1`）不会被自动复活。
- **反 FOUC 机制**：`frontend/index.html` 使用原生阻塞 `<link rel="stylesheet">` + 首屏 `body { visibility: hidden; }`（`styles.css` 设 `visibility: visible` 并在 `<link onerror>` 兜底），严禁改回 JS 动态创建 `<link>`。
- **提交与发布自查**：推送任何提交前必须确保代码、配置模板与文档中**零明文 Token/密钥、零硬编码本机开发地址/端口、零上游模型厂商内部名称暴露**；私人会议纪要文件 `docs/meeting-*.md` 由 `.gitignore` 忽略，禁止入库。
