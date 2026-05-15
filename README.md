# sse-inspector

在终端里录下模型回答或普通 SSE 事件流，断网后逐条回看，定位停顿、参数分片和中断。
首版只在工具内部回放，不向其他客户端提供模拟接口。

## 快速开始

```bash
# 创建环境并安装（Python 3.9+）
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"

# 生成两份演示录制（无需任何密钥）
.venv/bin/python -m sse_inspector.cli demo ./demos

# 查看录制摘要
.venv/bin/python -m sse_inspector.cli info ./demos/demo-sse.jsonl

# 离线回放（终端界面）
.venv/bin/python -m sse_inspector.cli replay ./demos/demo-sse.jsonl
```

安装后也可直接使用命令入口：

```bash
sse-inspector --version
sse-inspector demo ./demos
sse-inspector info ./demos/demo-chat.jsonl
sse-inspector replay ./demos/demo-chat.jsonl
```

线上录制（需要可访问的接口；密钥仅从环境变量读取）：

```bash
# 模型接口（POST，JSON 请求文件或简易提示词）
SSE_INSPECTOR_API_KEY=... sse-inspector record https://api.example/v1/chat \
  --mode chat --request request.json --out run.jsonl

# 通用 SSE 订阅（GET，不携带模型凭据）
sse-inspector record https://example.test/stream --mode sse --out stream.jsonl
```

## 回放界面

| 按键 | 作用 |
| --- | --- |
| `Space` | 播放 / 暂停 |
| `N` | 单步前进一个完整事件 |
| `+` / `-` | 加快 / 减慢倍速（0.25x–16x） |
| 方向键 | 只移动选中行，不改变可见事件 |
| `D` | 窄窗口下单独打开详情（`Esc` 返回） |
| `Esc` / `Q` | 从详情返回，或在事件视图退出 |

状态栏显示来源、播放状态或倍速、模式（SSE / Chat）。详情区展示来源块范围、
事件间隔、原文、拼接结果与异常原因。窄窗口（宽度 < 60 列）按 `D` 单独打开详情，
事件表默认每页 50 条。

## 录制格式（版本 1，JSONL）

```jsonl
{"kind":"start","v":1,"mode":"sse","http":200,"unit":"us"}
{"kind":"chunk","seq":1,"t":180000,"b64":"ZGF0YTogQQoKZGF0"}
{"kind":"chunk","seq":2,"t":420000,"b64":"YTogQgoK"}
{"kind":"end","t":3420000,"reason":"user_stop","count":2}
```

- `start`：版本、模式 `sse`/`chat`、HTTP 状态、时间单位、可选模型名与来源。
- `chunk`：从 1 开始的序号、相对微秒、Base64 编码的响应体字节。
- `end`：结束偏移、停止原因、已写入块数。

时间从发出请求前的单调时钟起点计算。Base64 用于保留不完整的 UTF-8 字符和原始换行，
并不加密内容。写入先落临时文件，完整写入结束记录后再改名。

## 版本兼容策略

- 版本 1 为当前格式；未知版本（`v != 1`）明确提示，不尝试猜测解析。
- 缺少结束记录、序号跳跃、末行损坏时，仅回放可靠的连续前缀并报告行号；
  原文件不改写，不据此认定服务端断流。
- 文件损坏不等同于服务端断流；用户停止不等同于模型生成失败；
  JSON 合法不等同于工具选择正确。

## 文档

- [录制格式与版本](docs/recording-format.md)
- [协议支持表与已知限制](docs/protocols-and-limitations.md)
- [隐私注意项](docs/privacy.md)
- [v0.1 验收记录](docs/v0.1-acceptance.md)
- [v0.2 验收记录](docs/v0.2-acceptance.md)
- [v0.3 验收记录](docs/v0.3-acceptance.md)
- [v0.4 验收记录](docs/v0.4-acceptance.md)
- [v1.0 验收记录与发布评审](docs/v1.0-acceptance.md)
- [第三方组件来源与许可](docs/licenses/third-party.md)

## 已知限制

- 首版只支持 OpenAI 兼容 Chat Completions 流与通用 SSE，不含厂商专用协议。
- 回放仅在工具内部完成，不提供本地模拟服务接口。
- 界面为终端 TUI；窄窗口下详情单独打开。
