# Daily Check-in System / 每日自动签到系统

## 中文说明

这是一个本地运行的龙湖每日签到自动化项目。当前实现走 API replay 路线：先查询签到状态，未签到时再调用签到动作接口，之后再次查询状态做确认。

项目只面向个人账号的低频日常自动化。不要用于批量账号、高频请求、绕过验证码、短信、人脸等验证流程。

## 当前能力

- 从 HAR 中提取可重放请求。
- 手动重放接口请求，便于验证 token/cookie 是否仍有效。
- 每日签到前先调用 `page-info` 检查当天状态。
- 已签到时跳过 `clock`，避免重复动作。
- 未签到时调用 `clock`，然后再次检查状态。
- 通过 cron 每天定时执行。
- watchdog 每小时检查当天主任务是否执行，错过时补跑一次。
- 使用本地 state 文件避免重复通知。

## 目录结构

```text
daily-checkin-system/
  cron/                         # crontab template
  scripts/                      # runnable Python and shell scripts
  tests/                        # unit tests
  daily-runbook.md              # detailed operation runbook
  design-doc.md                 # design notes
  operation-log-*.md            # historical operation logs
  README.md                     # human-facing overview
  AGENTS.md                     # agent-facing maintenance notes
```

## 敏感文件

真实 HAR、cookie、token、风控参数都不应该进入仓库。

默认使用的敏感输入放在本机忽略目录 `proxy_data/`：

```text
proxy_data/longfor-clock-request.json
proxy_data/longfor-page-info-request.json
```

这些文件来自真实抓包，包含登录态。重新抓包或刷新登录态后，重新提取这两个文件即可。

## 环境要求

- macOS
- Python 3.10+
- 系统 `cron`
- 可选：Proxyman 或其他抓包工具，用于重新导出 HAR

当前脚本只使用 Python 标准库，不需要安装第三方依赖。

## 快速开始

先从 HAR 提取签到动作请求：

```bash
python3 scripts/extract_har_request.py /path/to/before-and-after-signin.har \
  --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock \
  --include-secrets \
  --output proxy_data/longfor-clock-request.json
```

再提取签到状态查询请求：

```bash
python3 scripts/extract_har_request.py /path/to/before-and-after-signin.har \
  --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/page-info \
  --include-secrets \
  --output proxy_data/longfor-page-info-request.json
```

手动执行一次完整流程：

```bash
scripts/run_longfor_checkin.sh
```

预期结果之一：

```text
precheck: HTTP 200 code=0000 date=2026-04-28 sign_status=20 received_rewards=1
already signed; skip clock
```

如果当天未签到，脚本会调用 `clock`，然后执行 postcheck。

## 安装 cron

`cron/` 目录是本地配置目录，默认不会上传到 Git，因为 crontab 通常包含机器上的绝对路径。

安装或更新当前用户 crontab：

```bash
crontab cron/longfor-checkin.cron
```

检查当前配置：

```bash
crontab -l
```

当前模板包含两个任务：

- 每天 `09:10` 执行主签到任务。
- 每天 `10:20-23:20` 每小时执行 watchdog，检查当天主任务是否运行过。

如果仓库目录移动过，先确认 `cron/longfor-checkin.cron` 里的脚本路径指向当前本机目录，再执行 `crontab cron/longfor-checkin.cron`。脚本本身已经支持按自身位置定位项目目录。

## 测试

```bash
python3 -m unittest discover -s tests
```

## 日志和状态

主任务日志按天保存，默认保留最近 7 天：

```bash
tail -100 var/logs/longfor-checkin-$(date +%F).log
```

watchdog 日志：

```bash
tail -100 /tmp/longfor-checkin-watchdog.log
```

运行状态文件：

```text
var/longfor-checkin-state.json
```

`var/` 是运行态目录，已在 `.gitignore` 中忽略。

## 常见问题

### 报 token、未授权或风控错误

先手动打开小程序刷新登录态，再重新导出 HAR，并重新生成 `proxy_data/longfor-clock-request.json` 和 `proxy_data/longfor-page-info-request.json`。

### 报 TLS 证书错误

如果请求经过 Proxyman 或公司代理，Python 可能不信任代理证书。短期验证可以使用 `--insecure`，长期建议导出代理根证书并通过 `--ca-file /path/to/ca.pem` 指定。

### cron 没执行

检查：

```bash
crontab -l
tail -100 var/logs/longfor-checkin-$(date +%F).log
tail -100 /tmp/longfor-checkin-watchdog.log
```

如果电脑在主任务时间休眠，watchdog 会在当天后续时段补跑。

## English

This is a local Longfor daily check-in automation project. The current implementation uses API replay: it checks the current sign-in status first, calls the sign-in action only when needed, then verifies the result with another status query.

This project is intended only for low-frequency automation of a personal account. Do not use it for bulk accounts, high-frequency requests, or bypassing verification flows such as CAPTCHA, SMS, or face verification.

## Features

- Extract replayable requests from a HAR file.
- Replay captured requests manually to validate token/cookie freshness.
- Check daily status through `page-info` before signing in.
- Skip `clock` when the account is already signed in.
- Call `clock` only when the account is not signed in, then run a postcheck.
- Run daily through cron.
- Use a watchdog job to detect missed daily runs and execute one catch-up run.
- Store local runtime state to avoid duplicate notifications.

## Repository Layout

```text
daily-checkin-system/
  cron/                         # crontab template
  scripts/                      # runnable Python and shell scripts
  tests/                        # unit tests
  daily-runbook.md              # detailed operation runbook
  design-doc.md                 # design notes
  operation-log-*.md            # historical operation logs
  README.md                     # human-facing overview
  AGENTS.md                     # agent-facing maintenance notes
```

## Sensitive Files

Real HAR files, cookies, tokens, and risk-control parameters must not be committed.

By default, sensitive replay inputs are stored under the local ignored `proxy_data/` directory:

```text
proxy_data/longfor-clock-request.json
proxy_data/longfor-page-info-request.json
```

These files are derived from real captured traffic and contain login state. When the login state expires, capture a fresh HAR and regenerate both files.

## Requirements

- macOS
- Python 3.10+
- System `cron`
- Optional: Proxyman or another proxy tool for exporting HAR files

The scripts use only the Python standard library. No third-party Python packages are required.

## Quick Start

Extract the sign-in action request from a HAR file:

```bash
python3 scripts/extract_har_request.py /path/to/before-and-after-signin.har \
  --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock \
  --include-secrets \
  --output proxy_data/longfor-clock-request.json
```

Extract the status query request:

```bash
python3 scripts/extract_har_request.py /path/to/before-and-after-signin.har \
  --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/page-info \
  --include-secrets \
  --output proxy_data/longfor-page-info-request.json
```

Run the full flow manually:

```bash
scripts/run_longfor_checkin.sh
```

One expected result when the account is already signed in:

```text
precheck: HTTP 200 code=0000 date=2026-04-28 sign_status=20 received_rewards=1
already signed; skip clock
```

If the account is not signed in yet, the script calls `clock` and then runs a postcheck.

## Install Cron

The `cron/` directory is local-only and ignored by Git because crontabs usually contain machine-specific absolute paths.

Install or update the current user's crontab:

```bash
crontab cron/longfor-checkin.cron
```

Verify the installed jobs:

```bash
crontab -l
```

The template contains two jobs:

- Main check-in job at `09:10` every day.
- Watchdog job every hour from `10:20` to `23:20` to catch up if the main job did not run.

If the repository has moved, confirm that the script paths in `cron/longfor-checkin.cron` point to the current local directory before running `crontab cron/longfor-checkin.cron`. The shell scripts themselves already locate the project directory from their own path.

## Tests

```bash
python3 -m unittest discover -s tests
```

## Logs and State

Main job logs are written per day. By default, the latest 7 days are retained:

```bash
tail -100 var/logs/longfor-checkin-$(date +%F).log
```

Watchdog log:

```bash
tail -100 /tmp/longfor-checkin-watchdog.log
```

Runtime state file:

```text
var/longfor-checkin-state.json
```

`var/` is runtime state and is ignored by `.gitignore`.

## Troubleshooting

### Token, unauthorized, or risk-control errors

Open the Mini Program manually to refresh the login state, export a fresh HAR, then regenerate `proxy_data/longfor-clock-request.json` and `proxy_data/longfor-page-info-request.json`.

### TLS certificate errors

If traffic goes through Proxyman or a corporate proxy, Python may not trust the proxy certificate. For short-term validation you can use `--insecure`; for long-term usage, export the proxy root certificate and pass it through `--ca-file /path/to/ca.pem`.

### Cron did not run

Check:

```bash
crontab -l
tail -100 var/logs/longfor-checkin-$(date +%F).log
tail -100 /tmp/longfor-checkin-watchdog.log
```

If the machine was asleep at the main job time, the watchdog should run a catch-up job later on the same day.
