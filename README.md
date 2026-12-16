# Worklog Studio

自托管个人工作记录、时段日报、嵌入式独立报告库与月底 AI 总结平台，挂载于现有门户路由 `/worklog/`（复用统一门户登录，与 `/bot/reports` 报告台彻底隔离）。

## 核心能力

- **双轨采集（防漏记 & 支持未闭环任务）**
  - **轨 A（实时主动微日志）**：通过本机 CLI `~/.local/bin/worklog log` 在 Codex / Antigravity 闭环小任务、推进阶段节点或处理杂项时实时记录并即时推送。
  - **轨 B（定时兜底扫描）**：通过 macOS `launchd` 每日 18:30 预同步 + 21:00 终版汇总（覆盖近 2 天，休眠唤醒自动补跑），自动解析本机 Codex SQLite 与 Antigravity 会话日志/产出文档，补全遗漏与未闭环任务，并自动脱敏凭据。
- **高交互 Web 界面（`/worklog/`）**
  - 每日时段甘特/时间轴视图 + 月度热力日历 + 在线增删改日报、任务与嵌入式报告；
  - 人工编辑防覆盖（`is_user_edited`）与删除防复活（`is_deleted` 软墓碑）；
  - 项目分类管理（默认预置 `TK发布排班台`、`andsee`、`NGSProxy`、`case`、`杂项`，支持自定义增删改）；
  - 独立报告库（支持 Markdown 实时分屏预览编辑、HTML 沙箱预览、本地 `.md`/`.html` 上传）；
  - 月底 AI 总结工坊（支持导出 AI 专用结构化 Markdown / 人类可读版 / JSON，并支持一键调用服务端 AI 路由生成月度复盘）。
- **自动化运维与缓存清理**
  - 服务端 `systemd --user` 每日 04:15 自动执行 SQLite 增量备份轮转、过期缓存清理与 WAL 收缩（`worklog-cleanup.timer`）；
  - 本机 macOS `launchd` 每周自动清理过期本地同步缓存，同时保留未推送离线队列。

## 常用本机 CLI 命令

```bash
# 查看配置、本机数据源与服务端连通状态
worklog status

# 手动登记一条时段任务（支持重复传 --report 嵌入多份报告）
worklog log \
  --source manual \
  --project "TK发布排班台" \
  --start 14:00 --end 15:30 \
  --status done \
  --category optimize \
  --title "优化任务调度逻辑" \
  --summary "完成核心模块改造与单测验证" \
  --outcome "接口延迟下降 40%"

# 手动触发当日同步（默认开启 AI 提炼）
worklog sync --days 1

# 按日期区间回填历史任务
worklog backfill --from 2026-12-01 --to 2026-12-14

# 手动触发本机 + 服务端缓存与过期备份清理
worklog cleanup
```

## 目录结构

- `backend/`：零第三方依赖 Python 3.12 服务端（SQLite WAL + REST API + AI 摘要/降级 + 导出 + 缓存清理）
- `frontend/`：零外部 CDN 依赖高交互 SPA 前端（深色/浅色双主题 + XSS 安全 Markdown 渲染 + HTML 沙箱预览）
- `collector/`：macOS 双轨采集器、敏感信息脱敏器、项目分类器、`worklog` CLI 与 `launchd` 安装器
- `deploy/`：`systemd --user` 服务/定时清理单元与 Caddy 路由模板
- `prompts/`：可直接发送给 Codex 与 Antigravity 的自动登记提示词模板
