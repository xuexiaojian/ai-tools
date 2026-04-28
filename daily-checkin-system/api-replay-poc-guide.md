---
title: 接口回放 PoC 与抓包测试手册
date: 2026-04-22
last_updated: 2026-04-22
status: draft
tags:
  - poc
  - api-replay
  - packet-capture
  - wechat
aliases:
  - api-replay-poc
  - 抓包测试手册
---

# 接口回放 PoC 与抓包测试手册

> [!note]
> 本文只记录接口回放 PoC、抓包步骤、筛选方法和当前实测结论。设计层内容请看 [[design-doc]]。

## 1. 目标

- 验证微信小程序签到是否存在可稳定重放的业务接口。
- 识别“签到前状态接口”“真正执行接口”“签到后状态接口”三类请求。
- 判断接口回放路线是否值得继续投入。

## 2. 适用范围

- 当前样例：`龙湖天街`
- 当前环境：`Mac + iPhone`
- 当前阶段：只做 PoC，不做代码实现

## 3. PoC 通过标准

- 能明确定位到真正的签到执行接口。
- 能区分固定参数和会过期的鉴权参数。
- 能判断接口是否存在复杂签名、时序依赖或设备依赖。
- 能形成结论：
  - `可重放`
  - `可重放但需刷新鉴权`
  - `不建议继续接口路线`

## 4. 工具选择

### 4.1 推荐顺序

- 免费首选：`mitmproxy + mitmweb`
- 付费但省事：`Proxyman`
- 付费备选：`Charles`

### 4.2 选择建议

- 如果只想先验证可行性，免费方案已经够用。
- 如果更在意 GUI 操作效率，`Proxyman` 更顺手。
- 当前这轮实测使用的是 `Proxyman`，所以下面的截图结论以它为准。

## 5. `Mac + iPhone` 抓包步骤

### 5.1 准备

- Mac 和 iPhone 接同一个 Wi-Fi
- 关闭 VPN
- iPhone 已安装微信
- 能正常打开目标小程序

### 5.2 配置代理

1. 在 Mac 上启动抓包工具。
2. 找到 Mac 当前 Wi-Fi 的局域网 IP。
3. 在 iPhone 当前 Wi-Fi 配置里把 `HTTP Proxy` 改成 `Manual`。
4. `Server` 填 Mac 的局域网 IP。
5. `Port` 填抓包工具监听端口。

### 5.3 安装并信任证书

1. 在 iPhone Safari 打开抓包工具提供的证书安装页。
2. 安装根证书。
3. 到 `Settings > General > About > Certificate Trust Settings` 打开完全信任。

### 5.4 先验证 HTTPS 解密

1. 用 iPhone Safari 打开任意 HTTPS 网站。
2. 在抓包工具里确认能看到明文请求。
3. 如果只能看到 `CONNECT`，不要急着抓微信，先修代理和证书。

## 6. 实际抓包动作

### 6.1 最小操作链路

1. 清空请求列表。
2. 进入目标小程序。
3. 进入签到页，但先别点签到。
4. 记录此时出现的状态类请求。
5. 点击一次真正的签到按钮。
6. 立刻查看新增请求。
7. 再记录点击后的状态类请求。

### 6.2 为什么这样抓

这样可以把三类请求拆开：

- 签到前状态接口
- 真正执行接口
- 签到后状态接口

## 7. 当请求很多时怎么筛

### 7.1 先排除这些

- `CONNECT`
- 图片、字体、JS、CSS
- `extshort.weixin.qq.com`
- `minorshort.weixin.qq.com`
- `gateway.icloud.com.cn`
- 监控、埋点、日志上报

### 7.2 优先保留这些

- `longfor` / `longhu` 相关域名
- `POST`
- 带具体路径的业务接口
- 点击按钮后 10-15 秒内新增的请求

### 7.3 重点关键词

- `sign`
- `checkin`
- `task`
- `reward`
- `receive`
- `finish`
- `complete`
- `execute`
- `commit`

## 8. 当前龙湖天街实测结论

### 8.1 已确认的高价值接口

| Id | Path | Method | 当前判断 |
| --- | --- | --- | --- |
| `1385` | `/lmarketing-task-api-mvc-prod/openapi/task/v1/verify-token` | `GET` | 鉴权预检查 |
| `1393` | `/lmarketing-task-api-mvc-prod/openapi/task/v1/signature/page-info` | `POST` | 签到页信息查询 |
| `1395` | `/lmarketing-task-api-mvc-prod/openapi/task/v1/signature/clock` | `POST` | 高概率签到动作接口，需重放验证 |
| `1392` | `/supera/cms/v1_12_0/publicApi/getPageData/C2CheckPage` | `POST` | 页面内容/配置 |
| `1390` | `/supera/cms/v1_12_0/publicApi/getPageData/C2CheckPopup` | `POST` | 弹窗内容/配置 |

### 8.2 `1393 page-info` 的结论

请求体：

- 只有 `activity_no`

响应体特征：

- `code = "0000"`
- `remark`
- `task_name = "日日签 日日赚"`
- `task_show_status`
- `day_received_rewards`
- 奖励明细，如 `reward_type`、`reward_num`、`sign_type`

结论：

- 这是签到页信息查询接口。
- 用来拉取规则、奖励和当前页面状态。
- 不是最终执行签到动作的接口。

### 8.3 `1395 clock` 的结论

请求体：

- 只有 `activity_no`

`2026-04-22` 响应体特征：

- `code = "0000"`
- `data.is_popup = 0`
- `data.current_date_time = "1776858985643"`

`2026-04-27` HAR 响应体特征：

- `code = "0000"`
- `data.is_popup = 1`
- `data.reward_info` 包含本次奖励：
  - `reward_type = 20`
  - `reward_num = 5`
  - `sign_type = 10`
  - `reward_num = 3`
  - `sign_type = 20`

同时，`clock` 前后的 `page-info` 有明确状态差异：

- 点击前：`day_received_rewards = []`
- 点击后：`day_received_rewards` 出现 `5 + 3` 奖励
- 点击前：当天 `sign_status = 10`
- 点击后：当天 `sign_status = 20`

结论：

- `clock` 现在应视为 **高概率签到动作接口**，至少是点击“去签到”后触发奖励发放/弹窗的关键接口。
- 下一步不再是继续寻找新路径，而是验证 `clock` 能否被稳定重放，以及鉴权字段是否会跨天失效。

### 8.4 当前阶段结论

- `page-info` 用于查状态。
- `clock` 是当前最高价值的执行候选接口。
- 真正需要继续确认的是：`clock` 是否可重放，以及需要哪些完整 Header/Cookie/Token。

## 9. 当前鉴权链路观察

当前已知接口共用的请求头里至少包含：

- `Cookie`
- `X-LF-UserToken`
- `token`
- `X-GAIA-API-KEY`
- `X-LF-DXRisk-Token`
- `Origin`
- `Referer`

这说明接口回放大概率不能只靠一个 URL 和一个 body，还需要完整处理鉴权上下文。

## 10. 当前账号状态的影响

当前已经确认：抓包账号在 `2026-04-22` 当天已经签到。

这意味着：

- 今天继续点击签到按钮，通常不会再触发真正的执行接口。
- 今天还能看到的，更多是状态查询、规则查询、辅助校验类接口。
- 下一次最有价值的抓包窗口，是 `2026-04-23` 第一次点击签到按钮时。

## 11. 明天的最短操作单

1. 清空请求列表。
2. 进入签到页但先别点。
3. 记录一次签到前的 `page-info`。
4. 点击一次真正的签到按钮。
5. 立即记录新增的 `POST`。
6. 再记录一次签到后的状态请求。

目标是把三类请求分开：

- 签到前状态
- 真正执行接口
- 签到后状态

## 12. 后续发给我的最小信息集

下一轮如果你要我继续判断，只需要发这些：

- 点击签到后新增请求的列表截图
- 最像执行接口的一条：
  - 完整 URL
  - Request Body
  - Response Body

更推荐的方式是直接导出 HAR：

```bash
python3 scripts/analyze_har.py before-signin.har after-signin.har
```

其中 `before-signin.har` 是进入签到页但未点击“去签到”前的请求，`after-signin.har` 是点击当天第一次“去签到”后的请求。脚本会筛选点击后新增的 `longfor/longhu` 业务 `POST`，并对敏感 Header 和 Token 类字段脱敏后输出候选接口。

## 13. 安全注意事项

- 后续截图请打码这些字段：
  - `Cookie`
  - `X-LF-UserToken`
  - `token`
  - `X-LF-DXRisk-Token`
  - `X-GAIA-API-KEY`
- 当天抓到的 token、cookie 不应默认跨天复用。
- 抓包结束后，记得关闭 iPhone 代理。
