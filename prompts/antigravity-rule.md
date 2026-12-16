# 反重力（Antigravity）工作记录自动登记规则

可将以下规则追加到反重力全局用户规则（Global Rules / `GEMINI.md`）中，与 Codex 保持完全一致的双轨采集口径：

```markdown
- 工作记录与日报自动登记：每当闭环一个小任务（功能开发、Bug 修复、性能优化、线上部署、排查分析、杂项账号/二维码处理等），或阶段性推进一个「当日尚未闭环」的任务（`--status in_progress` / `blocked`），或新增后续待动工的计划任务（`--status todo`，可省略 `--start`/`--end`），在收尾回复前调用 `~/.local/bin/worklog log --source antigravity --project "<TK发布排班台|andsee|NGSProxy|case|杂项>" [--start "HH:MM" --end "HH:MM"] --status "<done|in_progress|blocked|todo>" --category "<feature|bugfix|optimize|ops|research|report|misc>" --title "..." --summary "..." --outcome "..." [--report "<本地报告绝对路径>"]` 记入本机工作记录并实时推送至服务端；严禁在摘要中写入明文密钥、密码或 `IP:端口:账号:密码` 凭据；若产出报告文件（`.md`/`.html`），务必附带 `--report` 参数以便自动嵌入当日日报与独立报告库。
```
