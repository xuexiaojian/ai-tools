---
title: 每日自动签到运行手册
date: 2026-04-27
last_updated: 2026-04-28
status: draft
tags:
  - runbook
  - api-replay
  - daily-checkin
---

# 每日自动签到运行手册

## 当前判断

`/lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock` 已验证是可重放的签到动作接口。

当前实测结果：

- `2026-04-27 22:27 CST`：当天已签到后重复调用，返回 `is_popup=0`，确认幂等。
- `2026-04-28 21:57 CST`：未手动签到前，使用 `2026-04-27` 抓包提取的请求直接重放，返回 `is_popup=1` 和 `reward_num=5`。
- `2026-04-28 21:58 CST`：再次调用同一 `clock` 请求，返回 `is_popup=0`，确认不会重复发奖。
- `2026-04-28` 的 `page-info` 查询确认当天 `sign_status=20`，`day_received_rewards` 包含 `reward_num=5`。

结论：当前 token/cookie 至少已跨 1 天可用，可以进入定时任务阶段；后续仍需观察更长周期的 token、风控 token 和活动参数有效期。

已观察到的动作链路：

1. `page-info` 查询点击前状态。
2. `clock` 点击“去签到”后触发奖励。
3. `page-info` 查询点击后状态。

点击前后状态变化：

- 点击前：`day_received_rewards = []`
- 点击后：`day_received_rewards` 出现本次奖励
- 点击前：当天 `sign_status = 10`
- 点击后：当天 `sign_status = 20`

## 第一步：从 HAR 提取可重放请求

把真实 token/cookie 写到本机忽略目录 `proxy_data/`：

```bash
python3 scripts/extract_har_request.py /path/to/before-and-after-signin.har \
  --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock \
  --include-secrets \
  --output proxy_data/longfor-clock-request.json
```

不要把 `proxy_data/longfor-clock-request.json` 放进仓库。它包含登录态和风控 token。

## 第二步：手动重放验证

先执行一次真实重放：

```bash
python3 scripts/replay_request.py proxy_data/longfor-clock-request.json
```

如果本机 Python 报 TLS 证书错误，例如 `CERTIFICATE_VERIFY_FAILED`，短期验证可以加：

```bash
python3 scripts/replay_request.py proxy_data/longfor-clock-request.json --insecure
```

`--insecure` 只适合本地短期验证。它会跳过服务端证书校验，不适合长期自动任务。

已签到状态下的幂等响应示例：

```text
HTTP 200
{"code":"0000","message":"","data":{"is_popup":0,"current_date_time":"1777300014575"}}
```

解释：

- 请求可以成功重放。
- 当天已经签到过，所以 `is_popup=0`，没有再次返回 `reward_info`。
- 这是合理的幂等表现。

未签到状态下的成功响应示例：

```text
HTTP 200
{"code":"0000","message":"","data":{"is_popup":1,"reward_info":[{"reward_type":20,"reward_num":5.0000,"sign_type":10}],"current_date_time":"1777384645928"}}
```

解释：

- `is_popup=1` 表示本次触发了签到成功弹窗/奖励。
- `reward_info` 返回本次奖励，当前样例是 `5` 成长值。
- 随后再次调用返回 `is_popup=0`，说明接口有幂等保护。

## 使用 CA 文件处理 TLS 校验

长期更推荐导出并使用当前代理或公司网络的根证书，然后用：

```bash
python3 scripts/replay_request.py proxy_data/longfor-clock-request.json --ca-file /path/to/ca.pem
```

### 方式一：使用 Proxyman 证书

适用于你还开着 Proxyman，或者网络请求会经过 Proxyman HTTPS 解密代理的情况。

操作步骤：

1. 打开 Proxyman。
2. 在菜单里找到 `Certificate` 或 `Install Certificate` 相关入口。
3. 导出 Proxyman 根证书，保存为 PEM 格式，例如：

```text
/tmp/proxyman-ca.pem
```

4. 用 CA 文件执行：

```bash
python3 scripts/replay_request.py proxy_data/longfor-clock-request.json --ca-file /tmp/proxyman-ca.pem
```

如果 Proxyman 只导出 `.cer`，可先转成 PEM：

```bash
openssl x509 -inform DER -in /path/to/proxyman-ca.cer -out /tmp/proxyman-ca.pem
```

### 方式二：从 macOS Keychain 导出证书

适用于证书已经安装在系统钥匙串里，但 Python 默认不信任。

操作步骤：

1. 打开 `Keychain Access`。
2. 搜索 Proxyman 或公司代理证书名称。
3. 找到根证书后右键导出，格式选 `.cer`。
4. 转成 PEM：

```bash
openssl x509 -inform DER -in /path/to/proxy-ca.cer -out /tmp/proxy-ca.pem
```

5. 用 CA 文件执行：

```bash
python3 scripts/replay_request.py proxy_data/longfor-clock-request.json --ca-file /tmp/proxy-ca.pem
```

### 方式三：不走代理

如果重放请求不需要经过 Proxyman，也可以关闭系统代理或关闭 Proxyman 捕获，再直接执行：

```bash
python3 scripts/replay_request.py proxy_data/longfor-clock-request.json
```

如果此时不再报 `CERTIFICATE_VERIFY_FAILED`，说明之前的证书问题来自代理链路。

预期之一：

- 返回“已签到”类语义，说明接口有幂等保护。
- 返回 `code = "0000"` 但不再重复发奖励，仍可接受。
- 返回 token/风控/未授权错误，说明当天 token 已经失效或缺少必要上下文。

## 第三步：查询签到状态

可选地提取 `page-info` 请求确认当天状态：

```bash
python3 scripts/extract_har_request.py /path/to/before-and-after-signin.har \
  --path /lmarketing-task-api-mvc-prod/openapi/task/v1/signature/page-info \
  --include-secrets \
  --output proxy_data/longfor-page-info-request.json

python3 scripts/replay_request.py proxy_data/longfor-page-info-request.json
```

`2026-04-28` 实测关键字段：

```text
day_received_rewards: reward_num=5, sign_type=10
seven_days_signs[0]: sign_year=2026, sign_month=4, sign_day=28, sign_status=20
```

如果后续某天失败：

- 先手动打开小程序刷新登录态。
- 再重新导出 HAR 并提取新的 `proxy_data/longfor-clock-request.json`。
- 若每次都需要刷新 token，则 API 回放只能半自动，长期应切到 UI 自动化路线。

## 第四步：配置 cron

已完成跨天成功验证，可以配置定时任务。

当前仓库已提供 wrapper 脚本：

```bash
scripts/run_longfor_checkin.sh
```

它会：

- 检查 `proxy_data/longfor-clock-request.json` 和 `proxy_data/longfor-page-info-request.json` 是否存在。
- 进入项目目录。
- 执行 `scripts/longfor_checkin.py`。
- 先调用 `page-info` 检查当天状态。
- 如果已签到，跳过 `clock`。
- 如果未签到，调用 `clock` 后再次调用 `page-info` 复查。
- 在日志中输出开始和结束时间。

当前 crontab 模板在：

```text
cron/longfor-checkin.cron
```

安装或更新 crontab：

```bash
crontab cron/longfor-checkin.cron
```

检查当前 crontab：

```bash
crontab -l
```

每天早上 09:10 执行：

```cron
10 9 * * * /bin/sh "/absolute/path/to/daily-checkin-system/scripts/run_longfor_checkin.sh" >> /dev/null 2>&1
```

建议不要把执行时间设在 00:00，避免活动系统跨日结算延迟。推荐 `08:00-10:00`。

另有一个 watchdog 任务，从 `10:20` 到 `23:20` 每小时检查一次主任务是否已在当天执行：

```cron
20 10-23 * * * "/absolute/path/to/daily-checkin-system/scripts/check_longfor_cron_health.sh" >> /tmp/longfor-checkin-watchdog.log 2>&1
```

watchdog 只检查本地状态文件和日志：

- 状态文件：`var/longfor-checkin-state.json`
- 主任务日志：`var/logs/longfor-checkin-YYYY-MM-DD.log`
- watchdog 日志：`/tmp/longfor-checkin-watchdog.log`

如果当天主任务没有执行，watchdog 会调用同一个 `scripts/run_longfor_checkin.sh` 补跑一次。补跑仍然会先 `page-info` 检查，已签到则跳过 `clock`。

手动检查定时任务逻辑：

```bash
scripts/run_longfor_checkin.sh
```

已签到时的预期日志：

```text
precheck: HTTP 200 code=0000 date=2026-04-28 sign_status=20 received_rewards=1
already signed; skip clock
```

手动检查 watchdog：

```bash
scripts/check_longfor_cron_health.sh
```

如果今天主任务已经执行，预期输出：

```text
main check-in job already ran today; no catch-up needed
```

## 失败处理

如果 cron 失败，先看：

```bash
tail -100 var/logs/longfor-checkin-$(date +%F).log
tail -100 /tmp/longfor-checkin-watchdog.log
```

常见原因：

- token/cookie 过期。
- 风控 token 失效。
- 活动接口或 `activity_no` 变化。
- 当天已经通过其他龙湖客户端签到。

## 安全约束

- 只用于自己的账号。
- 不自动处理验证码、短信、人脸等高风险验证。
- 不批量化、不高频调用。
- HAR 和 `proxy_data/longfor-clock-request.json` 都视为敏感文件。
