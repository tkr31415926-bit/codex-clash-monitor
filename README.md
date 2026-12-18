# Codex 连接监控

Windows 桌面工具，帮助区分 Codex 请求超时、流中断和模型容量等待。可对照 Clash Verge 所选节点与现有连接，支持迷你窗、置顶和托盘提醒。程序不会自动换线。

[排查复盘：从切换全局模式到取消自动换线](./文档/连接超时排查复盘.md) · 包含三组握手对照实验、新旧会话差异和模型容量误判。

## 快速启动

准备 Python 3.11、Node.js 24，打开 Codex 和 Clash Verge。在项目根目录运行 PowerShell 命令。

```powershell
py -3.11 -m pip install -r ".\程序\requirements.txt"
py -3.11 -B ".\程序\monitor.pyw"
```

详见[使用说明](./文档/监控软件使用说明.md)。监控依赖本地 Codex 日志库和 Mihomo 命名管道，客户端版本变化可能导致读取失败。延迟检测会通过所选节点访问 ChatGPT。运行记录保存在程序目录，分享前请检查节点名、路径和会话信息。

## 一、卡在「正在思考」时，先看哪一项

| 看到的提示或现象 | 先做什么 | 怎么判断下一步 |
|---|---|---|
| `Selected model is at capacity` 或 `server_overloaded` | 看紫色提示中的预计重试时间 | 可以等本次重试，或确认原任务已停止后换可用模型。仅凭此提示不换节点 |
| `request_timeout` 连续出现，随后 `falling back to HTTP` | 进入「诊断」，点「运行连接诊断」 | 握手超时就查本机代理端口和进程启动时间。握手成功后再核对出错的是哪个会话 |
| `stream disconnected` 或 Windows 错误 10054 | 记录出错时间，看后续是否恢复输出 | 可能是流连接被重置。单条记录无法定位到服务器、代理或中间网络 |
| 只在旧会话或其子代理中报错 | 用相同模型在新会话发一条短请求 | 新会话正常时检查两边的供应商标记，必要时把任务摘要带到 HTTP 会话 |
| Clash 已选新地区，现有连接还显示旧地区 | 在概览对照「Clash 选择」和「现有连接」 | 先看新连接。新连接也不一致时查前置规则和模式 |

**有文件写入、提交或其他副作用的任务，重试前先查已经完成了哪些步骤。** 网络断流时，本机命令可能已经执行。

## 二、逐项排查

先用同一条线路分别检查站点访问、WebSocket 握手和模型请求。HTTP 101 仅表示握手成功。若切换模式时也换了节点，无法单凭结果判断是哪项起了作用。旧连接可能继续使用原线路，请用新请求核对。

改用 HTTP 可以减少 WebSocket 建连等待，但无法增加模型容量。看到容量提示时，优先等待或换可用模型。倒计时是客户端原定的重试时间，任务可能被取消或提前恢复。频繁出现时可查 [OpenAI 服务状态](https://status.openai.com/) 和 [模型可用性说明](https://help.openai.com/en/articles/10258669-troubleshooting-model-feature-access)。

## 三、可选配置

先备份原文件。以下片段按需合并，端口 7897 仅为示例。请核对客户端版本、代理端口和策略组名称。

### 第一步　核对本机代理入口

在 Clash Verge 查看混合代理端口。例如 `7897`。在 `%USERPROFILE%\.codex\.env` 中保留以下两项，已有同名变量时合并或更新。

```dotenv
HTTPS_PROXY=http://127.0.0.1:7897
NO_PROXY=localhost,127.0.0.1,::1
```

换地区通常无需改这个文件。若更换客户端或端口，需同步修改。Clash 停止运行时该端口可能不可达。Codex 启动的子进程也可能继承代理变量。

### 第二步　核对默认传输

示例 `%USERPROFILE%\.codex\config.toml` 中的关键内容如下。第一行属于文件顶层，放在第一个方括号表头之前。下面的供应商表单独添加。保留其他设置，避免重复表头。

```toml
model_provider = "openai_http"

[model_providers.openai_http]
name = "OpenAI"
base_url = "https://chatgpt.com/backend-api/codex"
wire_api = "responses"
requires_openai_auth = true
supports_websockets = false
```

请先确认当前版本支持该配置。切换默认供应商后，旧会话可能仍使用原设置。

### 第三步　核对 Clash 分流

查看 [Clash 规则增强示例](./配置示例/Clash-跟随地区选择.yaml)。两个进程和四个域名均使用占位组名 `PROXY`。使用前把它换成实际存在的组名，检查是否另有更靠前的规则。域名规则也会影响浏览器访问这些域名。

在 Clash 的「订阅 → 编辑规则」中合并六条前置规则，保留其他自定义项。不要把片段作为完整订阅导入。详见 [Clash Verge 自定义规则](https://www.clashverge.dev/guide/rules.html)。

### 第四步　重启和复测

1. 保存进行中的任务。先打开 Clash，再完整退出并重新打开桌面客户端。
2. 在监控的「诊断」页检查代理端口和默认配置。进程时间只能辅助判断是否重启。
3. 点「运行连接诊断」。它用新进程临时检测内置 `openai` 的 WebSocket，预期为 HTTP 101。默认 `openai_http` 显示未启用 WebSocket 属于预期行为。
4. 新建会话发送一条简短请求，确认能收到完整回复。回到「概览」检查实际连接，再对比原会话。若旧任务继续报错，请保留原记录，换到新会话续接。

需要手动复测时，在桌面端运行期间打开 PowerShell。第二条诊断只对该命令覆盖供应商。

```powershell
$exe = (Get-Process codex | Where-Object Path | Select-Object -First 1).Path
& $exe doctor --summary --ascii --no-color
& $exe doctor -c 'model_provider="openai"' --summary --ascii --no-color
```

## 四、恢复设置

退出监控即可停止采样。若手动改过配置，请对照备份恢复代理变量、供应商和分流规则，保留其他修改，再重启客户端。
