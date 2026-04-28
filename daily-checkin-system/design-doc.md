---
title: 每日自动签到系统技术方案
date: 2026-04-21
last_updated: 2026-04-28
status: implemented
tags:
  - design
  - automation
  - api-replay
  - daily-checkin
aliases:
  - daily-checkin-design
---

# 每日自动签到系统技术方案

> [!note]
> 本文已按当前实际实现更新。早期设计曾把 Android UI 自动化作为首期主方案，但龙湖签到接口已通过跨天回放验证，因此当前落地方案切换为 **API replay + cron + watchdog**。

> [!info]
> 抓包步骤、实测响应和运行操作细节见 [[api-replay-poc-guide]] 与 [[daily-runbook]]。本文只描述当前系统设计、选型边界和后续演进判断。

## 1. 需求摘要

- 目标：实现一个无独立图形界面的自动化程序，按日执行微信小程序签到。
- 当前落地场景：龙湖天街小程序每日签到。
- 当前执行方式：复用真实抓包得到的请求，在本地定时回放。
- 输出结果：每日签到成功/失败状态、关键日志、本地状态文件、必要时的 macOS 通知。
- 安全边界：仅用于个人账号，不做批量化、不高频调用、不自动处理验证码、短信、人脸等高风险验证。

## 2. 当前实测结论

龙湖签到链路中，`/lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock` 已验证是可重放的签到动作接口。

已验证事实：

- `page-info` 可用于查询当天签到状态。
- `clock` 可触发签到动作。
- 当天已签到后重复调用 `clock` 返回已处理状态，不会重复发奖。
- 使用前一天抓包得到的请求，次日未手动签到前直接回放成功。
- `page-info` 中当天 `sign_status=20` 或 `day_received_rewards` 非空，可作为已签到判断依据。

当前判断：

- 对龙湖当前活动，API replay 路线已经满足首期自动化目标。
- token/cookie 和风控 token 的长期有效期仍需继续观察。
- 一旦登录态或风控参数频繁失效，系统会退化为“半自动刷新抓包 + 自动执行”，再考虑切换到 UI 自动化。

## 3. 设计原则

- 优先保持系统小而可排查，不引入后台服务和数据库。
- 签到前先查询状态，已签到时不调用动作接口。
- 敏感登录态只放在仓库外，本仓库只保存脱敏工具和通用逻辑。
- 本地配置与历史 session 文档可保留机器路径，但必须通过 `.gitignore` 排除。
- 定时任务只负责触发，业务幂等由 `page-info` 预检查和服务端幂等共同保证。
- 失败时优先通知人工刷新登录态，不尝试绕过验证码或风控验证。

## 4. 技术路线对比

| 方案 | 核心思路 | 当前可行性 | 维护成本 | 风险 | 当前结论 |
| --- | --- | --- | --- | --- | --- |
| A. API 回放 | 抓包后保存可重放请求，本地定时调用接口 | 已验证 | 中 | 登录态、风控 token、活动参数失效 | 当前主方案 |
| B. Android UI 自动化 | 通过 Android 设备驱动微信完成真实点击 | 可行但未实现 | 中高 | UI 变化、设备稳定性、OCR 误点 | 备选方案 |
| C. macOS 桌面 UI 自动化 | 驱动 Mac 微信或桌面窗口点击 | 未实现 | 高 | 前台窗口、辅助功能权限、桌面版小程序差异 | 低优先级备选 |
| D. iPhone 真机 UI 自动化 | Appium/XCUITest 驱动 iPhone 微信 | 可行但复杂 | 高 | 签名、WDA、开发者模式、系统限制 | 不作为首期方案 |
| E. 混合方案 | 日常 API replay，失效后 UI 自动化刷新或补偿 | 未来可做 | 高 | 两套系统都要维护 | 二期再评估 |

补充判断：

- 浏览器自动化不适合当前问题，因为微信小程序不是标准网页运行环境。
- 微信开发者工具也不适合第三方线上小程序的个人签到自动化。
- `autosign` 类项目说明接口回放对部分小程序可行，但也证明登录态和请求参数维护是主要成本。

## 5. 推荐技术选型

### 5.1 当前最终选型

当前实际选型是：

- 编程语言：`Python 3`
- HTTP 执行：Python 标准库 `urllib`
- 请求来源：从 HAR 提取出的 replay request JSON
- 请求存放：仓库外 `/tmp/longfor-clock-request.json` 和 `/tmp/longfor-page-info-request.json`
- 调度方式：系统 `cron`
- 主执行入口：`scripts/run_longfor_checkin.sh`
- 业务执行器：`scripts/longfor_checkin.py`
- 请求重放工具：`scripts/replay_request.py`
- HAR 提取工具：`scripts/extract_har_request.py`
- watchdog：`scripts/watch_longfor_cron.py` + `scripts/check_longfor_cron_health.sh`
- 状态文件：`var/longfor-checkin-state.json`
- 日志：`/tmp/longfor-checkin.log` 和 `/tmp/longfor-checkin-watchdog.log`
- 通知：可选 macOS notification，通过 `osascript` 调用
- 测试：`unittest`

当前明确不使用：

- 不使用 `adb`、`uiautomator2`、`Appium`。
- 不使用 OCR、截图归档或设备控制层。
- 不使用 `SQLite`，只用一个本地 JSON state 文件。
- 不使用 `YAML` 场景配置，当前只有一个固定 Longfor 场景。
- 不引入 `requests` 或 `httpx`，避免额外依赖。

### 5.2 选择理由

1. 已经用真实请求验证跨天可重放，API replay 能满足当前场景。
2. 相比 UI 自动化，不需要准备 Android/iPhone 设备，不依赖前台窗口。
3. 执行链路短，只有本地脚本、`cron`、两个请求 JSON 和日志文件。
4. 签到前先查状态，减少对动作接口的调用，行为更可控。
5. 脚本只依赖 Python 标准库，更适合长期放在个人机器上跑。

### 5.3 主要代价

- 需要手动抓包并维护登录态。
- token/cookie 或风控 token 过期后，需要人工刷新小程序登录态并重新导出 HAR。
- 活动接口、`activity_no` 或响应结构变化时，需要重新分析请求。
- 该方案对每个小程序都需要单独验证，不能天然泛化。

## 6. 当前系统架构

```mermaid
flowchart LR
    A[手动抓包 HAR] --> B[extract_har_request.py]
    B --> C[/tmp/longfor-page-info-request.json]
    B --> D[/tmp/longfor-clock-request.json]

    E[cron 09:10] --> F[run_longfor_checkin.sh]
    F --> G[longfor_checkin.py]
    G --> H[precheck page-info]
    H --> I{已签到?}
    I -->|是| J[跳过 clock]
    I -->|否| K[调用 clock]
    K --> L[postcheck page-info]

    J --> M[var state]
    L --> M
    G --> N[/tmp 主日志]
    G --> O[macOS 通知]

    P[watchdog cron] --> Q[watch_longfor_cron.py]
    Q --> R{今日主任务已执行?}
    R -->|是| S[退出]
    R -->|否| F
```

## 7. 模块划分

### 7.1 HAR 分析与提取

- `scripts/analyze_har.py`
  - 对比 before/after HAR，筛选疑似签到动作接口。
  - 对敏感 header、token 类字段做脱敏展示。
- `scripts/extract_har_request.py`
  - 从 HAR 中按 path 提取某个请求。
  - 默认脱敏；只有本地生成可执行请求 JSON 时才使用 `--include-secrets`。
  - 输出文件应放在 `/tmp` 等仓库外位置。

### 7.2 请求重放

- `scripts/replay_request.py`
  - 读取提取出的请求 JSON。
  - 使用原始 method、url、headers、body 发起 HTTP 请求。
  - 支持 `--ca-file` 和 `--insecure` 处理代理证书问题。
  - 输出 HTTP status 和响应体。

### 7.3 签到执行器

- `scripts/longfor_checkin.py`
  - 先调用 `page-info` 查询当天状态。
  - 如果已签到，直接跳过 `clock`。
  - 如果未签到，调用 `clock`。
  - 调用后再次用 `page-info` 复查。
  - 更新本地 state，避免同一天重复通知。

已签到判断：

- `sign_status == 20`
- 或 `day_received_rewards` 非空

### 7.4 shell wrapper

- `scripts/run_longfor_checkin.sh`
  - 自定位项目目录，避免仓库迁移后脚本内部路径失效。
  - 检查两个请求 JSON 是否存在。
  - 调用 `longfor_checkin.py`。
  - 记录开始和结束时间，便于 watchdog 识别。

### 7.5 cron watchdog

- `scripts/watch_longfor_cron.py`
  - 只检查本地 state 和主任务日志。
  - 不直接访问 Longfor 接口。
  - 若当天主任务未执行，则调用同一个 wrapper 补跑。
- `scripts/check_longfor_cron_health.sh`
  - watchdog 的 shell 入口。

设计意图：

- 不是高频轮询“是否已签到”。
- 只检查“今天主 cron 是否执行过”。
- 电脑休眠错过 09:10 时，10:20 到 23:20 的 watchdog 有机会补跑一次。

## 8. 核心执行流程

### 8.1 初始化或刷新登录态

1. 手动打开目标小程序，确保登录态正常。
2. 使用 Proxyman 等工具导出 HAR。
3. 提取 `clock` 请求到 `/tmp/longfor-clock-request.json`。
4. 提取 `page-info` 请求到 `/tmp/longfor-page-info-request.json`。
5. 手动运行 `scripts/run_longfor_checkin.sh` 验证。

### 8.2 每日主任务

1. `cron` 在每天 09:10 调用 `scripts/run_longfor_checkin.sh`。
2. wrapper 检查请求 JSON 是否存在。
3. `longfor_checkin.py` 先调用 `page-info`。
4. 若已签到，记录状态并退出。
5. 若未签到，调用 `clock`。
6. 再调用 `page-info` 做 postcheck。
7. 写入 state，输出日志，必要时发送通知。

### 8.3 watchdog 补跑

1. watchdog 从 10:20 到 23:20 每小时运行。
2. 读取 state 和 `/tmp/longfor-checkin.log`。
3. 如果发现今天主任务已运行，直接退出。
4. 如果没有运行记录，调用 `scripts/run_longfor_checkin.sh` 补跑。

## 9. 仓库结构

当前实际结构：

```text
daily-checkin-system/
  scripts/
    analyze_har.py
    extract_har_request.py
    replay_request.py
    longfor_checkin.py
    run_longfor_checkin.sh
    watch_longfor_cron.py
    check_longfor_cron_health.sh
  tests/
    test_analyze_har.py
    test_longfor_checkin.py
    test_watch_longfor_cron.py
  README.md
  AGENTS.md
  prd.md
  design-doc.md
  api-replay-poc-guide.md
  daily-runbook.md
  .gitignore
```

本地存在但不上传的内容：

```text
cron/
launchd/
var/
session-*.md
operation-log-*.md
*.har
*request.json
*.log
```

这些内容通常包含本机路径、运行状态、历史操作细节或登录态，不应进入 Git。

## 10. 数据与日志设计

### 10.1 state 文件

默认路径：

```text
var/longfor-checkin-state.json
```

主要字段：

- `last_run_at`：最近一次执行时间。
- `last_result`：最近一次执行结果。
- `last_signed_date`：最近确认已签到日期。
- `success_notification_date`：当天成功通知是否已发送。
- `failure_notification_date`：当天失败通知是否已发送。

### 10.2 日志

主任务日志：

```text
/tmp/longfor-checkin.log
```

watchdog 日志：

```text
/tmp/longfor-checkin-watchdog.log
```

日志只记录状态摘要，不应输出完整 cookie、token 或请求 header。

## 11. 安全与合规

- 只用于自己的账号。
- 不做批量化，不做高频调用。
- 不自动处理验证码、短信、人脸等验证。
- 真实 HAR 和 request JSON 都视为敏感文件。
- request JSON 必须保存在仓库外。
- `.gitignore` 必须覆盖本地运行态、cron、session 记录、operation log、HAR、request JSON、日志和缓存。
- 上传前用关键词扫描确认候选文件不包含个人路径和真实 token/cookie。

## 12. 风险与应对

| 风险 | 表现 | 当前应对 |
| --- | --- | --- |
| token/cookie 过期 | 返回未授权、登录失效、风控错误 | 手动打开小程序刷新登录态，重新导出 HAR |
| 风控 token 失效 | `clock` 或 `page-info` 返回异常 | 重新抓包；若频繁失效，评估 UI 自动化 |
| 活动参数变化 | `activity_no` 或接口 path 改变 | 重新分析 HAR 并提取新请求 |
| 服务端响应结构变化 | 无法判断 `sign_status` 或奖励记录 | 更新 `longfor_checkin.py` 的解析逻辑 |
| 电脑休眠 | 09:10 主任务未执行 | watchdog 在当天后续时段补跑 |
| cron 路径失效 | 迁移目录后定时任务找不到脚本 | 更新本地 `cron/longfor-checkin.cron` 并重新安装 |

## 13. 后续演进

### 13.1 短期

- 继续观察 token/cookie 跨天有效期。
- 记录失败样例，区分登录态失效、风控失效、活动参数变化。
- 保持 `page-info` 预检查优先，避免每天无条件调用 `clock`。

### 13.2 中期

- 若多个小程序都需要接入，再抽象请求配置格式。
- 若通知需求增强，可接入飞书或邮件。
- 若 state 字段明显变复杂，再考虑 SQLite；当前 JSON 足够。

### 13.3 回退到 UI 自动化的条件

满足以下情况之一时，再考虑 Android UI 自动化：

- token/cookie 每天或每次都需要刷新。
- 风控 token 无法通过简单抓包稳定复用。
- 签到接口新增复杂签名或设备指纹。
- API replay 频繁失败，维护成本超过 UI 自动化。

如果切换到 UI 自动化，优先级建议：

1. Android 真机 + adb/uiautomator2。
2. Android 模拟器。
3. macOS 桌面 UI 自动化。
4. iPhone + Appium/XCUITest。

## 14. 本阶段最终结论

当前最终选型：

- 主方案：**Python 标准库 + API replay + HAR request JSON + cron + watchdog + 本地 JSON state**
- HTTP 执行：**`urllib`，不依赖第三方 Python 包**
- 定时执行：**主 cron 每天 09:10，watchdog 当天后续每小时补跑检查**
- 成功判断：**`page-info` 的 `sign_status=20` 或 `day_received_rewards` 非空**
- 动作调用策略：**先查状态，未签到才调用 `clock`，调用后再复查**
- 敏感数据策略：**HAR、request JSON、日志、state、cron 和 session 记录不上传 Git**
- 仓库策略：**保留一个主仓库 `daily-checkin-system`，上传通用脚本、测试和文档**

不再作为当前首期选型：

- **Python + adb + uiautomator2 + OCR + SQLite** 不是当前主方案。
- **Appium/XCUITest** 不是当前主方案。
- **macOS 桌面 RPA** 不是当前主方案。
- **YAML 场景配置和 SQLite 结果库** 暂不实现。

实施顺序：

1. 继续运行当前 API replay 方案。
2. token 或风控失效时，人工刷新登录态并重新提取请求。
3. 只有当接口回放长期不可维护时，再启动 UI 自动化备选方案。

## 15. 参考材料

- 需求文档：[[prd]]
- 接口回放 PoC：[[api-replay-poc-guide]]
- 运行手册：[[daily-runbook]]
- `autosign` 仓库：<https://github.com/karma617/autosign>
