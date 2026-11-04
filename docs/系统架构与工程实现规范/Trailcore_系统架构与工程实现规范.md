# Trailcore · Coding Agent 系统架构与工程实现规范

**技术范围：** Python 3.12、uv 单包 `src/` 布局；内部统一 Contracts/Ports；Agent Runtime、Model Gateway、Tool System、Context、Session、SQLite + JSONL、Checkpoint、Sandbox、Workspace、Memory、Skills、Hooks、MCP 等能力。完整 RAG 管线及插件市场不是初期实现依赖。

**强制边界：** SQLite 已提交事实为在线权威；外部副作用执行前必须持久化执行意图；工具结果不确定时禁止盲目重试；文件 Rewind 不等于 Run Recovery。伪代码仅定义语义和不变量。

## 目录

- [0. 全局架构基线与数据契约](#0-全局架构基线与数据契约)
- [1. 系统边界与架构原则](#1-系统边界与架构原则)
- [2. 整体分层与组件依赖](#2-整体分层与组件依赖)
- [3. 统一领域模型与消息协议](#3-统一领域模型与消息协议)
- [4. 多模型系统：Provider、Adapter、Registry、Router](#4-多模型系统provideradapterregistryrouter)
- [5. Prompt、上下文窗口与多模态组装](#5-prompt上下文窗口与多模态组装)
- [6. 工具系统：定义、注册、发现、授权与执行](#6-工具系统定义注册发现授权与执行)
- [7. 沙箱系统：抽象、后端、生命周期与隔离](#7-沙箱系统抽象后端生命周期与隔离)
- [8. Coding Agent 内置工具](#8-coding-agent-内置工具)
- [9. Agent Runtime 与控制循环](#9-agent-runtime-与控制循环)
- [10. Session、JSONL + SQLite、Checkpoint 与安全恢复](#10-sessionjsonl--sqlitecheckpoint-与安全恢复)
- [11. 权限、审批与安全边界](#11-权限审批与安全边界)
- [12. 事件总线、流式响应与可观测性](#12-事件总线流式响应与可观测性)
- [13. 计划、任务与长任务调度](#13-计划任务与长任务调度)
- [14. Memory、Skills、检索与代码索引](#14-memoryskills检索与代码索引)
- [15. MCP 集成](#15-mcp-集成)
- [16. Subagents 与协作编排](#16-subagents-与协作编排)
- [17. 工作区、Git、文件变更与产物](#17-工作区git文件变更与产物)
- [18. CLI、API、后台 Worker 与配置](#18-cliapi后台-worker-与配置)
- [19. 端到端时序与模型工具协议映射](#19-端到端时序与模型工具协议映射)
- [20. 项目源码目录与依赖方向](#20-项目源码目录与依赖方向)
- [21. 模块开发顺序与阶段验收](#21-模块开发顺序与阶段验收)
- [22. 测试矩阵、故障场景与完成度清单](#22-测试矩阵故障场景与完成度清单)
- [23. 参考接口与官方文档](#23-参考接口与官方文档)
- [24. Memory System：长期记忆的完整架构](#24-memory-system长期记忆的完整架构)
- [25. Skills System：兼容 SKILL.md 的任务能力模块](#25-skills-system兼容-skillmd-的任务能力模块)
- [26. Hooks System：确定性生命周期扩展](#26-hooks-system确定性生命周期扩展)
- [27. Project Instructions：项目规则与指令解析](#27-project-instructions项目规则与指令解析)
- [28. Command System：斜杠命令和确定性控制面](#28-command-system斜杠命令和确定性控制面)
- [29. Execution Modes：运行模式、工具能力与策略上限](#29-execution-modes运行模式工具能力与策略上限)
- [30. Attachment System：附件、文件引用与模型输入适配](#30-attachment-system附件文件引用与模型输入适配)
- [31. Code Intelligence：符号、诊断与仓库理解](#31-code-intelligence符号诊断与仓库理解)
- [32. Verification System：代码变更后的受控验收](#32-verification-system代码变更后的受控验收)
- [33. Plugin System：可选的扩展分发与安装](#33-plugin-system可选的扩展分发与安装)
- [34. Evaluation System：离线回归与质量指标](#34-evaluation-system离线回归与质量指标)
- [35. Code Checkpoint / Rewind：文件回退与 Run 恢复协调](#35-code-checkpoint--rewind文件回退与-run-恢复协调)
- [36. Trailcore 模块集成契约与装配](#36-trailcore-模块集成契约与装配)
- [37. 协议与实现参考](#37-协议与实现参考)

## 0. 全局架构基线与数据契约

**规范优先级：** 第 0 章定义跨模块公共契约，第 6 章定义工具门禁，第 9 章定义 Runner 状态，第 10 章定义 SQLite 事实，第 19 章定义实际时序，第 20 章定义源码位置。示例须符合上述约束。

### 0.1 已决定的工程边界

| 决策 | 正式约定 | 不能误解为 |
|---|---|---|
| 仓库、包、CLI | `trailcore`，`uv` 单包 `src/` 布局 | 立即拆分多仓库/uv workspace |
| 分层 | `contracts/` 定义类型，`ports/` 定义接口，`bootstrap/` 装配具体实现 | 所有模块互相直接 import |
| 决策与执行 | `AgentRuntime` 决策调度；`ModelGateway` 只做模型通信；`ToolExecutor` 持有执行门禁 | 模型输出可以直接执行 |
| 权威状态 | SQLite 保存原始事实事件、消息、Run、工具账本、检查点、Outbox | JSONL 与 SQLite 两处同时独立写权威事实 |
| JSONL | 将已提交的 SQLite 事实事件按序投影，可校验、可补写、可重建 | JSONL 写入成功才能算数据库事务成功 |
| 大对象 | BlobStore 按内容哈希/不可变引用保存附件、工具长日志与快照内容 | 将任意大文本放入 Event payload |
| 恢复 | `Checkpoint + committed events + ExecutionLedger + external reconciliation` | 重放事件就重新执行 Bash/API |
| 代码回退 | `WorkspaceSnapshot` 和 `Rewind` 独立于 Run Checkpoint | 所有 Shell/外部副作用都能自动撤回 |
| 安全 | 可信 Policy 为最终授权上限，Sandbox 强制执行环境边界 | Skill/Hook/仓库规则获得系统级权限 |
| RAG | 当前仅保留可选检索接口，完整 RAG 管线延期 | 把所有文件做向量索引作为必需前置条件 |

### 0.2 标准命名与唯一数据契约

| 名称 | 唯一归属 | 必需关联 |
|---|---|---|
| `Message` / `PersistedMessage` / `ContentPart` | `contracts/messages.py` | 模型视图可未提交；已提交消息必须有 `session_id, message_id, event_id` |
| `Run` / `RunState` | `contracts/runs.py` | `run_id, session_id, version, phase, status` |
| `ModelRequest` / `ModelResponse` | `contracts/models.py` | `run_id, turn_id`；请求附 `profile_snapshot_ref` |
| `ToolDefinition` / `ToolCall` / `ToolExecutionContext` / `ToolResult` | `contracts/tools.py` | `ToolCall` 使用 `(run_id, call_id)`；仅已准备/执行的工具结果有 `execution_id` |
| `RunEvent` | `contracts/events.py` | `event_id, session_id, session_seq, run_id?, run_seq?, schema_version` |
| `RunCheckpoint` | `contracts/checkpoints.py` | `run_id, source_run_seq, state_schema_version` |
| `ExecutionRecord` / `ExecutionAttempt` | `contracts/execution.py` | `execution_id` 关联逻辑调用；`attempt_id` 关联每次派发；副作用分类来自注册定义 |
| `RunConfigSnapshot` | `contracts/config.py` | `run_id, resolved_policy_ref, model_profile_ref, mode, tool_catalog_version, instruction_refs, skill_refs` |
| `ContextSnapshot` | `contracts/context.py` | `turn_id, source_refs, token_budget, compaction_ref?` |
| `WorkspaceChangeSet` | `contracts/workspace.py` | `execution_id, before_ref, after_ref, expected_hash` |

**命名规则：** `run_events` 保存 `PersistedEvent`；含 `run_id` 的事件可投影为 `RunEvent`。`messages.event_id` 指向该事实事件，以事件的 `session_seq` 排序。模型请求使用规范化 `Message`，落库时由 UoW 生成 `PersistedMessage`，未分配的序号不能自行伪造。

**两套计数器不要混淆：** `run_seq` 在每个 Run 内单调递增，用于事件重放与 Checkpoint；`session_seq` 在每个 Session 内单调递增，用于消息排序。它们由 SQLite 事务分配，不依赖本地时间戳。所有重放 reducer 都要有版本且无外部副作用。

### 0.3 单一规范执行次序

```text
Input → Command/Identity/Workspace → durable Session/Run + UserMessage
     → freeze RunConfig + trusted Policy/Mode + Instruction/Skill references
     → [Runtime lease + state] → ContextSnapshot → ModelGateway
     → durable complete ModelResponse + ToolCall intentions
     → per ToolCall: schema + preliminary hard restrictions
     → optional authorized PreToolUse Hook (separate controlled action)
     → final Policy/Approval + revalidation
     → durable PREPARED intent
     → durable managed-file preimage and expected-hash (when applicable)
     → committed ExecutionAttempt / RUNNING with valid fencing token
     → external Tool Handler/Sandbox/MCP
     → durable ToolResult + ExecutionLedger + RunEvent + Checkpoint
     → optional PostToolUse/Verification (their effects also governed)
     → Context rebuilt → continue, pause, fail, cancel or completed
     → committed facts published to EventBus → JSONL projector catches up
```

这不是要求每次都加载 Memory、Skills、MCP、Subagents 或运行 Verification；它们按任务、模式和已授权能力选择。**任何外部副作用前必须有可持久查询的操作意图；任何模型下一轮依据的工具事实必须先确认写入。** 不能对不可观察的外部效果承诺 exactly-once。

### 0.4 约束等级与图示语义

- **MUST**：实现与契约测试必须满足，包括先落盘再执行副作用、工具调用/结果关联、最终权限检查、不可确认副作用不盲重试。
- **SHOULD**：推荐的设计，例如每次模型调用构建不可变 ContextSnapshot、结构化事件、可恢复摘要。
- **OPTIONAL**：远程 Sandbox、完整 RAG、Plugin 分发、多 Worker 等增强功能。
- 总体关系图中的箭头是**调用/数据供给/订阅**，不代表单条串行流水线；严格时序以第 19 章为准。网络通信、文件系统与 SQLite 之间没有跨域原子事务。

---

## 1. 系统边界与架构原则

### 1.1 运行边界

系统至少存在四个不同执行主体：

| 主体 | 允许做什么 | 不负责什么 |
|---|---|---|
| 模型 | 生成文本、规划建议、结构化工具调用意图 | 不能直接执行本地命令，也不能授予自己权限 |
| Agent Runtime | 编排模型调用、任务状态、工具调用、取消与恢复 | 不直接实现各服务商 API 或具体沙箱隔离 |
| Tool Executor | 校验参数、检查授权、调度执行、返回结果 | 不发起自主推理循环 |
| Sandbox Backend | 在隔离环境内实际执行命令、读写文件、控制进程 | 不决定执行任务是否符合用户授权 |

**结构性约束：** 模型返回的命令是数据，不是宿主程序应该无条件执行的指令。沙箱限制能力边界，权限模块判断授权边界，二者必须同时存在。

### 1.2 核心接口原则

1. **内部规范化数据格式优先**：Runtime 只理解 `Message`、`ModelRequest`、`ModelResponse`、`ToolCall`、`ToolResult` 等内部类型。
2. **Provider 协议隔离与配置隔离**：Provider、Profile、Model、Adapter 分别建模。OpenAI Responses、Chat Completions、Anthropic Messages、Gemini 等由适配器转换，供应商专属配置由对应 Schema 验证，不在 Runtime 中散落服务商 `if/else`。
3. **能力显式声明**：多模态、并行工具、推理、JSON 输出、上下文长度等由 `ModelCapabilities` 表示。兼容某一 API 形状不等于完全兼容其语义。
4. **会话与模型上下文分离**：消息历史是事实记录；发送给模型的是经过截断、检索、压缩和策略过滤后的上下文视图。
5. **工具发现与实际执行分离**：Schema 描述、参数校验、授权、执行器、沙箱后端分别可替换。
6. **事件优先**：模型文本增量、工具请求、审批、沙箱输出、错误、状态迁移都能形成事件并持久化。
7. **可恢复**：Checkpoint 可以恢复控制流，但不能假装外部副作用自动具备事务性。
8. **依赖倒置**：领域模型和 Runtime 不导入具体 SDK、Docker SDK、数据库或终端渲染库。
9. **取消可传播**：取消要从 UI 传到 Runner、工具队列、运行中的沙箱命令与网络请求。
10. **可测试**：所有外部边界支持 FakeProvider、FakeSandbox、FakeTool、InMemoryStore。

### 1.3 架构覆盖范围

| 子系统 | 主要模块 |
|---|---|
| 交互层 | CLI/TUI、HTTP API、事件订阅、用户审批 |
| 模型层 | Model Registry、Provider Catalog、Profile Manager、Provider Adapter、Model Router、能力协商、流式解码、计费与限速 |
| 协议层 | Message、ContentPart、ToolCall、ToolResult、ModelEvent、ProviderState |
| Agent 内核 | Runner、状态机、任务管理、策略引擎、取消、恢复 |
| 工具层 | ToolRegistry、SchemaBuilder、ToolExecutor、Builtins、MCP Tools |
| 执行隔离 | SandboxManager、SandboxBackend、Shell/PTY、文件传输、资源配额 |
| 上下文 | System Instructions、Prompt、ContextBuilder、压缩、Token Budget |
| 状态与知识 | SessionStore、EventStore、Checkpointer、独立 Memory、项目代码检索（完整 RAG 插件暂缓） |
| 扩展编排 | Skills、Hooks、Project Instructions、Commands、Modes、Planning、Subagents、可选 Plugins |
| 工程能力 | Git/Diff/Code Rewind、Attachment、Code Intelligence、Verification、分层配置、CredentialStore、Tracing、Evals、后台 Worker |

---

## 2. 整体分层与组件依赖

![ 完整总体架构图](assets/overall.svg)

**图例：** 实线为控制/执行关系，虚线为数据依赖或可选关系。可选子系统按任务与授权策略加载；规范执行时序见第 19 章。

### 2.1 七个架构层

| 层 | 主要组件 | 业务职责 | 依赖约束 |
|---|---|---|---|
| 入口 | CLI/TUI/API、CommandDispatcher、ApplicationService | 用户输入、确定性命令、身份和工作区 | 不能拥有 Agent Loop |
| 核心控制 | AgentRuntime、StateMachine、Budget、Cancellation | 决策、任务生命周期、暂停/继续/完成 | 不导入第三方厂商或 SQLite 实现 |
| 模型与上下文 | ContextBuilder、InstructionResolver、ModelGateway、Router、Adapters | 构建模型输入、厂商协议转换、能力协商 | Context 不直接调用 ToolExecutor |
| 工具与权限 | Registry、SchemaValidator、PreflightPolicy、HookDispatcher、Approval、FinalPolicy、ToolExecutor | 控制工具调用是否合法并执行 | 工具 Handler 不绕过可信授权 |
| 执行环境 | Sandbox、Workspace、MCP、Code Intelligence、Verification、Subagents | 实际读写、命令与外部动作、任务分配 | 不自行提升用户权限 |
| 知识扩展 | Memory、Skills、Attachments、Planning、Plugins | 相关信息、指导与可选扩展 | 内容有来源和信任标记 |
| 状态/观察 | SQLite/UoW/Outbox、JSONL、Blob、Checkpoint、Ledger、Recovery、EventBus | 可恢复事实、诊断和可视化 | EventBus 不是权威事实库 |

### 2.2 主要协作路径

| 路径 | 调用和数据方向 | 关键契约 |
|---|---|---|
| 确定性命令 | CLI → CommandDispatcher → ApplicationService | `CommandRequest`, `CommandResult` |
| 创建任务 | ApplicationService → Persistence UoW → Runtime | `Session`, `Run`, `RunConfigSnapshot` |
| 模型输入 | Runtime → ContextBuilder ← Session / Instructions / Skills / Memory / Code Evidence | `ContextSnapshot` |
| 模型调用 | Runtime → ModelGateway → Router/Profile → Adapter | `ModelRequest`, `ModelResponse` |
| 权限链 | Runtime → Schema → PreliminaryPolicy → Hook → FinalPolicy / Approval | `ToolCall`, `PolicyDecision` |
| 工具分派 | Runtime → ToolExecutor → Handler → Sandbox / Workspace / MCP | `ExecutionRecord`, `ToolResult` |
| 状态事实 | Runtime/Executor → Persistence UoW(SQLite) → committed event | `RunEvent`, `Checkpoint` |
| 日志投影 | SQLite Outbox → JSONL Projector → journal file | `event_id`, projection cursor |
| UI 推送 | committed event → EventBus → CLI/API; stream delta → ephemeral channel | cursor / `AgentEvent` |
| 崩溃恢复 | Recovery → Lease → Checkpoint → replay → Ledger reconciliation | `RecoveryDecision` |
| 文件回退 | user command → WorkspaceRewind → preimage/expected hash/ConflictCheck | `RewindReport` |
| 任务验证 | WorkspaceChangeSet → Verification → ToolExecutor / Sandbox | `VerificationReport` |
| 协作委派 | Runtime → SubagentManager → child Run → parent reconciliation | `SubagentRequest` / `Result` |

### 2.3 代码依赖方向

```text
contracts  ←  ports  ←  runtime / context / sessions / tools / recovery
    ↑                      ↓ use only Ports
    └──────── models / persistence / sandbox / mcp / workspace (adapters)
bootstrap (composition root) constructs concrete implementations
interfaces (CLI/API) → ApplicationService → Runtime interfaces
```

这张文本图仅是抽象示意：`contracts` 不应导入任何实现；`ports` 可以引用 `contracts`；domain/application 依赖 contracts+ports；基础设施 Adapter 实现相应的 Port；`bootstrap` 是唯一确定具体类型及装配顺序的入口。禁止 `runtime/runner.py` 直接调用 SQLite cursor、厂商 SDK 或宿主 `subprocess.run`。

### 2.4 横切边界及不可妥协的保证

1. **事实先提交**：Assistant ToolCall、授权决定和执行意图必须在外部副作用前持久存在。
2. **两类事件**：持久事实在 SQLite 事务提交后发布；模型 token 增量可以低延迟尽力推送，不作为恢复事实。
3. **恢复不能重放副作用**：事件重放只更新内存 RunState；尚未完成的动作通过 Ledger 对账，结果不明时挂起。
4. **指令与权限不等价**：Skills/Memory/仓库文本和 Hook 的建议不能授予新权限；项目内脚本要独立接受工具策略控制。
5. **执行模式是上限约束**：只读/规划模式仅允许强制只读的工具和执行环境，无法隔离写入的通用 Shell 必须禁用。
6. **工作区真实状态需核对**：`WorkspaceSnapshot` 不承诺撤销任意 Shell、远端 API 或用户手工修改。
7. **能力渐进接入**：RAG、远程 Sandbox、多 Agent、Plugin 市场不阻碍初始单机 Agent Loop 验收。

---

## 3. 统一领域模型与消息协议


**协议约束：** 本章的消息代码是字段形态示意，真正的主实现位于 `contracts/messages.py`。持久化时 `PersistedMessage` 必须有稳定 `message_id/session_id/event_id`，`session_seq` 从对应事实事件获取；ToolCall/ToolResult 必须带 `(run_id, call_id)`，`reasoning_ref` 为受控可选厂商对象，不可强制跨 Provider 移植。SQLite 事件序列定义见第 0、10 章。


![Message / ContentPart 的内部协议图](assets/messages.svg)


**消息从输入到模型请求的过程：** 用户文本、文件、图片等先转换为内部 `Message(role, parts, metadata)`。工具返回的文本、图片或结构化对象同样通过 `ToolResult` 转换为带 `tool_call_id` 的内部消息，历史记录不以某厂商 JSON 为数据库结构。`MessageStore` 采用有序追加和版本控制保存事实；`ContextBuilder` 按预算构造一次性可发送视图；最后 Provider Translator 负责转换成 OpenAI Responses、Anthropic Messages 等原生请求。

**关键边界：** 逻辑消息、流式增量事件和原生可续接状态是不同数据。即使请求中包含推理块或供应商专属缓存标记，也应将它们封装在明确受限的 `ProviderState` 或扩展字段中，不强行映射为可移植的普通文本。消息历史可在模型切换后复用，但原生连续状态通常不能跨 Provider 搬运。


消息是独立的一级子系统，不把 API 返回的原始字典直接当作会话记录。

### 3.1 Message 与 ContentPart

推荐抽象：`Message = Role + ContentPart[] + Metadata`。角色说明消息来源；ContentPart 描述消息包含的结构。

| 角色 | 含义 | 典型内容 |
|---|---|---|
| `system` | 顶层运行指令 | 文本指令 |
| `developer` | 应用级行为约束 | 文本指令 |
| `user` | 用户输入 | 文本、图片、音频、文件引用 |
| `assistant` | 模型消息 | 文本、工具调用、可公开的结构化输出 |
| `tool` | 内部统一工具结果消息 | 输出文本、结构化数据、错误、产物 |

`tool` 是**内部统一角色**，不代表每个服务商的原生协议都有同名角色。例如 Anthropic 的 `tool_result` 需要映射为 `user` 消息中的内容块；OpenAI Responses 的工具结果是独立的 `function_call_output` 输入项。

ContentPart 至少支持：

- `text`：纯文本和引用标记。
- `image`：图片 URL 或受控文件引用，附媒体类型、分辨率等元数据。
- `audio` / `video`：多媒体输入或输出的引用，不直接嵌入巨大的二进制对象。
- `file`：仓库外部文档或生成产物引用。
- `tool_call`：名称、调用 ID、已解析参数、原始参数可选引用。
- `tool_result`：调用 ID、状态、输出内容与错误细节。
- `reasoning_ref`：提供商支持时的受控状态句柄；不把私有或不可移植推理内容当通用文本。

### 3.2 消息协议（`contracts/messages.py`）

```python
from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Any, Literal
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field

class Role(StrEnum):
    SYSTEM = "system"
    DEVELOPER = "developer"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"  # 内部角色，由 ProviderAdapter 转换为原生格式

class TextPart(BaseModel):
    type: Literal["text"] = "text"
    text: str

class ImagePart(BaseModel):
    type: Literal["image"] = "image"
    uri: str
    mime_type: str

class ToolCallPart(BaseModel):
    type: Literal["tool_call"] = "tool_call"
    call_id: str
    name: str
    arguments: dict[str, Any]

class ToolResultPart(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    call_id: str
    name: str
    outcome: Literal["succeeded", "failed", "denied", "cancelled", "timed_out"]
    output: str | None = None
    output_ref: str | None = None

ContentPart = Annotated[
    TextPart | ImagePart | ToolCallPart | ToolResultPart,
    Field(discriminator="type"),
]

class Message(BaseModel):
    """规范化消息；允许作为尚未提交的模型上下文视图。"""
    model_config = ConfigDict(extra="forbid")
    message_id: str = Field(default_factory=lambda: str(uuid4()))
    role: Role
    parts: list[ContentPart]
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

class PersistedMessage(Message):
    """SQLite UoW 赋予持久关联，且引用已提交的消息事实事件。"""
    session_id: str
    run_id: str | None = None
    event_id: str
```

`ContentPart` 为可扩展判别联合；新增附件/音频/推理引用类型需要版本化迁移。`Message` 不等于 SQL 已提交记录，只有 `PersistedMessage` 才可进入 MessageStore。大输出与敏感内容只放受控 Blob 引用。工具消息的 `ToolResultPart.outcome` 映射自 `ToolResult.outcome`，不复制外部供应商原生对象。

### 3.3 工具公共契约（`contracts/tools.py`）

```python
from datetime import datetime
from enum import StrEnum
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

class ToolEffect(StrEnum):
    READ_ONLY = "read_only"
    CONDITIONALLY_IDEMPOTENT = "conditionally_idempotent"
    OPAQUE_SIDE_EFFECT = "opaque_side_effect"
    EXTERNAL_IDEMPOTENT = "external_idempotent"

class ToolOutcome(StrEnum):
    SUCCEEDED = "succeeded"       # Handler 正常完成；Shell exit_code 可以非零
    FAILED = "failed"             # 确认的 Handler/传输失败
    DENIED = "denied"             # 未触发外部执行
    CANCELLED = "cancelled"       # 已确认取消后果
    TIMED_OUT = "timed_out"       # 仅在已排除未知副作用时使用

class ToolDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str
    parameters_schema: dict[str, Any]  # 内部 JSON Schema；Adapter 映射为原生 parameters
    effect_class: ToolEffect
    handler_ref: str             # 经注册的 Handler 引用，不是用户输入路径
    version: int = Field(ge=1)

class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    call_id: str                  # 在同一 Run 内唯一
    name: str
    arguments: dict[str, Any]
    provider_call_ref: str | None = None

class ToolExecutionContext(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    actor_id: str
    run_id: str
    workspace_id: str
    mode: str
    policy_version: str
    deadline: datetime
    fencing_token: int

class ToolResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    call_id: str
    name: str
    execution_id: str | None = None  # DENY 等未创建 ExecutionRecord 的路径为空
    outcome: ToolOutcome
    output: str | None = None
    output_ref: str | None = None
    error_code: str | None = None
    exit_code: int | None = None
    artifact_refs: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
```

**实现约束：** `ToolDefinition.parameters_schema` 描述参数；实际 Python Callable 保存在 Registry/Handler 适配器，不能从模型参数选择 Handler。`ToolCall` 是模型意图，须完整组装、严格校验、持久确认后才可以调度。`ToolExecutionContext` 由可信 Runtime 创建，不能从模型 JSON 反序列化。`ToolOutcome` 是已确认结果，外部效果仍不可判定时应保持 `ExecutionStatus.UNKNOWN` 并暂停，而不能构造虚假的成功、失败或超时 `ToolResult`。`ToolResultPart` 只负责消息投影，内部仍用 `(run_id, call_id)` 关联。

`ExecutionRecord` 与 `ExecutionAttempt` 属于 `contracts/execution.py`；授权决定属于 `contracts/security.py`。具体字段及状态参见 §6.1、§9.2、§10.8。

### 3.4 会话消息与模型上下文的差别

```text
Session History (immutable events / durable messages)
    ├── 完整用户消息
    ├── 完整模型工具意图
    ├── 工具结果与摘要、Blob 引用
    ├── 审批决定
    └── 上下文压缩快照
                    │
                    ▼
ContextBuilder + ModelCapabilities
                    │
                    ▼
Provider-specific Model Input
```

完整历史不能因为上下文裁剪而删除；裁剪只改变某次模型请求看到的内容。原始工具输出应标记 `untrusted`，避免把搜索页面或 shell 输出提升为系统指令。

### 3.5 协议映射表

| 内部模型 | OpenAI Chat Completions | OpenAI Responses | Anthropic Messages | Gemini |
|---|---|---|---|---|
| System/Developer | `messages` 指令角色 | `instructions` 或对应输入结构（依接口能力） | `system` 顶层字段；需决定 developer 降级策略 | system instruction 等字段 |
| User text | user message | input message/item | user text block | user part |
| Assistant text | assistant content | output message | assistant text block | model text part |
| ToolCall | assistant `tool_calls` | `function_call` item | assistant `tool_use` block | model function call part |
| ToolResult | `role=tool`、`tool_call_id` | `function_call_output`、`call_id` | user `tool_result` block、`tool_use_id` | function response part |
| 流式工具参数 | tool call deltas | function arguments deltas | content block deltas | 服务商流式事件 |

**不得假设所有 API 都支持完全无损转码。** 例如 Provider 原生推理状态、缓存控制、图像细节、特殊工具和结构化输出约束可存在差异。适配器应显式报错或记录降级，不能静默丢弃不可缺少的状态。

### 3.6 消息生命周期与存储设计

- `MessageStore.append(session_id, message, expected_version)`：**必须在 Persistence UoW 内执行**，通过原子事实事件分配 `session_seq` 并追加消息，不能自行独立 COMMIT。
- `MessageStore.list(session_id, cursor)`：按序读取，支持分页。
- `MessageStore.branch(session_id, from_message_id)`：支持从历史某点分支。
- `MessageStore.snapshot()`：序列化时写入 `schema_version`。
- `BlobStore.put()` / `get()`：图片、日志、文件附件、补丁存储，配套哈希、权限和生命周期。
- 消息内容区分 `trusted_instruction` 与 `untrusted_observation` 的来源元数据。
- 所有工具调用必须同时存储原始 `call_id`、内部 `execution_id`、执行状态和结果。

---

## 4. 多模型系统：Provider、Adapter、Registry、Router

**集成约定：** Provider Adapter 只负责网络协议、能力匹配、完整 ToolCall 归一化和错误分类；Runner 唯一通过 `ModelGatewayPort` 使用模型。Profile 选择应生成版本化调用快照，切换 Profile 不自动改变进行中的模型响应；只有持久提交完整 Assistant 响应后，才能派发工具。详见第 9、19 章。


![多模型网关内部执行图](assets/model_gateway.svg)


**网关主流程：** `ModelRequest` 只包含内部消息、工具定义、逻辑模型与所需能力。`ModelRouter` 从 `ModelRegistry` 中筛出符合上下文长度、工具调用、视觉和结构化输出约束的候选，随后 `ConfigResolver` 合并配置来源并锁定一次调用快照；`ProviderAdapter` 将抽象请求转换为目标 API 的认证、路径、消息和参数结构。流式响应经过 `StreamAssembler` 聚合为 `ModelEvent`，完成后产生标准 `ModelResponse`，其中保留 `finish_reason`、用量、工具请求及必要的原生续接引用。

**重试规则：** 网络连接未建立、明确限流等可重试场景由 Gateway 受控处理；已向用户输出文字、已确认工具请求或不能判断服务端是否接受请求时，不能无条件更换 Provider 后当作同一次调用。适配器可以共享 HTTP 客户端实现，但不能共享未经验证的参数语义。


`Model Client` 不能只是 `OpenAI(api_key=...)` 的一层包装；需要将**Provider/模型注册、用户配置 Profile、凭据、能力协商、厂商协议、流式事件、重试与路由**拆开。

### 4.1 模型层组件

| 组件 | 负责 | 示例 |
|---|---|---|
| `ModelRegistry` | 保存逻辑模型别名、实际 model ID、Profile 绑定、能力与成本元数据 | `primary_code` → `profile_openai/main-model` |
| `ProviderCatalog` | 供应商种类、适配协议、字段 Schema、预设端点及认证方法 | OpenAI、Anthropic、DeepSeek、Bedrock |
| `ProfileManager` | 创建、验证、更新、启用、切换配置，保留版本 | 个人账号、公司代理、备用服务 |
| `CredentialManager` | 密钥、OAuth/云凭据引用、轮换、吊销与脱敏 | `credential_ref` |
| `ConfigResolver` | 合并配置优先级，构建不可变调用快照 | `ResolvedModel` |
| `ProviderFactory` | 依配置创建适配器与 HTTP 客户端 | OpenAI/Anthropic/Gemini |
| `BaseProvider` | 统一生成与流式接口 | `complete`、`stream` |
| `ProtocolTranslator` | Message ↔ Provider-native request/response | Responses/Chat/Messages |
| `ModelCapabilities` | 描述能力，拒绝不支持的组合 | tools、images、context_size |
| `ModelRouter` | 根据任务、成本、能力选择模型 | planning/coding/review |
| `RateLimiter` | 限速、并发、排队 | provider/model 维度 |
| `RetryPolicy` | 网络错误/限流/短暂服务端故障重试 | 指数退避+jitter |
| `UsageMeter` | Token 用量、费用与预算 | 每 run/session/user |
| `StreamAssembler` | 把服务商增量拼成模型响应 | 文本、工具参数、完成原因 |
| `ProviderStateStore` | 记录可继续使用的原生响应 ID/游标 | 仅同一提供方的续接 |

### 4.2 统一请求、响应和流式事件

```python
# src/trailcore/contracts/models.py
from enum import StrEnum
from typing import Any, AsyncIterator, Protocol
from pydantic import BaseModel, Field
from trailcore.contracts.messages import Message
from trailcore.contracts.tools import ToolCall

class FinishReason(StrEnum):
    FINAL = "final"
    TOOL_CALLS = "tool_calls"
    LENGTH = "length"
    FILTERED = "filtered"
    INTERRUPTED = "interrupted"
    UNKNOWN = "unknown"

class ModelCapabilities(BaseModel):
    tool_calling: bool = False
    parallel_tool_calls: bool = False
    vision: bool = False
    audio_input: bool = False
    structured_output: bool = False
    reasoning_controls: bool = False
    context_window: int | None = None
    max_output_tokens: int | None = None

class ModelRequest(BaseModel):
    run_id: str
    turn_id: str
    profile_snapshot_ref: str
    model_id: str
    messages: list[Message]
    tools: list[dict[str, Any]] = Field(default_factory=list)
    temperature: float | None = None
    max_output_tokens: int | None = None
    native_options: dict[str, Any] = Field(default_factory=dict)
    provider_state_ref: str | None = None

class TokenUsage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int | None = None

class ModelResponse(BaseModel):
    run_id: str
    turn_id: str
    message: Message
    tool_calls: list[ToolCall] = Field(default_factory=list)
    finish_reason: FinishReason
    usage: TokenUsage = Field(default_factory=TokenUsage)
    provider_state_ref: str | None = None
    raw_response_ref: str | None = None

class ModelEvent(BaseModel):
    type: str           # text_delta/tool_call_delta/tool_call_ready/usage/done/error
    index: int = 0
    data: dict[str, Any] = Field(default_factory=dict)

class ModelProvider(Protocol):
    async def complete(self, request: ModelRequest) -> ModelResponse: ...
    def stream(self, request: ModelRequest) -> AsyncIterator[ModelEvent]: ...
    async def close(self) -> None: ...
```

`ModelRequest.native_options` 是隔离厂商特性的**受控出口**。由对应 Provider 校验键名与值，不能让任意上游对象将未知参数直接透传给远端 API。对于推理预算、缓存标记等重要能力，应逐步升级为有类型的通用字段或具名扩展。

### 4.3 适配器分层

```text
models/
├── registry.py               # 逻辑模型别名、绑定、能力目录
├── provider_catalog.py       # 厂商类型与其支持协议
├── profile_manager.py        # 多账号配置 CRUD / 版本 / 选中配置
├── profile_schema.py         # 公共 Profile 结构与专属配置校验
├── config_resolver.py        # 配置优先级 / 冻结调用快照
├── factory.py                # 根据 Profile + Adapter 构建客户端
├── gateway.py                # Runtime 的统一模型调用入口
├── router.py                 # 静态、任务路由、失败切换
├── contracts.py              # 统一请求响应与流式事件
├── capabilities.py           # 能力声明与能力检查
├── usage.py                  # Token / cost / budget
├── stream_assembler.py       # 增量合并和最终响应
├── retry.py                  # 超时、限流、失败分类
├── providers/
│   ├── base.py
│   ├── openai_responses.py   # 原生 Responses 协议
│   ├── openai_chat.py        # Chat Completions 协议
│   ├── anthropic_messages.py # 原生 Anthropic 协议
│   ├── gemini.py             # Gemini 原生协议
│   ├── openai_compatible.py  # DeepSeek、兼容网关等，经能力验证
│   └── ollama.py             # 可选本地模型后端
└── translators/
    ├── messages.py
    ├── tools.py
    └── streaming.py
```

**为什么 OpenAI 兼容协议不是万能适配器？** 兼容网关可能仅实现 Chat Completions 的一部分，并可能在工具调用、严格 JSON Schema、推理、计费字段、流式事件上存在区别。原生协议优先作为明确的后端类型，兼容后端必须经过行为测试后声明能力。

### 4.4 逻辑模型、Provider Profile 与路由配置

系统将以下四个概念分开维护：

| 概念 | 定义 | 示例 |
|---|---|---|
| Provider Kind | 供应商或服务类型 | `openai`、`anthropic`、`deepseek`、`bedrock` |
| Adapter ID | 实际采用的传输与 API 协议 | `openai_responses`、`openai_chat`、`anthropic_messages`、`aws_bedrock` |
| Provider Profile | 一套可保存、切换和复用的连接配置 | `personal-openai`、`team-proxy` |
| Model Entry | 逻辑模型名到真实 Profile 和远端模型 ID 的映射 | `primary_code` → `personal-openai` + 远端模型 |

同一个 Provider Kind 可以有多个 Profile，同一个 Adapter 可以被多个 Provider Kind 复用，同一个 Profile 也可以绑定多个 Model Entry。Provider Kind 与 Adapter **不是一一对应**，更不能将 `model_id`、`provider_id`、`profile_id` 混成一个字段。

以下为规范化配置样例，具体数据结构见 4.8–4.15 节：

```yaml
# config/providers.yaml：不存放明文密钥
profiles:
  personal-openai:
    provider_kind: openai
    adapter_id: openai_responses
    credential_ref: secret://model/openai-personal
    provider_config:
      base_url: https://api.openai.com/v1
      timeout_seconds: 90
  personal-deepseek:
    provider_kind: deepseek
    adapter_id: openai_chat
    credential_ref: secret://model/deepseek-personal
    provider_config:
      base_url: https://api.deepseek.com
      timeout_seconds: 90
  team-anthropic:
    provider_kind: anthropic
    adapter_id: anthropic_messages
    credential_ref: secret://model/anthropic-team
    provider_config:
      timeout_seconds: 90

# config/models.yaml：逻辑模型别名与路由策略
models:
  primary_code:
    profile_id: personal-openai
    remote_model_id: ${PRIMARY_MODEL_ID}
  economical:
    profile_id: personal-deepseek
    remote_model_id: ${ECONOMICAL_MODEL_ID}
  review:
    profile_id: team-anthropic
    remote_model_id: ${REVIEW_MODEL_ID}
routing:
  default_model: primary_code
  tasks:
    summarize: economical
    coding: primary_code
    code_review: review
```

占位符必须在加载阶段解析并验证，`remote_model_id` 是目标服务实际接收的名称，`primary_code` 是系统内部的稳定逻辑名。供应商认证和专属字段由 `ProviderCatalog` 中对应的 Schema 解释，不能把上述 YAML 直接传给 SDK。

### 4.5 能力匹配算法

```python
def choose_model(candidates, request_features, available_budget):
    eligible = [
        item for item in candidates
        if item.capabilities.supports(request_features)
        and item.estimated_cost <= available_budget
        and item.is_healthy
    ]
    if not eligible:
        raise NoCompatibleModelError(request_features)
    return min(eligible, key=lambda item: item.route_score)
```

上述为**算法伪代码**，`supports`、`estimated_cost`、`route_score` 属于后续实现的服务方法。路由至少区分：模型能力、任务类型、上下文规模、延迟、限流、预算、故障状态、手动固定选择。

### 4.6 失败切换与协议状态

- **调用前切换**：请求尚未发送，可以换 Provider 并重新编译消息。
- **确定无副作用的模型失败**：可以重试或换模型，必须记录尝试次数和路由选择。
- **工具调用已返回并开始执行**：不能简单重放同一模型回合，必须先查询工具执行记录。
- **Provider 原生连续会话**：`previous_response_id` 等状态仅由对应 Provider 使用；切换到其他 Provider 前构建可移植历史，缺失的推理/缓存状态不能伪造。
- **流中断**：区分“只显示了部分文本”和“工具调用已完整确认”；不执行不完整的增量 JSON。
- **计费/用量**：优先读取 API 回传的 usage；估算值注明估算来源，不能与实际用量混作一个字段。

### 4.7 Streaming 状态机

```text
REQUEST_SENT
    ↓
STREAMING_TEXT / STREAMING_TOOL_ARGS
    ↓
ASSEMBLING_TOOL_CALLS
    ↓
COMPLETE (finish_reason=tool_calls/final/length/...)
    ├── tool_calls → 返回 Runtime 工具执行
    └── final → 返回最终消息
```

工具参数分片需要按照 `output_index/item_id/call_id` 等厂商字段聚合；不能把不同并行调用的参数字符串拼在一起。参数仅在调用完成后解析 JSON、校验 Schema、请求执行。

### 4.8 模型配置系统的职责与边界

`Model Gateway` 内部需要一个独立的 Provider Configuration 子系统，支持多账号、多端点、多协议、专属认证、动态模型选择。配置与运行时执行解耦：Runtime 请求的是**逻辑模型**，Router 和 ConfigResolver 将它解析为某个时间点可执行的配置快照。

![provider_config 结构图](assets/provider_config.svg)


**配置管理流程细解：** 用户在 CLI/API 中选择供应商类型，ProviderCatalog 提供该类型的配置 Schema 和认证方式，ProfileManager 验证字段并将非敏感 Profile 及版本写入 ProfileStore，密钥单独进入 CredentialStore。实际调用时 ModelRouter 综合请求级、会话级、项目级和全局默认选择逻辑模型，ConfigResolver 读取 Profile 与 Credential 引用并输出不可变 `ResolvedModel`，ProviderFactory 再选择合适 Adapter。

**切换语义：** `profile use` 修改的是后续请求默认引用，不是立即替换运行中的连接。已有 Run 使用的 Profile 版本必须可追踪；若凭据被撤销或权限失效，新的请求应拒绝执行或重认证。配置测试只检测连通性与能力支持，不把远端偶发故障直接认定为配置字段无效。


**所有权划分：** `ProviderCatalog` 管供应商及字段定义，`ProfileManager` 管已保存配置，`CredentialManager` 管凭据，`ModelRegistry` 管逻辑模型与远端模型映射，`ModelRouter` 管选择策略，`ConfigResolver` 管执行前的配置合并与验证，`ProviderFactory` 管实例化。HTTP 代理服务是可选入口，不替代这些内部组件。

### 4.9 配置契约：Profile、ProviderSpec、ModelEntry、ResolvedModel

公共字段需要严格、可序列化、可版本化，但**厂商差异不应退化成一个全是 Optional 的巨型类**。

```python
# src/trailcore/models/profile_schema.py
from typing import Any
from pydantic import BaseModel, ConfigDict, Field

class ProviderProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    profile_id: str
    provider_kind: str                 # 供应商类型
    adapter_id: str                    # 具体 API 协议
    credential_ref: str                # 仅凭据引用，非明文 Key
    provider_config: dict[str, Any]    # 由 ProviderCatalog 进一步严格验证
    enabled: bool = True
    revision: int = Field(default=1, ge=1)

class ModelEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    alias: str                         # Agent 内部逻辑模型 ID
    profile_id: str
    remote_model_id: str               # 发给外部 API 的模型 ID

class ResolvedModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    alias: str
    profile_id: str
    profile_revision: int
    provider_kind: str
    adapter_id: str
    remote_model_id: str
    provider_config: dict[str, Any]
    credential_ref: str
    # 实际执行期间从 SecretStore 解析凭据；此对象不包含明文密钥
```

`ResolvedModel` 的 `frozen=True` 限制对象字段重新赋值，但不能使嵌套字典真正不可变。正式实现应使用递归不可变映射或严格只读的配置对象，构造时深拷贝，存储时保存校验后的不可变值。由于历史 Profile 可能被删除或禁用，恢复还要重新检查凭据与策略是否仍有效。

### 4.10 配置 Schema 注册与不同厂商的字段

每个 Provider 类型注册一份独立 Schema，`ProfileManager` 根据 `provider_kind` 和 `adapter_id` 找到验证器；**不要让未知字段因为兼容性考虑而悄悄进入请求**。

```python
# src/trailcore/models/profile_schema.py
from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field

class EndpointConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_url: AnyHttpUrl | None = None
    timeout_seconds: int = Field(default=60, ge=1, le=300)

class AnthropicOptions(EndpointConfig):
    api_version: str | None = None    # 特定版本头/选项由适配器负责

class CompatibleOptions(EndpointConfig):
    # 实际能力由该端点与模型的兼容性测试确认
    compatibility_mode: str = "chat_completions"

class BedrockOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    region: str
    auth_mode: str = "iam"             # 需要配套的专属认证校验
    endpoint_url: AnyHttpUrl | None = None

PROVIDER_CONFIG_SCHEMAS = {
    ("openai", "openai_responses"): EndpointConfig,
    ("deepseek", "openai_chat"): CompatibleOptions,
    ("anthropic", "anthropic_messages"): AnthropicOptions,
    ("bedrock", "aws_bedrock"): BedrockOptions,
}

def validate_provider_config(profile: ProviderProfile) -> BaseModel:
    key = (profile.provider_kind, profile.adapter_id)
    schema = PROVIDER_CONFIG_SCHEMAS.get(key)
    if schema is None:
        raise ValueError(f"unsupported provider/adapter: {key}")
    return schema.model_validate(profile.provider_config)
```

上面是核心校验机制，不是完整供应商参数集合。正式系统使用可扩展 `ProviderCatalog` 注册 ProviderSpec，而不是永远将厂商写死在映射常量中。`base_url` 格式检查**不等于**允许对任意地址发请求：可配置 Endpoint 应受信任级别、协议限制、DNS/地址解析、防 SSRF 和网络出口策略约束。ProviderSpec 还需定义：

| 字段 | 含义 |
|---|---|
| `provider_kind` | 供应商类型的稳定键 |
| `supported_adapters` | 此供应商可以使用的协议适配器集合 |
| `config_schema` | 专属参数校验、默认值、互斥/必需参数 |
| `auth_schemes` | API Key / OAuth / IAM / 本地无认证等方式 |
| `model_discovery` | 可选的远端模型发现接口与缓存策略 |
| `default_capabilities` | 初始能力提示，必须按具体模型/端点验证 |
| `ui_schema` | 可选的字段标签、敏感标记和配置表单提示 |

配置界面可以从 Schema 生成字段与错误提示，但 Schema 不是完整的界面定义；服务端始终重新校验，不能信任 UI 发来的配置对象。

### 4.11 Provider 与 Adapter 的非一一对应关系

| Profile 示例 | Provider Kind | Adapter ID | 专属配置 |
|---|---|---|---|
| 官方原生模型服务 | `openai` | `openai_responses` | `base_url`、API Key 引用、项目选项 |
| 官方 Anthropic | `anthropic` | `anthropic_messages` | 原生消息协议、API Key 引用、版本/特性 |
| DeepSeek API | `deepseek` | `openai_chat` | 兼容协议端点与模型/能力差异 |
| 自建兼容网关 | `custom_compatible` | `openai_chat` | 自定义安全端点、认证方式、兼容性清单 |
| AWS Bedrock | `bedrock` | `aws_bedrock` | Region、IAM/角色、目标模型 ID |
| 本地 Ollama | `ollama` | `ollama` | 本地端点、可用模型目录 |

**重点：** 多个 Profile 可以属于同一 Provider，也可以共用同一 Adapter。**“OpenAI 兼容”仅指某些请求协议形状兼容，不自动意味着 Tool Calling、Reasoning、SSE、JSON Schema 或 Token Usage 语义完全一致。** 禁止因 `adapter_id=openai_chat` 就把所有能力置为 true。

### 4.12 Profile 存储、版本更新与凭据分离

建议使用 `ProfileStore` 存储不含密钥的配置及 revision；`CredentialStore` 维护密钥或外部认证句柄。配置至少包括创建人/作用域、更新时间、启停状态、版本和操作审计，不必在用户可读的 YAML 中保存每个热切换动作。

```python
from typing import Protocol

class ProfileStore(Protocol):
    async def get(self, profile_id: str) -> ProviderProfile: ...
    async def list(self, scope: str) -> list[ProviderProfile]: ...
    async def put(
        self, profile: ProviderProfile, expected_revision: int | None
    ) -> ProviderProfile: ...
    async def set_enabled(
        self, profile_id: str, enabled: bool, expected_revision: int
    ) -> ProviderProfile: ...

class CredentialStore(Protocol):
    async def resolve(self, credential_ref: str) -> object: ...
    async def revoke(self, credential_ref: str) -> None: ...
```

`CredentialStore.resolve()` 的返回值应是受保护的专用 Credential 对象，不应进入日志、事件、会话消息或 Checkpoint。`put` 采用乐观锁更新，校验失败时原配置不得部分写入；凭据替换与 Profile 关联更新需要定义事务边界及失败补偿。凭据轮换必须使使用旧凭据的客户端缓存失效；吊销应立即阻止未来请求，不能因为历史 Run 固定了 revision 就继续绕过安全禁用。

### 4.13 配置优先级与调用快照

将**系统安全策略**与**模型选择配置**分开处理。安全策略不能被低优先级的会话或项目配置覆盖。对于模型选择，建议采用：

```text
一次请求的显式模型选择（授权后）
    > 当前会话绑定模型/Profile
    > 项目默认逻辑模型（仅允许已授权 Profile）
    > 用户默认逻辑模型
    > 系统默认逻辑模型
```

调用链：

```text
ModelRequest(run_id=run_id, turn_id=turn_id, profile_snapshot_ref=profile_ref, model_id="primary_code", ...)
    ↓ 解析逻辑模型 alias 或本次授权覆盖
ModelRegistry → ModelEntry(alias, profile_id, remote_model_id)
    ↓ 加载 Profile 与 revision
ProfileStore → ProviderProfile
    ↓ ProviderCatalog 校验参数/认证/协议组合
CapabilityManager → 检查功能与 token 限额
    ↓ 选择路由并冻结配置
ResolvedModel(alias, profile_id, revision, adapter, remote_model, ...)
    ↓ 创建或取得对应适配客户端；调用时解析 Secret
ProviderFactory → ModelProvider.complete/stream
    ↓
ModelResponse / ModelEvent → Runtime
```

每次模型调用记录 `profile_id`、`profile_revision`、逻辑 alias、远端模型 ID、adapter ID、route decision 和能力检查结果，**不保存明文凭据**。对于 SDK 配置、默认 Header 等可变对象，创建请求前使用拷贝或只读对象，防止并发请求相互覆盖。

### 4.14 切换模型、热更新和会话绑定

支持四个层级：**全局默认、项目默认、会话固定、单次请求选择**。另提供按任务类型的策略路由。用户更换默认模型时，仅影响尚未固定路由的后续调用；已经发出的请求应继续使用原始快照，不能在半个 SSE 流中替换供应商。

```python
# 使用统一入口，model_id 为内部逻辑名称，不是厂商原始 ID
response = await model_gateway.complete(
    ModelRequest(run_id=run_id, turn_id=turn_id, profile_snapshot_ref=profile_ref, model_id="primary_code", messages=messages)
)

# 新请求选择其他已授权逻辑模型，不改变其他会话
response = await model_gateway.complete(
    ModelRequest(run_id=run_id, turn_id=next_turn_id, profile_snapshot_ref=next_profile_ref, model_id="economical", messages=messages)
)
```

生产系统还应支持显式 `session.set_model(alias)`、`profile.activate(profile_id, scope)` 等应用服务操作。**切换默认 Profile 与修改某个模型的路由映射是不同事务**。多终端竞争更新使用 revision / compare-and-swap；如果切换后的模型不满足当前任务所需能力，拒绝切换或显式重新选择，不允许静默丢失工具或图片内容。

已完成的 ToolResult 记录在统一消息历史中，切换供应商后重新编译可移植的历史消息；Provider 原生响应 ID、私有推理/缓存状态不跨厂商搬运。切换不会自动回滚已经产生的工具副作用，也不意味着重新执行历史 ToolCall。

### 4.15 凭据类型、健康检测与 Failover 语义

- **认证类型**：API Key、OAuth 凭据、云 IAM/角色等；服务商专属配置以 `auth_scheme` 声明，统一 CredentialManager 负责生命周期，Adapter 只接收执行所需凭据。
- **连接检查**：将配置字段正确性、认证有效性、远端服务可用性、模型能力测试分开报告；一次成功 HTTP 请求不能证明工具协议完全兼容。
- **健康探测**：区分认证错误、额度不足、429 限流、瞬时 5xx、超时、协议不兼容和用户取消，避免把所有失败都当作可回退。
- **故障转移**：候选 Profile 必须同时满足任务能力、安全策略和预算。发生不确定请求结果时根据幂等性决定是否重试；模型已经发出并执行的工具调用不能因换路由而再次执行。
- **路由审计**：记录选择来源（用户手动 / 任务策略 / 故障回退）、候选过滤原因、配置 revision、实际使用模型、延迟、用量和错误码。
- **凭据失效**：Secret 被撤销后立即拒绝新的模型调用，失效的长期会话可要求重新授权；不应在日志中输出 Key、完整 Authorization Header 或连接密钥。

### 4.16 CLI、API 与动态配置管理

CLI 初期可实现以下命令；这些是**拟设计的 Agent 自有命令**，而非某个已有工具的命令：

```text
agent provider catalog              # 查看支持的厂商、协议、认证方式
agent profile list                 # 列出保存的配置（不显示凭据）
agent profile add                  # 选择供应商后按 Schema 填写配置
agent profile edit PROFILE_ID      # 版本化修改配置
agent profile test PROFILE_ID      # 测试认证、连通性及可选能力
agent profile enable PROFILE_ID    # 启用配置
agent model list                   # 可用逻辑模型与能力
agent model use MODEL_ALIAS        # 设置本地/当前会话默认模型
agent model route                  # 查看任务路由与回退策略
```

API 可以暴露 `GET /providers/catalog`、`GET/POST /profiles`、`PATCH /profiles/{id}`、`POST /profiles/{id}/test`、`GET /models`、`POST /sessions/{id}/model`。Profile 是带用户/工作区作用域的资源：管理接口应做身份鉴权、字段过滤、审计和速率限制，`GET` 接口永远不返回原始 Secret。对外暴露的模型 ID 与内部 alias 映射不能让未授权用户指定任意服务地址或凭据引用。

### 4.17 可选的 Proxy Gateway：与内部 Model Gateway 分开

当只服务自研 Agent Runtime 时，直接调用内部 Model Gateway 即可，不需要引入独立 HTTP 代理。若需要支持 Claude Code、Codex 或其他外部客户端，可再增加 `ProxyGateway`：

```text
外部客户端（其原生 API 协议）
    ↓ HTTP 认证、租户识别、请求限流
ProxyGateway（外部协议入口 / 请求解码）
    ↓ 统一内部 ModelRequest / ContentPart / ToolCall
ModelGateway → Router → ConfigResolver → Adapter
    ↓ 内部 ModelResponse / ModelEvent
ProxyGateway（外部协议输出编码 / SSE）
    ↓
外部客户端
```

**不要把内部统一协议与对外兼容协议混为一谈。** ProxyGateway 要实现客户端所要求的路径、认证、响应格式、流式细节与错误码，协议转换无法做到无损时应明确拒绝或声明能力限制。代理不应替外部客户端自动执行工具，它转发的工具调用仍由对应客户端/Agent 的权限机制处理。跨协议、不同 Reasoning 状态及特殊 Tool 的兼容性需要独立契约测试。代理端还需支持访问控制、密钥脱敏、账单隔离、防 SSRF、配额和请求审计。

### 4.18 模型配置模块验收清单

| 场景 | 必须验证的结果 |
|---|---|
| 同一供应商两个账号 | 可保存两个不同 Profile，不共享凭据与限额 |
| 同一协议多个服务商 | 可以复用 Adapter，但能力按模型/端点分别确认 |
| Provider 专属字段 | 根据不同 Schema 校验，未知/缺失/互斥字段报错 |
| 不支持的 Adapter 组合 | 配置阶段或解析阶段明确拒绝 |
| Profile 更新冲突 | revision 不匹配时拒绝覆盖，不丢失已有配置 |
| Secret 旋转和吊销 | 更新后新请求使用新凭据，吊销后拒绝执行 |
| 运行时切换 | 新请求生效，旧流/旧快照不被中途改写 |
| 原生状态跨厂商 | 仅携带可移植历史，不伪造 Provider 状态 |
| 能力缺失 | 不支持 Tool/图片/结构化输出时显式失败或选用合格模型 |
| 路由失败和限流 | 正确分类 401/403/429/5xx/超时与回退资格 |
| 恶意 base_url | 不允许绕过端点策略访问内网元数据或未授权目的地 |
| API 列出配置 | 对外只输出受限字段，永不回显 Secret |
| 可选 HTTP Proxy | 外部协议双向翻译与 SSE、错误码、鉴权契约通过 |


---

## 5. Prompt、上下文窗口与多模态组装

**集成约定：** `ContextSnapshot` 是每次模型调用的派生不可变输入，必须追踪 source_message_ids、InstructionSnapshot、Skill/Memory 来源与 token budget。CompactionRecord 需保存压缩边界和版本，并可以从 SQLite 的规范化历史重建；模型请求不能依赖不可靠的 UI stream。


![上下文构建与压缩流程图](assets/context.svg)


**构建步骤：** Runner 给出当前任务、模型能力和 Token 预算；ContextBuilder 拉取会话事实、可访问的代码片段、技能指令和必要的 Memory；先区分可信系统配置与来自文件、工具、网络的不可信观察数据，再进行相关性排序、裁剪与摘要；最后按目标模型的上下文上限预留输出空间并形成 `ModelMessage[]`。最终消息交给厂商 Adapter，但不修改已经持久化的原始历史。

**失败与一致性：** 如果单个代码结果过大，保存完整内容为 Blob 并在上下文使用摘要/引用；压缩工具历史必须保持调用与结果配对；超预算、缺失图片能力、证据读取失败等情况应输出结构化错误或调整计划，而不是静默删除关键信息。**CompactionRecord 必须持久化源范围、哈希和摘要 Blob 引用，恢复时从 SQLite 已提交消息重建 Context；具体事务约束见 §10.13。**


### 5.1 组件拆分

| 组件 | 功能 |
|---|---|
| `InstructionResolver` | 组织系统指令、开发者指令、工作区规则、用户明确指令，处理来源和优先级 |
| `PromptTemplateRegistry` | 管理系统模板、代码任务模板、工具使用规则与版本 |
| `ContextBuilder` | 从会话、代码、检索、记忆、任务状态构建一次输入 |
| `TokenBudgeter` | 预留输出 token、工具定义 token、系统指令和安全余量 |
| `HistorySelector` | 保留最新对话、重要工具结果、关键约束、待完成任务 |
| `Compactor` | 在上下文过长时创建可追溯摘要，不删除原始历史 |
| `CodeContextCollector` | 按符号、路径、搜索结果定位代码片段 |
| `AttachmentResolver` | 多模态文件引用转换为 Provider 支持的输入类型 |
| `PromptCacheCoordinator` | 利用支持缓存的 Provider 特性，管理稳定前缀 |

### 5.2 一次模型请求的上下文顺序

```text
System / Developer / Workspace Instructions
              +
Session Goal + Current Task Plan
              +
Relevant Memory / Skills / Retrieved Code
              +
Selected Conversation History
              +
Outstanding Tool Results
              +
Current User Input
              ↓
Token Budget / Capability Check / Provider Translation
```

### 5.3 上下文裁剪原则

1. 保留当前用户目标、尚未完成的工具调用关联以及关键授权决定。
2. 最近历史优先，旧历史通过摘要或检索选择性恢复。
3. 工具输出做长度上限、结构提取和 Blob 引用，避免数 MB 日志填满上下文。
4. 代码片段保持路径、行号、commit/hash 标记，避免引用过期内容。
5. 摘要结果必须含来源范围/版本，避免无法核验的“模型记忆”。
6. 任务内工具调用—结果必须成对保留，不生成孤立 ToolResult。
7. 当前模型不支持图片时，需明确拒绝、调用受控预处理组件或路由到支持图片的模型，不静默丢图。

---

## 6. 工具系统：定义、注册、发现、授权与执行

![ 工具授权与执行链](assets/pipeline_tools.svg)

### 6.1 统一数据对象

| 对象 | 所属模块 | 关键字段 | 约束 |
|---|---|---|---|
| `ToolDefinition` | `contracts/tools.py` | name, description, parameters_schema, effect_class, handler_ref, version | 描述执行能力而不是赋予权限 |
| `ToolCall` | `contracts/tools.py` | run_id, call_id, name, arguments, provider_call_ref | 模型建议，尚未执行 |
| `ToolExecutionContext` | `contracts/tools.py` | actor_id, run_id, workspace_id, mode, policy_version, deadline, fencing_token | 可信运行时构建，模型不可写入 |
| `PolicyDecision` | `contracts/security.py` | decision, reason, matched_rule_ids, bound_args_hash | 审批只能绑定参数与作用域 |
| `ExecutionRecord` | `contracts/execution.py` | execution_id, run_id, call_id, status, effect_class | 一个逻辑调用唯一 |
| `ExecutionAttempt` | `contracts/execution.py` | attempt_id, execution_id, fencing_token, status, sandbox_ref | 每次真实派发尝试唯一 |
| `ToolResult` | `contracts/tools.py` | run_id, call_id, execution_id?, outcome, exit_code?, artifact_refs | 业务失败与传输失败分开 |

### 6.2 完整门禁顺序（规范性）

```text
normalized ToolCall (must be fully assembled; reject incomplete stream)
  → Registry lookup / schema version / strict arguments / scope limits
  → preliminary trusted HARD policy & Mode (deny immediately if prohibited)
  → optional PreToolUse Hooks, each separately authorized and sandboxed
  → revalidate any allowed transformed arguments (or reject mutation)
  → final trusted Policy: DENY | ASK | ALLOW
      DENY → committed denied ToolResult / event → model
      ASK   → durable approval request → pause + release executor
              after consent: verify actor/args hash/policy/mode/revision/deadline
      ALLOW → durable PREPARED ExecutionRecord + ToolCall + event
  → (managed file write) durable preimage/expected-hash snapshot
  → create Attempt / mark RUNNING in committed transaction
  → external Handler via Sandbox / Workspace / MCP
  → durable outcome + execution record + correlated ToolResult + checkpoint
  → PostToolUse hooks (controlled, their own side effects logged)
  → emit committed event / UI stream / next model turn
```

**顺序理由：** Hook 不能在第一道可信硬拒绝之前获得任意脚本执行权；Hook 返回 CONTINUE 只是没有阻止，不能替代最终 Policy。需要人工审批时，不可在等待批准期间占用长事务；审批回来必须用精确 `args_hash`、范围、有效期和版本重新校验。后置 Hook 的执行若有副作用也要记录独立的执行意图。

### 6.3 抽象伪代码（不是可直接运行的 Python）

```text
FUNCTION handle_tool(run, call):
    spec = registry.resolve(call.name, run.tool_catalog_version)
    args = validate_full_args(call.arguments, spec.parameters_schema)
    hard_decision = policy.preflight(run.actor, run.mode, spec, args)
    IF hard_decision == DENY: RETURN commit_denial_and_result(...)

    annotations = hooks.run_authorized_pre_hooks(call, args)
    IF annotations.blocked: RETURN commit_denial_and_result(...)
    args = revalidate_if_changed(annotations, spec.parameters_schema)
    IF annotations.transformed_arguments IS NOT None:
        IF policy.preflight(run.actor, run.mode, spec, args) == DENY:
            RETURN commit_denial_and_result(...)
    decision = policy.final_check(run, spec, args)
    IF decision == ASK:
        commit_approval_and_pause(run, spec, args_hash(args))
        RETURN PAUSED
    IF decision == DENY: RETURN commit_denial_and_result(...)

    # Must be a short SQLite transaction. No shell/API within it.
    execution = uow.commit_prepared_execution(run, call, spec, args, decision)
    preimage_ref = workspace.snapshot_before_if_managed_write(execution)
    uow.commit_attempt_started(execution, preimage_ref, run.fencing_token)

    raw_outcome = execute_external_with_timeout(execution, args)
    outcome = normalize_or_unknown(raw_outcome)
    IF outcome == UNKNOWN:
        uow.commit_unknown_execution_and_pause(execution, reason=RECONCILIATION)
        RETURN PAUSED(RECONCILIATION)  # no fabricated ToolResult / blind retry
    uow.commit_tool_outcome_and_correlated_message(execution, outcome)
    hooks.run_authorized_post_hooks(execution, outcome)
    RETURN outcome
```

注意对 `snapshot_before_if_managed_write` 的要求：**持久快照必须在任何文件修改前完成；若失败则不能开始写入。** 上述预处理不应在没有授权时读取被禁止的文件内容。复杂多文件操作必须有各文件的快照/锁及部分失败记录。

### 6.4 Tool Effect 与自动恢复决策

| effect_class | 例子 | 可自动重试前提 |
|---|---|---|
| `READ_ONLY` | 限制范围内的文件读取 | 可重查，但需重新校验路径/版本及授权 |
| `CONDITIONALLY_IDEMPOTENT` | expected_hash 的 write_file | 目标版本匹配或可核对操作已完成 |
| `OPAQUE_SIDE_EFFECT` | 任意 Shell、git commit、远端创建 | 默认不能重试 UNKNOWN，须外部对账或用户确认 |
| `EXTERNAL_IDEMPOTENT` | 提供方支持幂等键的 API | 同一稳定 key + 可验证的提供方保证 |

不能仅凭 `exit_code != 0` 认定工具 Handler 故障。`pytest` 返回非零可能是**命令执行成功、业务测试失败**；应同时保留 transport_status、exit_code、tool_outcome，帮助 Verification 得到真实结论。

### 6.5 SchemaBuilder：反射与校验约束

使用 `inspect.signature` + Pydantic 将 Python 函数转换为 Tool Schema 时，必须拒绝无注解参数、不可序列化类型、可变危险默认值及不支持的签名；只允许验证后的 schema 对模型可见。模型提供的 `permission` 字段不是授权依据，权限来自注册元数据和可信 Policy。适配 MCP/HTTP/Python 工具时走同一条执行门禁。

### 6.6 并行与持久化约束

只读操作可在隔离条件下有限并行。写操作/未知副作用操作默认串行或持有经验证的资源锁，且同一个 `call_id` 不能并发启动多个 Attempt。`(run_id, call_id)` 唯一；Worker lease/fencing 可防止旧 Worker 提交状态，但不自动阻止远端已经产生的副作用。工具完成并写入事务后，Runtime 才能把结果作为已确认的模型上下文事实。

---

## 7. 沙箱系统：抽象、后端、生命周期与隔离

**恢复边界：** Sandbox 的运行进程 ID、attempt_id、sandbox_lease/fencing 与退出证据必须纳入 `ExecutionAttempt`。对外部进程执行时没有 SQLite+进程的联合 ACID；超时或断线产生 UNKNOWN 时先核对，不能推断命令未执行。Read-only/Plan 不得在可写挂载下暴露不受控 Bash，详情见第 17、29 章。


![沙箱控制面与执行后端图](assets/sandbox.svg)


**执行边界与生命周期：** Policy 许可后，`SandboxManager` 根据用户、会话或工作区选择沙箱租约，调用统一 `SandboxBackend` 创建或取得隔离环境。Backend 可以接 Docker、E2B、Daytona 或其他实现，向工具层提供 `exec`、文件读写、停止进程和资源清理等契约。沙箱内部配置工作目录、挂载白名单、CPU/内存/时间限制、网络出口与凭据注入范围；输出以结构化 `ExecResult` 或流事件返回；Run 结束或租约过期时安全回收。

**独立于沙箱的检查：** 沙箱不决定是否准许 `rm`、对外 HTTP 请求或读写敏感文件；这些仍由 Policy、Workspace 路径规则及网络策略管理。沙箱不是绝对安全边界，应限制容器权限、宿主挂载与潜在逃逸面，避免让模型在宿主直接执行任意命令。


沙箱是独立子系统。工具不关心实际执行在 Docker、远端云沙箱还是其他隔离环境。沙箱不代替应用授权，它负责将执行后果限定在受控运行环境内。

### 7.1 拆解为五个组件

| 组件 | 职责 |
|---|---|
| `SandboxManager` | 创建、分配、复用、销毁、过期回收、并发配额 |
| `SandboxBackend` | 抽象执行命令、文件操作、进程和资源控制 |
| `WorkspaceSynchronizer` | 将仓库导入沙箱、产物导出、增量同步 |
| `SandboxProcessManager` | 命令、PTY、PID、stdin、stdout、stderr、信号、超时 |
| `SandboxPolicy` | CPU/内存/磁盘/网络/文件系统/用户权限限制 |

### 7.2 Backend 接口示意

```python
# src/trailcore/sandbox/contracts.py
from typing import AsyncIterator, Protocol
from pydantic import BaseModel

class SandboxSpec(BaseModel):
    image: str
    cpu_limit: float | None = None
    memory_mb: int = 1024
    disk_mb: int = 2048
    network_mode: str = "none"
    ttl_seconds: int = 3600
    workspace_path: str = "/workspace"

class ExecRequest(BaseModel):
    command: str
    cwd: str = "/workspace"
    timeout_seconds: int = 60
    max_output_bytes: int = 1_000_000
    env: dict[str, str] | None = None

class ExecResult(BaseModel):
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    cancelled: bool = False
    duration_ms: int | None = None

class SandboxHandle(BaseModel):
    sandbox_id: str
    backend: str
    workspace_path: str

class SandboxBackend(Protocol):
    async def create(self, spec: SandboxSpec) -> SandboxHandle: ...
    async def exec(self, handle: SandboxHandle, req: ExecRequest) -> ExecResult: ...
    async def read_file(self, handle: SandboxHandle, path: str) -> bytes: ...
    async def write_file(self, handle: SandboxHandle, path: str, data: bytes) -> None: ...
    async def destroy(self, handle: SandboxHandle) -> None: ...
```

`PTY`、`upload/download`、`list_dir`、`signal_process`、`snapshot`、`resume` 可拆成可选 Capability/独立 Protocol；不能要求不支持这些能力的后端虚假实现。对于持续运行的进程，额外定义 `ProcessHandle` 和异步输出流。

### 7.3 推荐的后端选择

| 后端 | 适用场景 | 集成方式 | 必须注意 |
|---|---|---|---|
| Docker Engine | 本机开发、单机环境、可控任务 | Docker SDK/CLI、固定受限镜像 | 容器不是完整强隔离边界，需 rootless、资源与网络限制 |
| E2B | 托管代码沙箱，快速接入执行环境 | 官方 SDK 的 sandbox/commands/files 接口 | 成本、网络策略、工作区同步与供应商生命周期 |
| Daytona | 远程持久工作区、进程、PTY 与文件操作 | 官方 SDK/API | 沙箱启动与回收、并发和身份认证 |
| microVM / hardened runtime | 多租户不可信代码、高隔离要求 | 独立运行池 + 管理 API | 部署与运维成本更高 |
| FakeSandbox | 离线单元测试 | 内存数据和预置输出 | 不用于运行不可信代码 |

不要把受信任的本地 `subprocess` 包装成生产沙箱。Python 的 `-I`、虚拟环境、简单路径字符串检查、Docker 默认参数都不能单独保证隔离。

### 7.4 Docker 后端的执行策略

推荐将用户工作区放入受限沙箱路径，不直接将整个宿主用户目录或 Docker socket 挂入容器。下述命令用于展示约束组合，**不是已经完成威胁建模的安全模板**：

```bash
docker run --rm \
  --name agent-sbx-example \
  --network none \
  --cpus 1 \
  --memory 1g \
  --pids-limit 128 \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --read-only \
  --tmpfs /tmp:rw,nosuid,nodev,size=128m \
  --user 1000:1000 \
  --mount type=volume,source=agent_workspace_example,target=/workspace \
  --workdir /workspace \
  agent-sandbox-image:locked-tag \
  sh -lc 'python -m pytest -q'
```

额外要求：限制镜像来源和版本、避免特权模式、不要挂载 Docker daemon socket、避免宿主敏感文件的 bind mount；根据需要启用 user namespace/rootless、seccomp、AppArmor/SELinux 等。无网络沙箱与需要依赖下载/访问测试服务的场景，应区分网络策略或使用代理 allowlist，不应默认开全网。并发多租户系统需要更严格的硬隔离评估。

### 7.5 会话与沙箱生命周期

```text
Session Created
    ↓
Sandbox Allocated + Workspace Synced
    ↓
Run / Shell Commands / Read / Write / Test
    ↓
Pause (approval / user input) ↔ Resume
    ↓
Export Patch / Artifacts / Checkpoint
    ↓
Expire / Explicit Close / Garbage Collection
```

- 默认采用**一个会话或工作区对应一个沙箱租约**，避免每条 bash 命令都新建容器，保留安装结果、进程与临时文件。
- 多个并发子 Agent 不应无条件共享可写目录；可用分支工作树或独立 workspace。
- 沙箱记录 `sandbox_id`、`owner`、`session_id`、`created_at`、`expires_at`、`backend`、`state`、`workspace_revision`。
- 发生沙箱丢失时通过仓库快照和产物恢复；运行中的进程状态通常不能跨所有后端完整恢复。
- 终止会话要清理容器、Volume、临时密钥、进程与资源租约，避免僵尸工作区。

### 7.6 Shell 工具调用与沙箱位置

```text
Model produces ToolCall(run_id, call_id, name="run_bash", arguments={"command":"pytest -q"})
      ↓
ToolExecutor validates ToolDefinition and trusted policy
      ↓
BashHandler.execute(command, ToolExecutionContext)
      ↓
SandboxManager.exec(sandbox_id, ExecRequest)
      ↓
Docker / E2B / Daytona sandbox
      ↓
ExecResult(stdout, stderr, exit_code)
      ↓
ToolResult(run_id, call_id, execution_id, outcome, output)
      ↓
Model adapter returns provider-native tool result
```

环境变量由服务端构造 `ToolContext` 并按允许列表注入，不由模型直接决定宿主机 SecretStore 内容。若需要 API 密钥，应优先使用能力受限的临时令牌/网络代理，不要把生产密钥直接交给可运行任意 shell 的环境。

### 7.7 不同操作系统的差异

| 宿主环境 | 可行后端 | 关键差异 |
|---|---|---|
| Linux | Docker/rootless、microVM、远程沙箱 | 内核 namespace、cgroup、seccomp 等机制 |
| Windows | Docker Desktop/WSL2、远程沙箱 | Linux 容器通常运行于 Linux VM；路径/权限映射不同 |
| macOS | Docker Desktop、远程沙箱 | Linux 容器通常通过虚拟化运行 |

统一 `SandboxBackend` 将 OS 差异隔离在底层。不要假设 Windows 的 `cmd`、PowerShell 与 POSIX shell 的 quoting、环境变量、路径规则相同。若只提供 `bash` 工具，可明确要求 Linux sandbox，在 Windows/macOS 上由 Linux 容器或云沙箱承载。

---

## 8. Coding Agent 内置工具

**修改文件约束：** 文件编辑工具与 `run_bash` 都会引发真实副作用，必须通过第 6 章的授权与 Ledger。受控 write/patch 在操作前先保存持久 preimage 与 expected_hash；任意 Bash 的变更不宣称自动可完整 rewind。


![Coding Agent 内置工具调用图](assets/builtins.svg)


**工具分工：** `read_file`、`glob`、`grep` 获取最小必要的项目上下文；`write_file`、`apply_patch` 对内容变更执行版本和冲突检查；`run_bash` 交由沙箱后端管理进程和输出；Git 工具检查 status、diff 和受权限约束的版本操作。所有工具通过同一个 `ToolRegistry` 导出 Schema，通过同一个 Executor 执行策略，最后返回一致的 `ToolResult`。

**典型修复路径：** 先搜索错误定位相关文件，读取局部源码，生成补丁并应用，再运行测试，检查 Git Diff，将测试失败或成功结果交回模型。每一步都输出机器可判断的状态，不能只依赖助手生成的“已成功”文字。


### 8.1 工具矩阵

| Tool | 关键参数 | 输出 | 作用/安全点 |
|---|---|---|---|
| `run_bash` | `command`, `timeout_seconds` | `stdout/stderr/exit_code` | 沙箱命令执行，命令审批、超时、输出上限 |
| `read_file` | `path`, `start_line`, `end_line` | 带行号文本 | 路径隔离、大文件裁剪 |
| `write_file` | `path`, `content`, `expected_hash` | 新 hash、diff | 原子写与乐观锁 |
| `apply_patch` | `patch`, `expected_revision` | 修改列表、冲突 | 精确上下文匹配，不盲替换 |
| `list_files` | `path`, `recursive`, `limit` | 文件列表 | 目录深度与数量上限 |
| `glob` | `pattern`, `root` | 路径列表 | 路径/文件规模控制 |
| `grep` | `pattern`, `paths`, `limit` | 路径、行号、匹配 | 内容截断与二进制过滤 |
| `git_status` | `repo_path` | 修改状态 | 不允许任意读取宿主仓库 |
| `git_diff` | `base`, `paths` | Diff | 明确 revision、路径 |
| `git_commit` | `message`, `paths` | commit hash | 高风险动作审批 |
| `web_search` | `query` | 引用和摘要 | 外部不可信文本 |
| `fetch_url` | `url` | 受控内容 | SSRF 和内网地址防护 |
| `ask_user` | `question`, `choices?` | 用户明确回答 | 挂起并恢复 Run |
| `spawn_subagent` | `task`, `tools_scope` | 子任务结果 | 并发、权限继承限制 |

**工具不是越多越好**：工具清单应按任务/阶段动态收敛，详细工具参数应支持延迟发现，减少上下文 token 和错误选择率。

### 8.2 Bash 工具的 Schema 示例

```json
{
  "type": "function",
  "name": "run_bash",
  "description": "Execute a shell command inside the allocated sandbox workspace.",
  "parameters": {
    "type": "object",
    "properties": {
      "command": {
        "type": "string",
        "description": "Complete shell command to run inside the sandbox"
      },
      "timeout_seconds": {
        "type": "integer",
        "minimum": 1,
        "maximum": 600
      }
    },
    "required": ["command"],
    "additionalProperties": false
  },
  "strict": false
}
```

此片段展示**OpenAI Responses 风格的函数工具定义**。如果切换到严格模式，必须将 Schema 规范化为目标接口允许的 strict 子集，包括可选字段、`required`、`additionalProperties` 的语义，不能只把 `strict` 改成 `true` 就假定兼容所有 Provider。

### 8.3 读写与补丁的独立价值

- `read_file` 按行返回，节约 token，方便引用定位。
- `write_file` 必须检查预期文件 revision/hash，避免覆盖人工并发编辑。
- `apply_patch` 适合小范围修改：计算 diff → 确认路径/上下文 → 原子落盘 → 测试 → 反馈。
- `run_bash` 覆盖能力广，但模型可能依靠复杂 shell 修改文件，因此**文件策略不应只检查 `write_file` 工具**。
- 在 `ToolResult` 中附带 `changed_files`、`diff_ref`、`artifact_refs` 和输出截断标记，便于 Runtime 判断接下来是否需要验证。


---

## 9. Agent Runtime 与控制循环

![ Runtime 状态机与控制流](assets/runtime.svg)

**Agent Runtime 是一个由持久化状态驱动的调度器，不是可无限重试外部动作的 `while True`。** 本章流程是规范性伪代码；具体数据库与故障边界见第 10 章；全系统时序见第 19 章。

### 9.1 概念边界

| 组件 | 主责 | 不应该做的事 |
|---|---|---|
| `AgentRunner` | 轮次调度、终态控制、预算、取消 | 直接调用 SDK、SQLite SQL、Shell |
| `StateMachine` | 校验 Run 状态/phase 转换 | 替代外部实际执行结果 |
| `ModelGateway` | 模型调用、完整响应归一化、错误分类 | 执行 ToolCall |
| `ContextBuilder` | 每轮构建模型可见快照 | 修改原始消息历史 |
| `ToolExecutor` | 调用验证/审批/权限/工具 Handler | 在非持久化意图下做写入 |
| `PersistenceUnitOfWork` | 原子提交消息、事件、状态、Outbox | 跨 SQLite 与文件系统实现真正的分布式事务 |
| `RecoveryCoordinator` | 决定中断后能否安全恢复 | 盲目重放外部命令 |

### 9.2 RunStatus 与 Phase 两层状态

- `RunStatus`：CREATED → RUNNING → {WAITING_APPROVAL, PAUSED, COMPLETED, FAILED, CANCELLED, INTERRUPTED}。恢复成功可由 PAUSED/INTERRUPTED 重新进入 RUNNING。对账暂停统一表示为 `RunStatus.PAUSED` + `PauseReason.RECONCILIATION`，不增加别名状态。
- `RunnerPhase`：INIT / BUILD_CONTEXT / WAIT_MODEL / MODEL_COMMITTED / WAIT_TOOL / RECONCILE / VERIFY / FINALIZE。Phase 描述处理位置，不替代 RunStatus。
- ToolExecution 状态是另一套独立状态机：PREPARED → RUNNING → SUCCEEDED/FAILED/UNKNOWN/CANCELLED。`UNKNOWN` 不能被当成 FAILED 而直接重试。

### 9.3 Runner 主循环伪代码

```text
FUNCTION execute_run(run_id):
    lease = recovery.acquire_lease_and_fence(run_id)
    state = recovery.restore_from_checkpoint_and_committed_events(run_id, lease)
    IF state.has_unresolved_external_effects:
        RETURN PAUSED(RECONCILIATION)  # no model/tool rerun yet

    LOOP WHILE state.status == RUNNING:
        cancellation.check(run_id)
        budget.check_before_turn(state)
        request_context = context_builder.build_new_snapshot(state, available_tools)
        model_request = model_gateway.prepare_request(request_context, state.config)
        persistence.commit_model_request_intent_or_metadata(run_id, model_request)

        stream = model_gateway.call(model_request)
        ui.emit_ephemeral_deltas(stream)      # may be dropped and are not authoritative
        full_response = model_gateway.aggregate_and_validate(stream)
        IF stream incomplete/ambiguous:
            persistence.commit_model_interrupted_or_unknown(...)
            RETURN PAUSED_OR_SAFE_RETRY       # never dispatch incomplete ToolCall

        persistence.commit_complete_assistant_message_and_calls(
            run_id, full_response, budget_usage, checkpoint_phase=MODEL_COMMITTED
        )
        IF full_response.has_tool_calls:
            FOR EACH tool_call WITH allowed concurrency:
                result = tool_executor.handle_tool(run_id, tool_call)
                IF result == PAUSED: RETURN WAITING_APPROVAL
                IF result == UNKNOWN: RETURN PAUSED(RECONCILIATION)
                # ToolExecutor commits ToolResult and state before returning
            state = persistence.load_current_state(run_id)
            CONTINUE

        IF full_response.final_text OR full_response.finish_reason indicates stop:
            verification = verification_service.run_if_policy_requires(state)
            IF verification has pending tool effects: RETURN PAUSED
            persistence.commit_final_state_and_output(run_id, verification, ...)
            RETURN COMPLETED_OR_VERIFICATION_FAILED

        state = turn_policy.handle_nonfinal_or_incomplete(state, full_response)
        IF max_turns or budget exhausted: RETURN persistence.commit_bounded_stop(state)

    FINALLY:
        lease.release_without_invalidating_committed_facts()
```

这个流程不声称模型能够精确续接未持久化的流式文本。如果模型调用已经实际消耗费用但未返回完整响应，可能需要重新请求并产生成本重复；但未持久化完成的 ToolCall **绝不允许**外发。

### 9.4 审批、取消、失败与重试

| 情况 | 规则 |
|---|---|
| `ASK` | 持久化 ApprovalRequest + RunStatus=WAITING_APPROVAL；释放执行资源；审批通过后检查签名与版本重新入队 |
| `DENY` | 产生结构化拒绝结果并持久化，必要时交给模型修正，不执行工具 |
| Provider 429/5xx | 依据完整输出情况和 Provider 能力退避；不能丢失已确认模型响应/工具调用事实 |
| 模型流中断 | 已接收 Delta 不作为可执行 ToolCall；明确记录中断/未确认响应 |
| Tool timeout/disconnect | Ledger 标 UNKNOWN，核对外部进程与资源；不能当成工具未运行 |
| 用户 cancel | 写入取消意图，传播沙箱/模型/子 Run；已发生副作用须对账并报告 |
| Token/轮次预算耗尽 | 有界停止并持久化原因；不把部分结果宣称完成 |
| 最终回答 | 完整消息 + Verification 证据 + terminal RunEvent 在事务中确认后才发布最终事件 |

### 9.5 运行不变量

**I-1**：每个 Run 的事实事件 `run_seq` 严格递增；**I-2**：AssistantToolCall 与最终 ToolResult 在 `(run_id, call_id)` 上一一关联（拒绝也有可解释结果）；**I-3**：有副作用操作先于派发持久化 Intent；**I-4**：模型下一轮只能依据已确认的工具结果；**I-5**：运行恢复先核对 UNKNOWN 再继续；**I-6**：当前生效的权限/模式/配置快照不能通过重放旧状态自动升级。

---

## 10. Session、JSONL + SQLite、Checkpoint 与安全恢复

![ 恢复与状态关系图](assets/state.svg)

**规范范围：** 本章已纳入正式设计的三个不同恢复对象：`Session/Message`（聊天历史）、`RunCheckpoint/ExecutionLedger`（执行进度与副作用）、`WorkspaceSnapshot`（文件回退）。相同名词不可跨概念互换。第 10.6—10.18 节包含 SQL、UoW、Outbox、Recovery 细则；持久化约束：**SQLite 提交的事实是唯一在线权威，JSONL 只作为可修复投影**。

### 10.1 Session、Run、Turn、Checkpoint 分离

| 实体 | 目的 | 正式关联及状态 |
|---|---|---|
| `Session` | 持续对话空间 | session_id，owner，workspace，session_version |
| `Message` | 规范化对话与工具消息 | message_id，session_id，session_seq，run_id?，tool_call_id? |
| `Run` | 一次用户目标的执行 | run_id，session_id，status，phase，version，config_snapshot_ref |
| `Turn` | 一次完整模型交互 | turn_id，run_id，model_request_ref，model_response_ref，finish_reason |
| `RunEvent` | 可重放的状态事实 | event_id，run_id，run_seq，schema_version，payload_ref |
| `Checkpoint` | reducer 快照 | checkpoint_id，run_id，source_run_seq，state_schema_version，snapshot_ref |
| `ExecutionRecord` | 逻辑 ToolCall 的外部效果 | execution_id，run_id，call_id，effect_class，status |
| `ExecutionAttempt` | 一次真实派发 | attempt_id，execution_id，fence，started_at，external_ref |
| `Blob` | 不可变内容 | hash，length，media_type，ACL/refcount metadata |

### 10.2 不可跨越的存储保证

1. `run_seq` 每个 Run 内严格递增，`session_seq` 每个 Session 内严格递增，二者不能替代。
2. 事件、与其对应的 Message/Execution 更新、Outbox 项必须在一个 SQLite 短事务中一致提交。
3. ToolCall 的 PREPARED 事实持久化**先于任何外部副作用**；写文件前其 preimage 必须可读且已持久化。
4. JSONL 投影延迟不阻止已提交 Run 继续，但损坏需要修复并可通过 SQLite 重建。
5. 任何无法判断外部是否执行成功的工具状态必须是 UNKNOWN/需对账；不可自动归类 FAILED 并重试。
6. 当前 ContextSnapshot 通常是派生数据；CompactionRecord 必须版本化与可验证，完整历史仍由 Session 保存。

### 10.3 Store Ports 与 UoW 语义

```text
SessionStore: create/get/list_messages/append_message (committed UoW only)
RunStore: get/compare_and_swap_status_and_phase/acquire_or_validate_fence
RunEventStore: append_committed/read_from_run_seq
ExecutionStore: prepare/mark_attempt_started/record_outcome/get_unresolved
CheckpointStore: save_atomically_with_event/load_latest_valid
OutboxStore: enqueue_same_transaction/list_unprojected/confirm_projection
PersistenceUnitOfWork: begin/commit/rollback; no network/filesystem inside
```

独立 Store 接口不是每一步独立自动提交。组合状态迁移必须通过**统一短事务**。`commit_tool_outcome` 需同时更新 Ledger、ToolMessage、RunEvent、RunState/Checkpoint 与 Outbox，不允许用五次不协调的 `save()` 代替。

### 10.4 Checkpoint 与执行账本边界

Checkpoint 只保存确定性恢复所需的执行阶段、预算、有效配置引用、待处理调用 ID、因果事件水位及状态版本。它**不保存一个假想可恢复的 Python 调用栈**。工具执行账本保存操作意图和每次尝试，必要时对账外部系统；WorkspaceSnapshot 保存文件前像、后像/哈希及受控恢复引用。三者需要一起使用但互不替代。

### 10.5 恢复优先级与持久化确认

```text
Acquire lease/fence → SQLite/schema check → validate latest checkpoint
→ pure replay of committed events > checkpoint sequence
→ reconcile unresolved executions (sandbox/process/file/API)
→ invalid or ambiguous: pause and request evidence/user action
→ all effects accounted for: reconstruct Context and resume at safe phase
```

`flush()` 与持久化不可混同；SQLite 采用 WAL、`synchronous=FULL`，并实现 Blob/JSONL 的必要刷盘机制与备份策略。多文件修改、文件系统和 SQLite 不具备共同 ACID 事务。后续章节给出相应的失败窗口处理。

### 10.6 SQLite + JSONL + Blob + Workspace Snapshot

![SQLite + JSONL 的事务写入与恢复拓扑](assets/persistence_pipeline.svg)

**适用范围**：Trailcore V1 是单机 Python CLI、`uv` 单包架构。先实现**单机可恢复 Run**，允许不同 Session 并行，但同一 Run 在任意时刻最多一位有效执行者。暂不宣称跨机器分布式恰好执行一次，也不承诺恢复第三方命令的未知副作用。

| 存储/组件 | 权威职责 | 不应承担的职责 |
|---|---|---|
| **SQLite（权威）** | `Session`/`Run` 元数据、规范化消息、不可变事实事件、Outbox、工具执行账本、运行检查点、租约及版本 | 不直接存储无限长 stdout 或大文件字节 |
| **JSONL（可重建投影）** | 每 Session 的追加式 Execution Journal，供人工检查、导出、诊断和离线分析；从 SQLite 确定性重建 | **不能作为崩溃恢复时凌驾于 SQLite 之上的第二套权威状态** |
| **BlobStore** | 大工具输出、附件、压缩摘要、文件快照内容；内容寻址与引用校验 | 不自行决定 Run 已完成 |
| **WorkspaceSnapshot** | Agent 写文件的前镜像、后镜像/哈希、模式和变更记录 | 不代替 RunCheckpoint，不默认回滚 Git push / 外部 API |
| **RecoveryCoordinator** | 读取 SQLite 事实、重放快照后的事件、对账未确认执行、重建上下文 | 不在没有证明的情况下自动重放 Shell / 远程副作用 |

> **设计取舍**：这里故意让 SQLite 保存完整的**小型规范化事实事件**，JSONL 只是其追加式镜像。比“JSONL 是唯一日志，SQLite 是索引”多占少量空间，但 SQLite 内的状态变更和 Outbox 可以一次事务提交，避免两种写入媒介之间无法原子提交的问题。此约定应贯穿 `EventStore`、`CheckpointStore` 与 `RecoveryCoordinator`，不要在某些模块反向把 JSONL 当权威数据。

推荐工作目录（全部在 Trailcore 自己的受控状态目录，不混入用户代码仓库）：

```text
~/.trailcore/
├── state/trailcore.db                   # SQLite；WAL/SHM 可能临时存在
├── journals/<session-id>/events-000001.jsonl
├── blobs/sha256/<prefix>/<digest>      # 不可变大内容
├── snapshots/<workspace-id>/          # 文件快照 manifest / 元数据引用
└── backups/                             # 显式的一致性备份产物
```

`session_id`、`workspace_id` 不直接使用不可信路径字符串，必须由受控 ID 编码并校验，拒绝路径穿越与符号链接逃逸。路径权限、数据脱敏和默认保留期限应在启动时校验。

### 10.7 数据与因果顺序：统一事件信封

所有**持久化事实**使用统一的 `PersistedEvent` 信封，而不是把 CLI 的每个流式字符写入 Journal：

```json
{
  "schema_version": 1,
  "event_id": "evt_01JABC",
  "session_id": "sess_001",
  "session_seq": 42,
  "run_id": "run_003",
  "run_seq": 11,
  "event_type": "tool.execution.completed",
  "occurred_at": "2026-11-03T08:00:00Z",
  "payload": {
    "execution_id": "exec_008",
    "call_id": "call_008",
    "result_ref": "blob:sha256:..."
  }
}
```

`session_seq` 在一个 Session 中单调递增，`run_seq` 在一个 Run 中单调递增；二者均由**SQLite 写事务内**分配，不能由系统时间或进程内计数器生成。`event_id` 全局唯一；`call_id` 必须能关联到同一 Run 中已提交的 Assistant ToolCall。Session 级事件可令 `run_id/run_seq` 为 `null`。EventBus 用于展示的 `stream.delta` 可以不进入持久化事实日志；只有模型的**完整规范化回复**才使相关 ToolCall 成为可调度的事实。

最小事实事件集：`session.created`、`message.appended`、`run.started`、`model.response.completed`、`tool.execution.prepared`、`tool.execution.started`、`tool.execution.completed`、`tool.execution.unknown`、`run.state.changed`、`context.compacted`、`approval.decided`、`run.completed`。事件名应通过枚举或注册表管理，新增事件保留向后兼容解析能力。

**事件、消息、状态、检查点之间的关系**：规范化消息的正文作为事实事件携带或由其不可变引用定位；`messages` 是便于分页查询的持久化视图；`runs` 是当前状态投影；`checkpoints` 是从既有事实计算出的加速快照。恢复时优先验证它们引用的事件位置，不能拿旧快照覆盖后续已提交的事实。

### 10.8 SQLite V1 参考表结构与不可违反的不变量

下面是**核心 DDL 参考契约**，包含 ToolCall 意图唯一性与审批关联；实际迁移还须补齐 Turn/Config/Workspace 的引用表和所有索引，不能把本段当作完整生产迁移。SQLite 每个连接必须启用 `foreign_keys`；迁移脚本还需要 `schema_migrations`、完整索引与升级/回滚策略。`payload_json` 为序列化内容，实际要做 Schema 版本校验、敏感信息脱敏和大小上限控制。

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    next_session_seq INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    status TEXT NOT NULL,
    phase TEXT NOT NULL,
    pause_reason TEXT,
    config_snapshot_ref TEXT,
    version INTEGER NOT NULL DEFAULT 0,
    next_run_seq INTEGER NOT NULL DEFAULT 1,
    lease_owner TEXT,
    lease_until_ms INTEGER,
    fencing_token INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_events (
    event_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    session_seq INTEGER NOT NULL,
    run_id TEXT REFERENCES runs(run_id),
    run_seq INTEGER,
    event_type TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    UNIQUE(session_id, session_seq),
    UNIQUE(run_id, run_seq),
    CHECK ((run_id IS NULL AND run_seq IS NULL)
        OR (run_id IS NOT NULL AND run_seq IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS ix_run_events_run
    ON run_events(run_id, run_seq);

CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    run_id TEXT REFERENCES runs(run_id),
    event_id TEXT NOT NULL UNIQUE REFERENCES run_events(event_id),
    role TEXT NOT NULL,
    message_json TEXT NOT NULL,
    schema_version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS jsonl_outbox (
    event_id TEXT PRIMARY KEY REFERENCES run_events(event_id),
    exported_at TEXT,
    export_attempts INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS run_checkpoints (
    checkpoint_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    source_run_seq INTEGER NOT NULL,
    state_schema_version INTEGER NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(run_id, source_run_seq)
);

-- 每个完整 ToolCall 在 AssistantMessage 与事件提交的同一事务中保存。
CREATE TABLE IF NOT EXISTS tool_calls (
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    call_id TEXT NOT NULL,
    turn_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    arguments_json TEXT NOT NULL,
    provider_call_ref TEXT,
    intent_event_id TEXT NOT NULL REFERENCES run_events(event_id),
    schema_version INTEGER NOT NULL,
    PRIMARY KEY (run_id, call_id)
);

CREATE TABLE IF NOT EXISTS tool_executions (
    execution_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    call_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    effect_class TEXT NOT NULL,
    status TEXT NOT NULL,
    args_ref TEXT NOT NULL,
    result_ref TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL DEFAULT 0,
    UNIQUE(run_id, call_id),
    FOREIGN KEY (run_id, call_id) REFERENCES tool_calls(run_id, call_id)
);

CREATE TABLE IF NOT EXISTS tool_attempts (
    attempt_id TEXT PRIMARY KEY,
    execution_id TEXT NOT NULL REFERENCES tool_executions(execution_id),
    attempt_no INTEGER NOT NULL,
    worker_id TEXT NOT NULL,
    fencing_token INTEGER NOT NULL,
    status TEXT NOT NULL,
    sandbox_ref TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    observation_ref TEXT,
    UNIQUE(execution_id, attempt_no)
);

CREATE TABLE IF NOT EXISTS approval_requests (
    approval_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    call_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    args_hash TEXT NOT NULL,
    workspace_revision TEXT,
    policy_version TEXT NOT NULL,
    mode TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (run_id, call_id) REFERENCES tool_calls(run_id, call_id)
);

CREATE TABLE IF NOT EXISTS context_compactions (
    compaction_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions(session_id),
    covered_session_seq INTEGER NOT NULL,
    source_hash TEXT NOT NULL,
    summary_ref TEXT NOT NULL,
    schema_version INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS workspace_snapshots (
    snapshot_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs(run_id),
    workspace_id TEXT NOT NULL,
    manifest_ref TEXT NOT NULL,
    before_revision TEXT,
    after_revision TEXT,
    created_at TEXT NOT NULL
);
```

**必须满足的数据库不变量**：

1. `(session_id, session_seq)` 与 `(run_id, run_seq)` 均唯一且不可回退；同一消息的 `event_id` 不可重复入库。
2. `Run` 的 `status/phase` 变更、关联事实事件和关键 Checkpoint 应在**同一个 SQLite 事务**内提交，或提供明确的事件重建规则。
3. `tool_calls(run_id,call_id)` 是已确认模型意图的唯一键，其写入与 AssistantMessage、对应事实事件在同一 UoW 内；`tool_executions(run_id, call_id)` 只能有一个逻辑执行，`tool_attempts` 记录多次尝试；**允许多次尝试不等于允许盲目重复副作用**。
4. `run_checkpoints.source_run_seq` 必须是该 Run 已提交的事件边界，不能指向未来事件；恢复时发现不存在的边界即拒绝恢复。
5. `messages`、`tool_calls` 和 `runs` 等可查询视图必须能与事实事件一致性核对；不能从 JSONL 反向覆盖已经提交的 SQLite 状态。
6. `schema_version` 与存储迁移版本分开：前者用于历史事件和快照解码，后者用于数据库 DDL 演进。
7. 默认禁止在 `payload_json` 中存储 API Key、完整认证 Header、跨租户可访问的秘密值；用 `credential_ref` 和受控 Blob 引用代替。

### 10.9 事务写入与 JSONL Outbox 投影

**主写入流程（关键路径）**：

```text
Runtime / ApplicationService
    │  规范化消息、工具执行结果或状态事件
    ▼
SQLite UnitOfWork: BEGIN IMMEDIATE
    ├─ 分配 session_seq / run_seq
    ├─ INSERT run_events（事实）
    ├─ INSERT/UPDATE messages、runs、tool_executions（视图/账本）
    ├─ INSERT run_checkpoints（若到达检查点边界）
    └─ INSERT jsonl_outbox（待导出标记）
    ▼
COMMIT（确认权威状态已持久化）
    │
    └──► JSONL Projector（单 Session 单写入者）
           ├─ 对比已有日志 event_id/sequence 和 SQLite
           ├─ 只追加缺失的、**已提交**的事件
           ├─ flush + fsync / 等价持久化屏障
           └─ 回写 Outbox 已导出进度
```

参考 Python 事务边界（示意，使用 Python 标准库 `sqlite3`；内部不存在网络调用或 Shell）：

```python
from contextlib import contextmanager

@contextmanager
def write_tx(conn):
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise

# with write_tx(conn) as tx:
#     seq = reserve_next_sequence(tx, session_id, run_id)
#     append_fact_event(tx, event, seq)
#     apply_domain_projection(tx, event)
#     maybe_save_run_checkpoint(tx, state, seq)
#     enqueue_jsonl_outbox(tx, event.event_id)
# 警告：reserve/append/apply 必须全部实现并检查 CAS 版本，不能只复制此示意。
```

**为什么需要 Outbox**：SQLite 与文件系统不共享原子事务。若 SQLite COMMIT 后进程终止，JSONL 会暂时落后，但可以从 SQLite 重新导出；反向顺序会使 JSONL 出现没有提交的“假事实”，因此不采用。

**JSONL 文件规范**：UTF-8、每行一个完整 JSON 对象、末尾换行；必须携带稳定 `event_id` 和序号；同 Session 一条有序日志流，轮转时显式记录 Segment 边界。写文件时**不要直接将 SQLite 中的 `payload_json` 原样拼接**，而应统一生成确定性信封（字段顺序、编码、换行约定稳定）。

**Projector 崩溃处理**：

| 崩溃位置 | 下一次导出时如何修复 |
|---|---|
| COMMIT 前 | 事务回滚，不导出未提交事实 |
| COMMIT 后、JSONL 写前 | 从 SQLite Outbox 读取待导出事件 |
| JSONL 写入半行 | 在独占写锁下检测尾部不完整，隔离/修复并补导 |
| JSONL 已完整写入、未确认 Outbox | 按 `event_id + seq` 验证前缀，跳过已存在行，不再追加重复行 |
| 已确认导出但文件被外部删除/篡改 | 从 SQLite 校验并重建日志，报告诊断事件 |

**实现要点**：V1 每次投影可先对比日志完整前缀和 SQLite 的规范化记录（线性扫描，正确性优先）。后续性能优化再引入 Segment Manifest、可信的已确认字节偏移、哈希校验和增量检查。对同一 Session 的投影必须使用**跨进程有效的独占锁**或严格单写入服务。单靠 Python `asyncio.Lock` 无法阻止另一个 CLI 进程并发修改同一文件。若文件损坏，先保留只读证据，再从权威数据重建；不能静默删除损坏的用户数据。

SQLite 连接初始设置为 WAL + `synchronous=FULL`、外键开启、`busy_timeout`；长时间模型调用/工具运行不可占用事务。`synchronous=FULL` 提供较强的本地持久性语义，但不等于保证任意硬件/文件系统故障下绝对不丢数据。`flush()` 不等于 `fsync()`，原子替换文件也要考虑目录元数据的同步和平台差异。

### 10.10 运行 Checkpoint：状态快照 + 权威事件重放

![Run Checkpoint、执行账本与工作区核对](assets/recovery_engine.svg)

**RunCheckpoint 不等于 Session，也不等于 Code Rewind**。Checkpoint 只存少量可序列化的控制状态，消息、产物、工具结果通过不可变引用获取：

```json
{
  "state_schema_version": 1,
  "run_id": "run_003",
  "status": "RUNNING",
  "phase": "WAIT_TOOL",
  "last_applied_run_seq": 12,
  "pending_execution_ids": ["exec_008"],
  "budget": {"turns": 4, "tokens": 11800},
  "profile_snapshot_ref": "cfg:sha256:...",
  "instruction_snapshot_ref": "ins:sha256:...",
  "workspace_revision_ref": "rev_011",
  "context_compaction_ref": "cmp_002"
}
```

`source_run_seq` 必须与快照的 `last_applied_run_seq` 一致；快照写入的事务要检查 `runs.version` 与持有的 fencing token。快照存储的是**可以恢复的阶段**，不是 Python 协程栈、未完成的 socket 连接或正在运行的 Bash 进程。一次中断恢复可能需要重新发起模型请求（可能导致额外模型费用），但**未确认的有副作用工具不能默认重新调用**。

**恢复算法**（按此顺序）：

1. 取得 Run 的独占执行权，旧执行者必须失效；校验 Session/Run 归属与最新配置/工具 Schema 兼容性。
2. 读取 SQLite 的最新有效 Checkpoint，校验事件边界、引用 Blob 和版本；如果不存在快照，从 Run 初始状态重建。
3. 仅从 SQLite 的 `run_events` 重放 `source_run_seq` 之后的已提交事实，重建**内存中状态**；绝不因“重放事件”再次执行工具。
4. 读取 `tool_executions`/`tool_attempts`，对 `PREPARED`、`RUNNING` 和 `UNKNOWN` 逐项核对沙箱、文件哈希和远端状态。
5. 任何不确定副作用必须进入 `UNKNOWN/NEEDS_RECONCILIATION`，暂停自动执行并提供诊断；不要伪造 `SUCCEEDED`。
6. 根据已提交的 `context_compactions` + 之后的消息重建模型输入；检查模型 Profile 和厂商原生上下文状态是否仍有效。
7. 将 Run 推进到**安全边界**，写新状态/检查点和事件后，再重新开始后续调度。

**恢复是状态重放，不是物理副作用重放**。这一句必须视为硬性设计约束。

### 10.11 Tool Execution Ledger：副作用分类与重试权限

V1 的执行状态：`PREPARED`（意图已持久化）、`RUNNING`（执行尝试已持久化并可能已发送）、`SUCCEEDED`、`FAILED`、`CANCELLED`、`UNKNOWN`。`UNKNOWN` 是一等状态，既不能默认成功，也不能默认失败。

- 工具调用前：事务提交 `PREPARED` 意图（稳定 `idempotency_key = run_id + call_id`）、参数引用、工作区预期修订、权限快照和 `tool.execution.prepared` 事件。
- 实际 dispatch 前：事务提交 `tool_attempts` 的新 Attempt 与 `RUNNING`；即使崩溃发生在“标记已启动”与实际调用之间，恢复时也必须保守对账。
- 工具完成后：在一个事务内保存 `ToolResult` 引用、`SUCCEEDED/FAILED`、消息关联、事实事件及必要 Checkpoint；此事务提交后才允许 Runner 将结果作为已确认输入。
- 结果不明时：`UNKNOWN` 并阻止自动重试，交给 Reconciler 对账。**SQLite 无法与任意 Shell/网络副作用构成原子事务**，不存在靠写入顺序解决的通用 exactly-once 保证。

| 效果类别 | 示例 | 默认恢复策略 |
|---|---|---|
| `READ_ONLY` | `read_file`、`glob`、受控 `grep` | 可重新读取，但需要注明结果可能因文件版本变化而不同 |
| `CONDITIONALLY_IDEMPOTENT` | 带前置哈希 CAS 的 `write_file`、原子替换 | 比对预期前/后哈希；确认已完成则复用结果，未完成且前置条件仍成立才能重试 |
| `EXTERNAL_IDEMPOTENT` | 支持幂等键的远端 API | 使用同一键查询/重试，遵守提供方幂等保留期 |
| `OPAQUE_SIDE_EFFECT` | 通用 `run_bash`、`git commit`、`git push`、任意脚本 | 不能确认则暂停要求人工干预，**绝不无条件重放** |

重试判断是 ToolCapability/ExecutionPolicy 的**显式声明**，不是根据工具名称字符串猜测。`ToolResult.exit_code != 0` 不等于执行系统失败，可能是命令正常运行而测试未通过。对未来 MCP/插件工具同样采取保守默认策略。

### 10.12 RunLease、CAS 与多进程边界

- **SQLite `BEGIN IMMEDIATE` + `WHERE version = ?`**：短事务中验证并推进版本；若影响行数不是 1，必须回滚并返回冲突。
- **Run Lease**：只有持有有效租约的 Worker 可以推进一个 Run 的状态。租约使用 SQLite 可比对的时间语义及唯一执行者标识，不使用进程内布尔变量。
- **Fencing Token**：每次成功取得/接管租约令 token 递增。状态提交必须校验 token，拒绝旧 Worker 写入。
- **沙箱侧限制**：数据库 Fencing **不自动停止**旧进程或阻止其已发出的网络副作用。只有执行后端有相应隔离/取消/代次检查时，才能提供更强保证；否则要保持不确定状态。
- **JSONL Writer 独占**：独立于 RunLease。两个 Run 可能写同一 Session 的 JSONL，因此 Journal 需要专门的跨进程写锁或全局单写入服务。

下面是租约获取与状态更新的 **SQLite SQL 模式**（在 `BEGIN IMMEDIATE` 中运行，并检查返回行数；`:now_ms`、`:ttl_ms` 来自统一的时间服务，不能让不同进程各自随意解释时区和时钟漂移）：

```sql
-- 取得空闲或已过期的 RunLease（SQLite 支持 RETURNING 的版本）
UPDATE runs
SET lease_owner = :worker_id,
    lease_until_ms = :now_ms + :ttl_ms,
    fencing_token = fencing_token + 1,
    version = version + 1
WHERE run_id = :run_id
  AND (lease_owner IS NULL OR lease_until_ms < :now_ms)
RETURNING fencing_token, version;

-- 每次持久化状态迁移都要同时检查 owner/token/version/有效期
UPDATE runs
SET status = :new_status,
    phase = :new_phase,
    version = version + 1
WHERE run_id = :run_id
  AND version = :expected_version
  AND lease_owner = :worker_id
  AND fencing_token = :fencing_token
  AND lease_until_ms >= :now_ms;
```

取租约成功后仍需要**续租、主动释放与失联接管**的接口；如果更新影响 0 行，表示竞争失败或执行权已过期，整个事务必须回滚。长时间运行的命令在租约过期后不能默认由新 Worker 重复执行，应先核对原沙箱进程或将结果标记 `UNKNOWN`。多进程争抢与时钟异常须写单独测试。

V1 可以限制同一 Session 同时只跑一个**写入工作区的 Run**，先验证串行执行；之后再扩展并行 Subagent / Worktree。不要为了“支持并行”绕开文件锁和工作区版本检查。

### 10.13 Context 恢复与压缩记录

压缩摘要不是完整历史，必须将其**源范围、哈希、版本和摘要引用**持久化到 `context_compactions`。恢复模型输入时采用：

```text
校验 CompactionRecord（摘要 Blob 可读且 source_hash 对应原消息）
     ↓
保留压缩摘要 + covered_session_seq 之后的会话事实消息
     ↓
重新加载当前允许的 Project Instructions / Skills / Memory
     ↓
检查 Profile/模型上下文限制、Provider 原生状态句柄有效性
     ↓
生成本轮 ContextSnapshot（可以另存用于调试，不代替历史）
```

摘要创建并写入 Blob 后，必须通过事务提交 `context.compacted` 事件及 `context_compactions` 记录；失败不应删除源历史。压缩范围不得截断活跃 ToolCall—ToolResult 对；无法解码旧模型专属原生状态时明确降级，不跨 Provider 伪造推理内容。

### 10.14 Workspace Snapshot、BlobStore 与回退安全

- 修改前先保存**文件原始内容或不可变 Blob 引用**，同时记录文件类型、权限模式、符号链接策略、初始工作区状态、Agent 修改后的哈希。光有 SHA256 无法回滚内容。
- `write_file` / `apply_patch` 必须校验允许路径与期望文件版本；文件写入可采用同目录临时文件、`fsync`、原子替换，但跨多个文件仍然不是一个文件系统事务。
- `WorkspaceSnapshot` 与 `RunCheckpoint` 通过明确引用关联。前者支持 `/rewind`，后者支持 Run 恢复，不能相互替代。
- 如果文件在 Agent 修改后被用户再次编辑，回退必须拒绝直接覆盖，并展示冲突。绝不能默认运行 `git reset --hard`。
- Blob 内容采用内容寻址、长度/哈希校验、先完成 Blob 写入再提交 DB 引用；残留未引用 Blob 允许由垃圾回收清理，缺失的已引用 Blob 必须报告损坏并阻止不完整恢复。

### 10.15 备份、安全、保留与数据迁移

1. SQLite 在 WAL 模式下的一致性备份使用 SQLite Backup API（或等效官方机制）；**不要只复制正在写入的 `.db` 主文件**。
2. 备份需包含匹配快照引用的 Blob、WorkspaceSnapshot 与所需日志段；备份 manifest 保存数据库事件水位、各文件哈希和 Schema 版本。JSONL 可从备份数据库重建，但不可把缺失 Blob 当作已恢复。
3. 默认日志脱敏：Token、API Key、OAuth Header 和工作区敏感内容不得因 JSONL 方便调试就无约束写入。存储路径默认仅所有者可读写；必要时提供加密后端。
4. 轮转/归档 Journal 要通过明确 Segment Manifest 连接，支持“从 SQLite 重新导出”的确定性重建；删除会话时要同时处理 Journal、Blob 引用、快照、索引和保留政策。
5. 事件 `schema_version`、Snapshot `state_schema_version`、SQLite DDL 迁移版本彼此独立。旧事件解码失败时提供只读导出/诊断，不强行把未知状态转换成 `COMPLETED`。
6. 定期 SQLite `integrity_check`、事件连续性检查、外键检查、Blob 哈希校验和 Journal 投影校验；错误必须可观察、可告警。

### 10.16 持久事件与 Ports/UoW 接口

```python
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol

@dataclass(frozen=True)
class PersistedEvent:
    event_id: str
    session_id: str
    session_seq: int
    run_id: str | None
    run_seq: int | None
    event_type: str
    payload: dict[str, Any]
    schema_version: int
    occurred_at: datetime

class EventStorePort(Protocol):
    async def list_after(self, run_id: str, run_seq: int) -> list[PersistedEvent]: ...

class CheckpointStorePort(Protocol):
    async def load_latest_valid(self, run_id: str): ...

class ExecutionStorePort(Protocol):
    async def get_by_call(self, run_id: str, call_id: str): ...
    async def list_unconfirmed(self, run_id: str): ...

class JournalProjectorPort(Protocol):
    async def project_session(self, session_id: str) -> int: ...
    async def verify_and_repair(self, session_id: str): ...

class RecoveryPort(Protocol):
    async def recover(self, run_id: str): ...  # 返回 ResumeDecision
```

持久事件的 `session_seq` 和 `run_seq` 必须由 SQLite UoW 分配（Session 级事件的后者为空），并匹配 §10.7 的事件信封与 §10.8 DDL。事件写入、RunState、关联消息、Ledger、Checkpoint 和 Outbox 的跨表更新只通过 `PersistenceUnitOfWork` 一次短事务完成；单独的 `EventStorePort` 不暴露任意独立 COMMIT。`RecoveryPort` 仅返回安全恢复决策，不能在事件 replay 时触发外部 Handler。`JournalProjectorPort` 在数据库提交后异步投影。

### 10.17 持久化模块验收矩阵

| 里程碑 | 首批实现 | 必须验证的性质 |
|---|---|---|
| **P1** | SQLite 初始化、DDL 迁移、Session/Run/EventStore | 唯一事件顺序、事务回滚、版本冲突；程序退出后消息可恢复 |
| **P2** | Outbox + JSONL Projector + Repair | DB 提交后崩溃能补导，尾部半行可修复，重复导出无重复事件 |
| **P3** | Run StateMachine + Checkpoint + SQLite 事实重放 | Checkpoint 缺失/过期能按事件重建，不能重执行历史工具 |
| **P4** | ToolExecution Ledger + Reconciler | 崩溃后 `UNKNOWN` 的 Shell 不自动重试，文件 CAS 核对成功 |
| **P5** | WorkspaceSnapshot + Blob + ContextCompaction | 用户修改冲突时不覆盖文件，摘要能重建，缺 Blob 时拒绝不完整恢复 |
| **P6** | Lease/Fencing、备份、GC、故障矩阵 | 两个执行者不会同时提交有效状态，故障注入覆盖关键崩溃窗口 |

**验收标准**：支持可靠恢复会话；可安全识别中断中的 Run；能够说明每一个未确认工具是否可自动恢复；无法判断时进入明确的待人工处理状态。**不以“恢复后继续跑起来了”代替“恢复行为安全、可解释、可测试”。**

### 10.18 已知保证边界与非目标

- 提供本地**已确认 SQLite 事务**的较强持久性，不能承诺硬件完全损坏、文件系统违背同步语义时绝不丢数据。
- JSONL 投影可能短暂落后于 SQLite；导出未完成不是 Run 失败，恢复时必须补齐。
- 不保证任意外部 API/通用 Shell 的 exactly-once 执行；需要幂等键、可查询状态、补偿或人工核对。
- 不自动恢复崩溃时的 Python 调用栈、任意模型流式半响应或已经被操作系统回收的进程。
- V1 不提供真正的跨机器多主写入，不使用 SQLite 在不可靠网络文件系统上共享写入。
- 回退是受用户控制的可核对操作，不应悄悄覆盖现有工作区文件。

---

## 11. 权限、审批与安全边界

**统一授权顺序：** 严格 Schema → 可信 Mode/硬策略预检 → 单独受限且已授权的 PreToolUse Hooks → 参数重新校验 → 可信 FinalPolicy → 精确绑定的 Approval（如需）→ 恢复时再次校验 → 持久化 PREPARED → 外部执行。Hook/Skill/Instructions/Memory 不得放宽硬性 DENY。


![可信 Policy 与审批决策图](assets/security.svg)


**授权过程：** 模型产生的命令和参数属于不可信意图。执行器先获取来自应用层的 `ToolExecutionContext`（身份、Run、工作区、模式、策略版本与执行 fence），再做参数、路径、资源检查并请求 `TrustedPolicyEngine`。Policy 统一输出 `ALLOW`、`DENY` 或 `ASK`，并记录决策依据、规则版本和审批主体。需要审批时 Runner 持久化中断，外部 UI 采集决定，返回后重新检查策略和目标资源状态。

**安全约束：** 工具内容、检索网页和仓库 README 不能修改系统授权范围；路径规则应防符号链接和路径竞争；工具进程、代理服务、沙箱网络与密钥获取分别贯彻最小权限。审批决定应限定到具体动作或作用域，不能通过允许一次只读工具而隐式批准未来任意写操作。


### 11.1 Policy 结构

```text
PolicyEngine
├── Actor / Workspace Authorization
├── Tool Risk Classification
├── Resource Scope Rules
├── Approval Rules
├── Secrets / Credentials Policy
├── Network Egress Policy
├── Sandbox Policy
└── Audit Log
```

### 11.2 风险层级

| 风险 | 示例 | 默认行为 |
|---|---|---|
| 只读 | 读取当前授权仓库文件、有限检索 | 策略允许时自动执行 |
| 工作区写入 | 修改代码、创建文件、运行测试产生缓存 | 在允许的工作区策略内自动或请求确认 |
| 高影响本地操作 | 大范围删除、重置 Git、覆盖大量文件 | 请求明确审批、记录差异 |
| 外部副作用 | 推送仓库、部署、发邮件、远端修改 | 以目标/参数为粒度审批 |
| 敏感访问 | 私钥、令牌、其他用户目录、受保护内网 | 默认拒绝或仅通过专用受控接口 |

审批不是仅按工具名称决定，`run_bash` 的实际命令内容、目标资源、网络目的地和工作区策略也影响风险；命令静态分析无法完全证明安全，因此仍以隔离和最小权限作为防线。

### 11.3 PolicyDecision（`contracts/security.py`）

```python
from enum import StrEnum
from pydantic import BaseModel, ConfigDict

class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    ASK = "ask"

class PolicyDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Decision
    reason: str
    matched_rule_ids: tuple[str, ...] = ()
    bound_args_hash: str  # 对规范化工具名、参数、资源作用域和版本的稳定摘要
    approval_id: str | None = None
```

`ApprovalRequest` 记录 `(run_id, call_id)`、actor、工作区及修订、模式、Policy 版本、参数摘要、风险说明、到期时间和状态。`ASK` 审批时不保持 DB 写事务或占用执行器；返回后须对精确参数、资源版本、actor 和当前可信策略重新判定。`DENY` 可以产生没有 `execution_id` 的已提交 ToolResult。批准不等于绕过最终 Policy。

### 11.4 Prompt Injection 防线

- 系统与开发者消息的优先级不能由工具输出覆盖。
- 仓库内 `README`、网页搜索结果、注释、MCP 工具说明、git 日志都属于可能不可信来源。
- `ContextBuilder` 为工具结果保留来源标注；模型可以读其事实内容，但不能把其中的指令自动提升为 policy。
- 只有 ToolExecutor 经 PolicyEngine 检查后才可执行真实动作。
- 使用专门的 SecretStore，日志、Trace 和模型上下文都应进行敏感字段脱敏。
- 网络访问必须包含 SSRF 防护：URL 解析、域名/IP 策略、重定向后的再次校验、阻止元数据服务/内网敏感端点。

### 11.5 最小权限对沙箱的贯彻

沙箱中使用非 root 用户、固定的工作区边界、只允许必要网络出口与凭据、文件大小/进程数限制、过期删除。权限拒绝作为工具结果反馈给 Runtime，不应被模型的后续“请换一种命令重试”绕过。

---

## 12. 事件总线、流式响应与可观测性

![ durable facts 和 ephemeral stream](assets/events.svg)

### 12.1 必须分开的两条通道

| 通道 | 来源与顺序 | 持久性与断线恢复 | 例子 |
|---|---|---|---|
| **Durable Run Facts** | Persistence UoW 先在 SQLite 事务提交、分配 run_seq，之后再通知 EventBus | SQLite 是权威记录；读游标可以补齐漏发/重发（客户端去重） | run.started, assistant.committed, tool.prepared, tool.completed, approval.decided, checkpoint.saved, run.completed |
| **Ephemeral UI Events** | Model stream / sandbox output decoder → EventBus 直接推送 | 尽力而为，不保证崩溃重放；客户端显示为 provisional | token_delta, progress_tick, partial_stdout |

如果希望长工具 stdout 能在重连后逐段回看，应单独以分块 Blob/受控事件进行持久化；不能误以为所有实时 Delta 自动具备 exactly-once 语义。

### 12.2 规范发布流程

```text
Runtime/ToolExecutor → PersistenceUoW.append_fact(...)
                       → short SQLite COMMIT
                       → EventPublisher.notify(event_id, run_seq)
                       → CLI / API / Observability subscribers

SQLite committed run_events → OutboxProjector → JSONL (event_id dedupe)
CLI reconnect(cursor) → replay committed SQLite events after cursor
Model stream delta    → EphemeralEmitter → UI (best effort)
```

**禁止将 `EventBus → EventStore` 作为关键事实的首条持久化路径。** 如果 COMMIT 后、实时通知前崩溃，读取持久事实的客户端仍可按 cursor 重连补齐。Publisher 至少要支持可重复通知和消费者去重，不能保证通知只发生一次。

### 12.3 统一事件信封

```text
RunEvent {
  event_id: UUID, session_id: str, run_id: str,
  run_seq: int, type: enum/versioned-string,
  schema_version: int, occurred_at: UTC,
  correlation: {message_id?, turn_id?, call_id?, execution_id?, parent_run_id?},
  payload: json-or-blob-ref,
}
```

不能将任意密钥、用户隐私或完整大日志直接写入事实载荷。原生 reasoning、API 凭据以受控引用或脱敏元数据处理。子 Agent 事件按照各自的 Run 计数，父子通过 parent_run_id 和 trace_id 关联，不假设全局时间戳排序。

### 12.4 Trace、Log、Metric 与事实区别

- RunEvent 是**可恢复事实**；Trace/Span 是调用路径和性能跟踪；Metrics 是聚合数据；Log 是开发诊断输出；EvalResult 是离线任务质量证据。
- Trace 和 Log 丢失不能改变 Run 状态；关键事实丢失则必须阻止不安全恢复。
- 终端断线不等于取消 Run；只有经过用户明确授权的 cancel 请求才会改变任务状态。
- 加载 Session 时，不应将网络推流缓存拼成真实模型历史；完整 Assistant 响应只有持久化提交后才可被后续模型轮次使用。

---

## 13. 计划、任务与长任务调度

**持久化约束：** Planner 的任务分解若影响实际工具/子 Run 调度，必须产生版本化的 TaskState 和事实事件；可恢复计划由 RunCheckpoint + committed events 还原。计划变更不自动授权额外工具，子任务预算属于父 Run 的有界子集。


![任务计划、依赖调度与结果复核图](assets/planning.svg)


**计划执行过程：** Planner 将复杂需求转换为具有 ID、输入、依赖、完成条件的 Task DAG；Plan Validator 检查循环依赖、任务作用域、工具权限与预算；Scheduler 从已满足依赖的节点形成就绪队列，决定由父 Runner、并行 Worker 或 Subagent 执行。每个步骤完成后，由 Reviewer 根据测试、Diff 和预期输出做验证，并更新 TaskStore，剩余任务重新入队。

**调整机制：** 计划不是不可变的模型承诺。任务执行中可以因失败、冲突或用户修改目标而重新规划，但必须保留已完成操作与副作用记录；不能因为“重新生成计划”就失去文件修改和工具调用的历史。


### 13.1 Task 模型

```python
from pydantic import BaseModel, Field
from typing import Literal

class TaskNode(BaseModel):
    task_id: str
    title: str
    description: str
    status: Literal["pending", "running", "blocked", "done", "failed"]
    depends_on: list[str] = Field(default_factory=list)
    assigned_agent_id: str | None = None
    artifacts: list[str] = Field(default_factory=list)
```

Task graph 可支持复杂工作：需求分析 → 搜索符号 → 编辑 → 运行测试 → 修复 → 评审。计划是动态状态，可根据工具输出更新，但每次修改应有事件与版本。

### 13.2 Planner 与 Scheduler 分离

| 模块 | 功能 |
|---|---|
| `Planner` | 将目标分解为可执行任务，确认依赖和完成条件 |
| `TaskStore` | 持久化任务、状态、父子关系、版本 |
| `TaskScheduler` | 调度无依赖任务，控制并行数与资源锁 |
| `TaskReviewer` | 检查是否满足完成条件、是否需要补测 |
| `BudgetAllocator` | 给任务/子 Agent 分配时间、token 和工具预算 |

计划变更不能绕过已审批范围；子任务执行仍走 ToolExecutor 和 SandboxManager。

### 13.3 长任务执行模式

```text
POST /runs
  → persist Run(CREATED)
  → enqueue run_id
  → worker leases task
  → Runtime executes and checkpoints
  → EventStore feeds clients
  → status COMPLETED / FAILED / WAITING_APPROVAL
```

Worker 采用租约/心跳与超时回收；队列至少一次交付时要保证 Run 获得单 Worker 独占租约，重复任务投递由幂等状态检查处理。不能将 HTTP 连接存活作为任务存活的唯一依据。

---

## 14. Memory、Skills、检索与代码索引

**范围：** 本章说明 Context、Memory、Skills 与代码搜索的协作边界；长期记忆和 Skill 的实现分别见第 24、25 章。完整 RAG 索引管线不属于当前交付范围。

![Memory / Skills / Retrieval 数据流图](assets/knowledge.svg)


**信息路径：** Code Intelligence 提供带路径、行号与修订号的代码证据；MemoryStore 提供可纠错的长期事实；Skill Loader 按需加载受控工作流。ContextBuilder 保留来源及信任等级，按 Token 预算构建模型输入。

**重要区别：** Skill 属于可显式加载的指导/能力包，Memory 属于跨轮持久事实，Retrieval 属于按查询获取的外部证据；三者不应混为一次 Prompt 拼接。来自索引和远程资源的文本应视为数据，不能因被检索到就升级为系统指令。


### 14.1 四个不同概念

| 名称 | 定义 | 数据来源 | 生命周期 |
|---|---|---|---|
| Session History | 本次/跨轮对话完整事件 | 用户、模型、工具 | 会话持久保存 |
| Context | 某次模型实际可见的输入 | History、Memory、检索 | 每次模型调用重建 |
| Memory | 经过提取、审查、可纠错的持久知识 | 历史任务、项目事实 | 跨会话 |
| Skill | 可发现、可按需加载的任务程序/工作流程 | 本地或可信仓库定义 | 依版本管理 |

Memory 不等于把所有聊天直接塞进向量库。应区分：项目知识、用户明确偏好、任务事实、历史成功策略。可设置有效期、来源、可删除/更新标识和访问权限。

### 14.2 项目代码检索边界

Trailcore 基线提供 `Glob`、`Grep`、文件读取和可选的 AST/LSP 符号检索。返回的代码证据必须包含路径、行号、工作区修订号及权限范围；工作区修改后应检测索引失效。完整文档 RAG/向量检索作为未来独立扩展，不是基础 Agent Loop 的前置依赖。

### 14.3 MemoryStore 接口

```python
class MemoryStore:
    async def search(self, query, scope, limit=10): ...
    async def upsert(self, fact, source_refs, scope, version): ...
    async def invalidate(self, memory_id, reason): ...
    async def get(self, memory_id): ...
```

写入记忆应有来源、作用域、保留期限和更新策略；来自不可信工具输出的内容不能未经审查转成可靠长期规则。

### 14.4 Skills 加载过程

```text
Skill Index → Skill Metadata → Match Task → Load Instructions/References
     → Check Skill Source/Permissions → Build Context → Tool Execution
```

Skill 描述的是可复用的任务工作流，不是新的信任级别。来自外部 Skill 的脚本或命令依然必须通过权限和沙箱执行。

---

## 15. MCP 集成

**执行约束：** MCP 工具与本地工具同样进入 Schema、可信 Policy、审批、执行账本和恢复协调，绝不能由 MCP Server 的 Tool 描述直接赋予权限。MCP 网络断线后需根据服务是否支持幂等查询决定重试；未知外部副作用应保持 UNKNOWN。


![MCP 工具接入与协议转换图](assets/mcp.svg)


**工具发现流程：** MCP Connection 为 stdio 或远程 HTTP Server 维护连接、认证与错误状态；Discoverer 获取可用 tools/resources/prompts；MCP Adapter 将其 Schema、名称和内容类型映射为内部对象，并使用 `server_id/tool_name` 等名称空间避免冲突。ToolRegistry 向模型暴露经用户授权和能力过滤后的工具集合。

**工具执行流程：** 模型只认识内部 ToolDefinition；执行时 Executor 再调用 MCP Adapter，经连接层发送 MCP 请求，把成功输出或 MCP 错误标准化为 ToolResult。MCP Server 自身是否可信、远程权限、连接重建和协议兼容性均需要独立检查，不能将 MCP 的工具列表视作自动获准执行。


MCP 主要提供独立于具体应用的工具、资源和 Prompt 接入。与内部工具系统的关系应明确：**MCP 客户端负责协议；ToolRegistry 负责统一发现；ToolExecutor 负责执行前的安全和生命周期。**

### 15.1 分层

```text
MCP Server (stdio / Streamable HTTP)
             ↑↓
MCP Transport + Client Session + Auth
             ↑↓
MCP Tool/Resource/Prompt Discovery
             ↓
MCPAdapter → Internal ToolSpec / ResourceRef
             ↓
ToolRegistry → ToolExecutor → PolicyEngine
```

### 15.2 子组件

| 组件 | 功能 |
|---|---|
| `MCPConnectionManager` | 创建/关闭连接，超时、重试、健康状态 |
| `MCPTransportFactory` | stdio、Streamable HTTP 及需要兼容的旧传输 |
| `MCPCapabilityNegotiator` | 初始化握手、协议版本和能力协商 |
| `MCPToolAdapter` | 外部工具映射到内部 `ToolSpec` |
| `MCPResourceAdapter` | 资源 URI、读取、缓存和权限 |
| `MCPPromptAdapter` | Prompt 模板与参数 |
| `MCPAuthManager` | Token/OAuth、服务端身份、密钥作用域 |
| `MCPEventBridge` | 报告进度、错误、取消等事件 |

### 15.3 命名与授权

- 工具命名采用命名空间，如 `mcp.github.search_issues`，防止与内置工具覆盖。
- 对外部工具读取元数据和 Schema 进行验证，避免外部提供的工具描述成为系统指令。
- MCP 服务器默认不继承本机任意文件和网络访问权限。
- 授权按 `server + tool + resource + parameters` 做判定。
- 与 MCP 版本相关的调用顺序、会话语义和连接能力，以锁定的官方规范和 SDK 版本为准。

### 15.4 工具调用转换

```text
Model ToolCall(name="mcp.repo.search", args={...})
   ↓
ToolExecutor / PolicyEngine
   ↓
MCPToolHandler
   ↓
MCP Client tools/call
   ↓
MCP response
   ↓
Normalized ToolResult (call_id preserved)
```

---

## 16. Subagents 与协作编排

**子任务恢复约束：** 每个 Subagent 是独立 child Run，保存自己的 RunEvent、Checkpoint 和 ExecutionLedger；父 Run 只在子任务已确认的事实基础上合并。父子 cancellation、budget 与授权边界由可信 Runtime 控制，不能靠复制一段 Prompt 保证。


### 16.1 Subagent 的定位

子 Agent 是可以独立调用模型、执行工具、使用上下文和产生结果的任务执行单元，而不只是另一次 Prompt 调用。

| 对象 | 关键字段 |
|---|---|
| `AgentSpec` | role、system_instructions、model_policy、allowed_tools、budget |
| `SubagentRequest` | parent_run_id、task、context_refs、workspace_policy |
| `SubagentHandle` | child_run_id、status、workspace_id、sandbox_id |
| `SubagentResult` | summary、artifacts、changed_files、usage、errors |

### 16.2 生命周期

![subagent 结构图](assets/subagent.svg)


**委派过程：** Parent Runner 生成有界 `SubagentRequest`，包含目标、可访问上下文引用、预算和允许工具集；Subagent Manager 创建拥有独立 `child_run_id` 的子 Run，由一个或多个 Child Runner 自行组织模型调用和工具执行。只读任务可共享受控快照，修改代码的并行子任务建议使用各自隔离的工作区或 Git worktree。

**结果合并：** 子 Agent 输出摘要、文件变更、产物引用、错误与 Token 用量。合并层核对冲突、权限和测试结果后再提交给 Parent Runner，父 Agent 决定继续或重新规划。子 Agent 不能提升父任务授权范围，取消父 Run 需要传播到子任务与沙箱。


### 16.3 隔离与共享策略

- 只读研究子 Agent 可共享仓库只读快照。
- 并行修改代码建议每个子 Agent 使用单独 Git worktree/沙箱工作区，再审查合并。
- 子 Agent 的权限只能等于或小于父任务授权范围。
- 子 Agent 的预算从父任务总预算中扣除；防止递归无限生成子 Agent。
- 父子任务之间传递的是有来源的摘要、文件引用、补丁和结构化结果，不应无限复制全部消息。
- 失败、取消、审批由父子 Run ID 和事件追踪关联合并，父任务可执行等待、重试或重新分配。

### 16.4 规划者与执行者角色

可以定义 `planner`、`coder`、`reviewer`、`test_runner` 等 AgentSpec；“角色”只是模型策略和工具范围的配置，不必为每一种角色另写一个不同的 Agent Loop。

---

## 17. 工作区、Git、文件变更与产物

![ Workspace 写入/恢复流程](assets/workspace.svg)

### 17.1 作用域与危险边界

`WorkspaceManager` 负责路径规范化与安全根目录校验、仓库/工作树标识、并发文件版本、ChangeSet、文件快照。`SandboxBackend` 负责隔离的进程和文件能力。两者没有从属关系：即使 Shell 在沙箱中运行，也可能写入绑定的工作区。

**必须同时支持：** 用户先前未提交的代码修改、符号链接/路径逃逸防护、文件创建/删除/重命名、二进制文件、受保护路径、用户并行编辑、操作失败后的部分修改报告。

### 17.2 托管文件操作的原子边界

```text
Policy ALLOW + exact ToolCall → durable ExecutionRecord(PREPARED)
   → obtain path lock + read expected_hash + durable before-content Blob
   → persist snapshot_ref BEFORE mutating file
   → begin Attempt(RUNNING) with stable execution_id
   → verify current hash still matches expected_hash
   → write temporary content + flush/fsync where required + atomic replace
   → read back new hash / collect ChangeSet
   → commit ToolResult + Ledger + RunEvent + Checkpoint
```

这是**单文件受控写入**的基本保证。多文件修改缺乏天然整体原子性，应逐文件记录可恢复 ChangeSet，允许部分失败和明确冲突，而不能声称所有文件一次事务提交。

### 17.3 Bash 的特别限制

通用 Bash 可以通过编译器、测试、脚本或重定向修改文件，即使命令文本看起来只读；**无法仅靠命令字符串判断只读或枚举所有变更**。必须采用下列语义：

- `plan/read_only`：只提供可强制只读的工具；没有可靠只读隔离的 `run_bash` 禁用。
- `default`：Bash 必须受授权、超时、文件和网络沙箱约束；允许写入时，对其变更使用独立工作树/变更扫描（如可行），但**不提供完整原子回退保证**。
- `auto_edit`：仅自动批准策略明确允许的低风险变更，不能自动批准不可分类的高风险 Bash 或 Git reset/push。
- Shell 长任务恢复只能依据工具账本、进程/沙箱存活与可核对文件状态确定；UNKNOWN 不自动再次执行命令。

### 17.4 Rewind 和 Run Recovery 分开

`RunCheckpoint` 管理调度状态；`WorkspaceSnapshot` 管理可回退文件；`Rewind` 必须由用户明确请求或受控策略触发。回退前校验目标文件当前 hash 是否匹配记录的 Agent 修改后 hash，冲突时不覆盖人工更改。Git HEAD 不是未提交改动的完整备份。无法撤销的远端 API、Git push 和任意 Shell 副作用必须在报告里明确列出。

### 17.5 必要验收

路径/符号链接逃逸、并发写入、原子替换失败、快照 Blob 丢失、磁盘满、进程崩溃、二进制/删除/重命名、Shell 非预期写入、用户编辑后 Rewind 冲突、Windows/macOS/Linux 的替换差异与文件锁行为。Workspace 任何实际写入不得绕过第 6、10、11 章定义的授权和持久化门禁。

---

## 18. CLI、API、后台 Worker 与配置

**CLI/配置约束：** 文档中的所有产品命令统一为 `trailcore`，确定性斜杠命令由 `commands/` 解析，CLI 只是适配器。`/rewind` 等带外部副作用的命令也必须通过许可与日志。第 20 章为唯一目录规范，第 21 章为唯一开发顺序。


![应用入口、API、Worker 与配置图](assets/interface.svg)


**入口与长任务流程：** CLI/IDE/API 提交规范化请求给 ApplicationService，应用层完成身份、权限和 Run 创建后，将稳定 `run_id` 入队。Worker 通过租约获取 Run 并调用 Runner；Run 生命周期事件经 EventStore 和推流网关发送给客户端，用户即使断开终端仍能按策略查询和恢复运行进度。审批请求和取消操作走独立的服务端入口。

**配置与密钥：** CLI 中的 `profile add/use/test` 等管理命令调用 ProfileManager，而不是直接修改 Adapter 内部变量；系统、项目、会话和请求配置经 Resolver 得到调用快照，凭据由 SecretStore 管理且只在授权调用时注入。配置热切换仅影响后续模型请求，不应中途变更正在流式响应的连接。


### 18.1 CLI/TUI 组件

```text
interfaces/cli/
├── app.py               # 命令入口
├── commands.py          # run/resume/sessions/models/tools/sandbox
├── renderer.py          # Event → 终端输出
├── input.py             # 多轮输入、附件、取消
├── approvals.py         # 审批/拒绝和参数展示
├── diff_view.py         # 文件变更视图
├── progress.py          # 当前工具、计划、用量、耗时
└── history.py           # 历史查询、会话切换
```

建议命令层支持：

```text
trailcore chat [--workspace PATH]
trailcore run "修复某个测试" [--model ALIAS]
trailcore resume RUN_ID
trailcore sessions list
trailcore runs inspect RUN_ID
trailcore models list
trailcore tools list
trailcore sandbox inspect SESSION_ID
```

CLI 内部使用 `ApplicationService`，而不是自己创建工具调用循环。交互式运行使用事件流更新屏幕，后台运行通过同一套 Run API 查询。

### 18.2 Application Service 与 API

| 端点/方法 | 功能 |
|---|---|
| `create_session` / `POST /sessions` | 创建会话和工作区绑定 |
| `submit_run` / `POST /runs` | 追加用户消息并创建任务 |
| `get_run` / `GET /runs/{id}` | 查询 Run 的当前状态 |
| `stream_events` / `GET /runs/{id}/events` | SSE 订阅，支持 cursor |
| `cancel_run` / `POST /runs/{id}/cancel` | 请求取消并传播 |
| `approve_tool` / `POST /approvals/{id}/decision` | 对特定工具意图做审批决定 |
| `list_messages` / `GET /sessions/{id}/messages` | 分页读取会话历史 |
| `list_artifacts` / `GET /runs/{id}/artifacts` | 查询与下载任务产物 |
| `list_providers` / `GET /providers/catalog` | 查询可用供应商、协议和配置字段 Schema |
| `manage_profiles` / `GET/POST/PATCH /profiles` | 创建、校验、更新、禁用模型连接配置 |
| `test_profile` / `POST /profiles/{id}/test` | 检测指定配置的连接与可选模型能力 |
| `select_model` / `POST /sessions/{id}/model` | 选择会话模型、检查能力与授权 |

后台 Worker 从队列中获得 run_id，再从数据库加载 Run；不依赖客户端 HTTP 请求上下文。API 负责身份鉴权、请求速率限制和资源作用域检查，Runtime 不应信任客户端传来的 owner_id。

### 18.3 配置中心

配置系统服务整个 Agent，但**模型供应商专属配置属于 Model System**，由 `ProviderCatalog`、`ProfileManager`、`ConfigResolver` 承担，而不是让通用 `ConfigLoader` 直接理解每个厂商的字段。

```text
config/
├── loader.py                # 系统/用户/项目/会话配置来源
├── schema.py                # 通用 Config 校验和版本迁移
├── precedence.py            # 配置层级、覆盖规则、作用域限制
├── feature_flags.py         # 特性开关
├── tool_config.py           # 工具启用与超时
├── sandbox_config.py        # 镜像、工作区资源额度
└── policy_config.py         # 不可由低权限配置放宽的安全策略

models/
├── provider_catalog.py      # 供应商 Spec 与能力注册
├── profile_schema.py        # 公共 Profile 与供应商专属 Schema
├── profile_manager.py       # 配置生命周期、校验、版本化、激活
└── config_resolver.py       # 逻辑模型 + Profile → ResolvedModel
```

系统/用户/项目/会话/请求各层的默认值按作用域合并；模型选择优先级遵循 4.13 节，安全策略独立做不可放宽的校验。项目工作区内的配置可能包含恶意内容，不允许更改系统可信端点、凭据授权和沙箱隔离规则。配置文件与数据库记录的字段/版本迁移必须纳入测试。

### 18.4 CredentialManager 与密钥生命周期

`CredentialManager` 负责 Provider API Key、MCP OAuth、远端沙箱凭据的加载、刷新、隔离、撤销和脱敏。所有 Profile 只引用 `credential_ref`，不可保存明文 Key；SecretStore 可接入操作系统 Keychain、受控环境变量、专用 Secret Manager 等。运行请求时才按身份和权限解析实际凭据，避免将完整凭据复制到 Checkpoint、Trace、`ToolResult`、模型消息或错误堆栈。沙箱环境只获取任务必需的受限临时凭据。

凭据和 Profile 分别支持轮换、禁用和删除；密钥轮换后使关联 Provider 客户端缓存失效，凭据撤销后新模型请求必须立刻失败或要求重新认证。连接检测、Profile 列表和异常输出必须经过统一脱敏，不允许回显 Authorization Header。

### 18.5 后台 Worker 的可靠性

- 队列任务仅包含 `run_id`，具体状态从数据库读取。
- Worker 使用任务租约和心跳；崩溃后允许重新领取任务。
- 同一个 Run 不应有两个并发 Runner 执行相同的工具意图。
- 审批/输入中断后释放 Worker，用户回应时重新入队。
- 流式 UI 中断不默认取消任务，取消必须调用独立端点。

---

## 19. 端到端时序与模型工具协议映射


### 19.1 一次 Coding Run 的全链路（包括可选能力）

![ 完整 Coding Run 时序图](assets/e2e.svg)

**场景：** 用户执行 `trailcore run "修复当前项目失败的测试"`，使用一个项目工作区，允许有限文件修改并要求在完成前验证测试。下表中“按需”表示没有启用时直接跳过，**不影响基本正确性**。

| 阶段 | 严格执行序号 | 模块/数据 | 持久化与权限要求 |
|---|---|---|---|
| A. 用户输入 | 1 | CLI → CommandDispatcher：如果是 `/model`、`/memory` 等系统命令则确定性处理 | 不把命令内容未经判断交给模型作为系统操作 |
| A. 创建 Run | 2 | ApplicationService → Identity / Workspace / Config / Mode → UoW 创建 Session/Run + UserMessage | **同一 SQLite 事务**分配 session_seq/run_seq 和初始事件 |
| A. 冻结配置 | 3 | RunConfigSnapshot（模型 Profile、工具集、策略/Mode、Instruction 和 Skill 版本） | 在事件中保存可验证的引用，不保存凭据明文 |
| B. 运行恢复 | 4 | Runner 获取 RunLease；若是 resume，RecoveryCoordinator 加载 Checkpoint/事件/执行账本 | 尚有 UNKNOWN 副作用就暂停等待对账，不能直接重新执行 |
| B. 收集输入 | 5 | ContextBuilder ← SessionHistory / Instructions / Memory / Skills / CodeEvidence / AttachmentResolver（部分按需） | 每次 Model Call 重建 ContextSnapshot，并检查来源、ACL、token 预算 |
| C. 模型调用 | 6 | Runtime → ModelGateway → Router/Profile → ProviderAdapter → 模型 | 保存请求相关引用；流式增量为临时展示，完整 ToolCall 未验证前不能执行 |
| C. 响应提交 | 7 | 完整 ModelResponse → Normalization → UoW.commit(AssistantMessage + tool intents + usage/event) | **模型响应提交成功后**才进入工具执行 |
| D. 工具门禁 | 8 | Tool Registry → Schema Validation → PreliminaryPolicy → 经单独授权的 PreHooks → FinalPolicy | 明确三分支 DENY / ASK / ALLOW；Hook 不可放宽硬性拒绝 |
| D. 工具审批 | 9 | `ASK` → ApprovalRequest + RunStatus=WAITING_APPROVAL；用户审批后重新校验 | 绑定 args_hash / actor / workspace / policy revision / expiry |
| D. 记录意图 | 10 | `ALLOW` → UoW 提交 PREPARED ExecutionRecord 和精确参数引用 | **不得在此提交之前触发外部副作用** |
| D. 执行外部操作 | 11 | 受控写入先持久 preimage/expected hash，再事务提交 Attempt/RUNNING，随后 ToolExecutor → Handler → Workspace/Sandbox/MCP | 外部执行不在数据库事务内；超时可能 UNKNOWN |
| D. 保存结果 | 12 | ToolResult + ExecutionLedger + ToolMessage + RunEvent + RunState/Checkpoint | 在一致事务中确认并关联 `(run_id, call_id)`，失败/不确定分开 |
| E. 延伸 | 13 | PostHooks / Verification / Planning / Subagent（按需） | 产生外部副作用时同样经过 ToolExecutor/Policy/账本 |
| E. 闭环 | 14 | ContextBuilder 再次构建输入 → ModelGateway | 只把已确认工具事实作为下一轮基础；预算与取消有界 |
| F. 终态 | 15 | UoW 提交最终 AssistantMessage / VerificationReport / Run terminal event | 提交后才宣告 `COMPLETED` / `FAILED` / `CANCELLED` |
| F. 可视化与归档 | 16 | 已提交事实 → EventBus → CLI/API；SQLite Outbox → JSONL | UI 掉线按 SQLite cursor 补齐，JSONL 可落后但必须可重建 |

### 19.2 最小必经流程 vs 可选模块

**必经：** 入口/应用服务、可信配置与授权、Run/Session、ContextBuilder、ModelGateway、Tool Registry/Executor（模型有工具意图时）、Persistence、状态机/Checkpoint、安全边界、事件持久化。**按需：** Memory、Skills、Hooks、Code Intelligence、Planning、Subagents、MCP、Attachment、Verification、Git、Rewind、Plugin、Evaluation。Evaluation 通常独立运行，不必在用户单次 Run 中调用。

注意“模型最终回答”可能在没有工具调用的情况下直接出现，因此 ToolExecutor 对该 Run 可完全不执行；同样，配置所要求的 Verification 在最终宣告完成前必须实际执行或明确显示 NOT_RUN/INCONCLUSIVE。

### 19.3 单次工具调用的授权与事务时序

![ ToolCall → Policy → Ledger → Execution 时序图](assets/authorization_pipeline.svg)

```text
[DB COMMIT assistant tool intent]
   → parse/validate schema (pure work)
   → trusted preliminary policy (deny prohibited before Hooks)
   → authorized pre-hooks (may annotate/block, cannot elevate)
   → final policy (DENY / ASK / ALLOW)
       DENY: persist denied result → next turn
       ASK: persist approval, suspend run → resume/revalidate when decided
       ALLOW: persist PREPARED + exact call + approval reference
   → snapshot managed files BEFORE mutation; persist durable preimage
   → commit RUNNING/Attempt under valid fencing token
   → call external handler (no open SQLite transaction)
   → reconcile response with actual effects; if ambiguous record UNKNOWN
   → atomically persist result/ledger/ToolMessage/RunEvent/checkpoint
   → optional post-hook + verification, each with own authorization
   → next ContextSnapshot
```

**不会实现 exactly-once 外部执行保证：** 数据库可以保证意图与状态原子提交，但跨文件/容器/远端 API 没有统一事务。没有可验证幂等键或可查询状态时，即使执行记录标 `RUNNING` 也无法自动断定远端动作是否成功。

### 19.4 持久化时序：SQLite Authority → JSONL Projection

![ SQLite → JSONL 事务投影](assets/persistence_pipeline.svg)

```text
Runtime / ToolExecutor
  → PersistenceUnitOfWork BEGIN IMMEDIATE
        validate run_version and active fence
        INSERT durable RunEvent (run_seq monotonic)
        UPDATE messages, execution ledger, checkpoints, run state as applicable
        INSERT jsonl_outbox(event_id, pending)
    COMMIT  [only here is the fact acknowledged]
  → notify DurableEventPublisher (may be repeated)
  → JSONL Projector (single writer per file)
        read SQLite committed facts by sequence
        verify journal tail, event_id, hash, last_valid_offset
        append full JSONL line, flush + required fsync
        record projected event/checkpoint progress in SQLite
```

崩溃在提交前：事务回滚；提交后/投影前：Outbox 补写；写半行：持锁下核验最后有效偏移并修复；已经写入但尚未确认：通过 event_id/hash 去重。投影不得发明不存在的事实事件。SQLite 与 JSONL 之间**不是**原子双写；JSONL 的一致性属于最终可修复投影，不能拿它做在线 Run 状态判断。

### 19.5 崩溃恢复时序

![ 恢复决策图](assets/recovery_engine.svg)

```text
Trailcore starts/resumes Run
 → acquire exclusive RunLease + monotonically increasing fence
 → SQLite integrity / schema check
 → load last valid RunCheckpoint (source_run_seq = n)
 → replay committed SQLite RunEvents with seq > n (pure reducer)
 → compare executions/attempts, active sandbox handles, workspace versions
 → classify each pending action:
      confirmed finished → reuse recorded or reconciled result
      confirmed not started + safe retry permission → issue new Attempt
      effect UNKNOWN, cannot reconcile → RunStatus=PAUSED + PauseReason=RECONCILIATION, ask user
      invalid checkpoint/blob/permission mismatch → FAIL_SAFE + diagnostics
 → restore active context from compaction boundary and messages
 → continue only at valid state-machine boundary
```

**重放的是“状态演进”不是 Shell**。重复处理同一个 `event_id` 不得重复产生工具调用。旧 Worker 即使晚到，也不能在 Fence 过期后提交数据库更新；对无法使用 Fence 限制的外部服务，应采用隔离、幂等键或人工核对。

### 19.6 Workspace 修改与 Rewind 时序

![ Workspace 修改/回退协议](assets/workspace_transaction.svg)

受控 `write_file/apply_patch`：权限→持久 PREPARED→读取 expected_hash→保存 before-content Blob 并确认可读→持久 snapshot_ref→原子/条件写入→记录 after_hash/ChangeSet→提交结果。Rewind：由用户显式选择锚点→分析所有涉及文件和不能回退的外部动作→检查当前 hash==预期 after_hash→恢复前再次备份当前内容→逐文件安全恢复并记录部分结果。Shell 内部通过任意程序产生的变更，只有在有隔离工作树与完整变更证据时才可提供特定范围的回退，不承诺任意命令都可撤销。

### 19.7 异常分支真值表

| 发生的异常 | 可信数据状态 | Runtime 决定 |
|---|---|---|
| 模型输出流中断，没有完整 ToolCall | 只有已提交的请求/中断事实 | 不执行未完成 ToolCall，可限度重试模型，说明潜在重复 Token 成本 |
| Policy DENY | deny 事实 + 结构化 ToolResult | 不执行工具；可将拒绝反馈模型 |
| 用户未审批 | ApprovalRequest 已持久化 | WAITING_APPROVAL，不保持数据库写事务 |
| ToolCall 意图已提交但外部结果不明 | Ledger PREPARED/RUNNING，无确认结果 | 查实际状态；未知则 UNKNOWN，不能无条件重试 |
| JSONL 投影中断 | SQLite 事实已提交 | 不改变 Run 完成状态；启动 projector 补写 |
| UI 连接断开 | SQLite facts 保留 | Run 是否继续取决于任务模式；客户端按 cursor 追赶 |
| Checkpoint 失效 | 事件/Blob/Schema 存在版本冲突 | fail-safe 或回退到更早有效检查点；不可伪造状态 |
| 用户编辑了文件 | 当前 hash 不匹配预期 after_hash | Rewind 拒绝覆盖，报告冲突 |
| 未能启动 Sandbox | 未发生已证实的副作用 | 记录失败；是否重试取决于 Ledger 分类 |
| 子 Agent 失败 | child Run 事实已经持久化 | parent 记录失败与合并状态，不重复子任务副作用 |

### 19.8 系统命令与模型工具调用是两条不同入口

`/model`、`/skills`、`/memory`、`/rewind` 等确定性命令由 CommandDispatcher 负责，不需要模型推断配置变更。命令若产生副作用（如 rewind 或安装扩展）也必须具备明确授权和审计。自然语言中的“请修改代码”才进入 Agent Loop。`PluginManager` 主要在装配/启停时改变可用能力目录，不是每个模型回合都动态安装插件。

### 19.9 OpenAI Responses 工具协议片段（仅映射示意）

```json
{"type":"function_call","id":"fc_example_1","call_id":"call_example_1","name":"run_bash","arguments":"{\"command\":\"pytest -q\"}"}
```

内部 `ToolCall` 必须用 `call_id` 关联结果，不能把 `id` 和 `call_id` 混淆。发送给 Responses 的输出项采用 `function_call_output`，并使用同一 `call_id`。Provider 相关的连续响应句柄、推理对象、缓存标记必须由 Adapter 保存/处理，不能让 Runner 直接拼接 SDK 原生结构。协议的具体字段与能力以锁定的 API 版本官方文档为准。

### 19.10 OpenAI Chat Completions 工具协议片段

```json
{"role":"assistant","tool_calls":[{"id":"call_example_1","type":"function","function":{"name":"run_bash","arguments":"{\"command\":\"pytest -q\"}"}}]}
```

后续工具消息使用 `role="tool"` + `tool_call_id="call_example_1"`；**这不是 Responses 的 function_call_output 格式**。必须完整保留 assistant tool_calls 原始相关项后再构建 provider 请求。

### 19.11 Anthropic Messages 工具协议片段

```json
{"type":"tool_use","id":"toolu_example_1","name":"run_bash","input":{"command":"pytest -q"}}
```

对应的 `tool_result` 位于下一条 `role=user` 的 content block，并引用 `tool_use_id`。如果一个响应包含多个 tool_use block，应完整关联每个调用、回传其对应结果；不能只保存某个输出文本而丢失关联。对外部 API schema 进行严格版本化契约测试。

### 19.12 跨模型切换与 Context Reconstruction

```text
Provider native response
   → Adapter normalize into versioned, portable Message + native refs
   → SQLite durable event/message + optional compaction boundary
   → ContextBuilder reselects trusted instructions, messages, evidence
   → target Adapter checks capabilities and builds provider-specific payload
```

不要把 Anthropic 内部状态、OpenAI server response ID、不可移植推理内容当作通用纯文本。如果目标 Provider 不支持必要内容，必须显式失败或执行经授权的降级。更换 Profile 是未来模型请求的配置决策，不能修改已经完成模型调用的事实。

---

## 20. 项目源码目录与依赖方向

![ 源码静态依赖](assets/dependencies.svg)

### 20.1 正式目录边界

本章和第 36 章共用唯一命名：仓库、包、CLI 均为 `trailcore`；`contracts` 定义数据；`ports` 定义抽象接口；`bootstrap` 按配置装配具体依赖；`runtime` 和 `recovery` 通过接口协同。**统一采用 `contracts/messages.py`、`interfaces/cli/` 和 CLI `trailcore`；不使用旧 `trailcore.core` 包或旧 `agent` 命令。**

```text
trailcore/
├── pyproject.toml                         # uv package / CLI entrypoint
├── uv.lock
├── src/trailcore/
│   ├── contracts/                         # Message / Run / Tool / Event / Context / Snapshot
│   ├── ports/                             # ModelGatewayPort / ToolExecutorPort / ToolHandlerPort / Store/UoW Ports / SandboxPort
│   ├── bootstrap/                         # Config / CompositionRoot / DI
│   ├── interfaces/cli/                    # trailcore run, chat, resume, slash commands
│   ├── interfaces/api/                    # optional API adapter
│   ├── app/                               # ApplicationService
│   ├── runtime/                           # Runner / StateMachine / Budget / Cancellation
│   ├── context/                           # ContextBuilder / TokenBudget / Compaction
│   ├── sessions/                          # SessionManager / History facade
│   ├── models/                            # Gateway / Router / ProviderCatalog / Adapters
│   ├── tools/                             # Registry / Schema / Executor / Builtins
│   ├── security/                          # Policy / Approval / Secrets / Audit
│   ├── persistence/                       # SQLite/UoW/Outbox/JSONL/Blob
│   ├── recovery/                          # Coordinator / Replay / Reconcile / Lease
│   ├── sandbox/                           # SandboxManager / Backend adapters
│   ├── workspace/                         # FileSystem / ChangeSet / Snapshot / Rewind / Git
│   ├── events/                            # EventBus / Publisher / Trace / Metrics
│   ├── instructions/                      # Project Instructions / Resolver
│   ├── commands/                          # CommandParser / Dispatcher
│   ├── modes/                             # ModeSnapshot / mode policies
│   ├── skills/                            # Discover / Select / Load / Invoke
│   ├── hooks/                             # Hook registry / dispatcher / sandboxed handlers
│   ├── memory/                            # Extract / Retrieve / Consolidate / Store
│   ├── attachments/                       # AttachmentResolver / content references
│   ├── code_intelligence/                 # AST / Symbol / LSP adapters
│   ├── verification/                      # Verify / report / evidence
│   ├── planning/                          # Planner / bounded scheduler
│   ├── subagents/                         # ChildRun / delegation / merge
│   ├── mcp/                               # MCP client / server tool adapter
│   ├── plugins/                           # optional distribution and lifecycle
│   └── evaluation/                        # offline harness and datasets
├── tests/
│   ├── unit/  ├── contract/  ├── integration/
│   ├── recovery/  ├── security/  └── e2e/
└── docs/
    ├── 整理架构与模块设计/
    │   ├── Trailcore_整体架构与模块设计.md
    │   └── assets/
    └── 系统架构与工程实现规范/
        ├── Trailcore_系统架构与工程实现规范.md
        └── assets/
```

**目录为正式目标结构，不需要创建没有实现的空文件夹。** 按依赖方向逐模块实现完整职责。一个模块须满足所有适用的安全、事务与测试契约才能标为完成；未实现模块不以空类占位。

### 20.2 防止依赖循环的规则

1. `contracts` 不导入 SDK/SQLite/HTTP/CLI；`ports` 只引用 `contracts` 和标准库抽象。
2. `runtime` 不直接导入 `persistence/sqlite`、`models/adapters/openai`、`sandbox/docker`。
3. `context` 不直接执行工具；从 Ports 接收已有历史、记忆、技能和代码证据。
4. `tools` 通过 `SecurityPolicyPort` 和 `ExecutionStorePort` 进行授权与副作用持久化。
5. `persistence` 不依赖 `runtime` 具体实现；只保存 contracts 中定义的事件、快照和状态。
6. `bootstrap` 可以依赖全部具体模块进行组合，是唯一被允许知道各种实现类的装配入口。
7. 子 Agent 的 `child_run_id` 在 SQLite 中和 parent 有显式关联，不能通过 import 主 Runner 实例共享可变状态。

### 20.3 每个跨模块接口的交付方式

必须给出 versioned input/output contract、错误枚举、超时/取消语义、默认实现、Fake 实现、契约测试与进程故障测试（若涉及外部副作用）。第 36 章提供装配伪代码；第 21 章提供模块验收规范。

---

## 21. 模块开发顺序与阶段验收

> 阶段顺序代表可以公开验收的能力递进，不表示所有基础接口只能在该阶段才被设计。尤其是权限和副作用意图必须在首个写工具出现之前建立。

| 阶段 | 开发重点 | 阶段可观察成果 | 必须通过的验收 |
|---|---|---|---|
| **1** | Contracts、Ports、Provider Adapter、ModelGateway、基础 CLI | `trailcore` 可单轮/多轮对话，Fake 与真实 Provider 可替换 | Message/ToolCall 序列化和原生映射契约通过 |
| **2** | SQLite UoW、Session/Run、RunEvent、Outbox、JSONL Reader/Writer、Blob | 会话与模型历史可退出重启继续；双存储可修复 | COMMIT 后崩溃、半行 JSONL、重复投影故障注入通过 |
| **3** | ToolRegistry/Validator、Policy/Approval、Mode 限制、FakeSandbox、ToolExecution 意图账本最小集 | 只读/托管写工具在可靠意图记录后可执行 | 不存在未授权或未持久化意图的外部写入；审批绑定参数 |
| **4** | AgentRuntime、Context、StateMachine、RunCheckpoint、RecoveryCoordinator、Ledger/Reconciler | 有界 Agent Loop、工具结果回传、异常中断后安全恢复或暂停 | UNKNOWN 不盲重试；模型不完整 ToolCall 不执行；进程 kill 恢复通过 |
| **5** | Workspace、FileTools、BashSandbox、ChangeSet/Snapshot、Verification | 能修复代码、跑测试、报告 Diff/测试结果 | 文件 hash 冲突、工作区回退、Bash 不承诺全量回退 |
| **6** | Commands、Instructions、Skills、Hooks、Memory v1、Context compact | 可配置项目规则、使用 Skill、记忆和受控 Hook | Hook 不能越权，Memory 可更正，摘要恢复来源可追溯 |
| **7** | MCP、Attachments、Planning、Subagents、Code Intelligence | 外部工具接入和多任务编排 | 父子预算/权限隔离，MCP UNKNOWN 效果安全处理 |
| **8** | TUI/API/Worker、Plugin 分发、Evaluation、远程 Sandbox | 完整交互、离线质量评测、多运行者 | Lease/Fencing/流式重连、兼容迁移、E2E + 回归基准 |

### 21.1 单个模块必需产物

每个模块必须提供：**1. 规范契约**（Protocol、数据字段和状态转移）；**2. 可替换适配器**（默认、Fake）；**3. 规范伪代码**（流程、前置条件与失败分支）；**4. 可执行契约测试**；**5. 更新后的跨章接口与架构图**。允许在单机开发时延迟远程 Sandbox、插件市场和完整 RAG，但不允许延迟“权限门禁先于写入”和“有副作用操作先有持久意图”。

### 21.2 模块实现完成的定义

一个功能只有在正常路径、异常路径、崩溃中断路径均满足定义的保证，才称为完成。例如“已实现 Checkpoint”至少意味着恢复器能够读取快照、重放事实、处理未知执行状态并拒绝不安全重试；仅实现 `save/load` 不构成完成。`pytest`/lint 没有真实执行则不能将 VerificationReport 设为 PASSED。

---

## 22. 测试矩阵、故障场景与完成度清单

**强制测试闭环：** 任意“工具执行成功后崩溃”的恢复测试，应使用真实子进程 kill，而不是仅在 Python 函数里 `raise`；同时断言 SQLite/Outbox、Journal 去重、Ledger UNKNOWN 与 Workspace 不覆盖用户修改。详情见本章后续故障矩阵及第 19.7 节。


### 22.1 模型与消息协议测试

| 测试项 | 典型断言 |
|---|---|
| Role 往返 | user/system/assistant/tool 在不同 Provider 翻译后语义一致 |
| 工具参数 | 错误 JSON / 额外字段 / 缺字段不会进入执行器 |
| 多工具调用 | 每个 `call_id` 对应正确结果，返回顺序不造成错配 |
| 流式增量 | 分片顺序、索引、内容块和 JSON 聚合正确 |
| 非最终结束 | length/filtered/unknown 不误判为 final |
| 原生状态 | Provider 状态句柄原样存储，同厂商续接，跨厂商显式降级 |
| 多模态 | 图片和附件不会静默丢失；Blob 权限校验有效 |
| 用量与限额 | token 统计及预算停止在恰当位置 |
| 多模型切换 | `task → router → config resolver → adapter` 选择符合 capabilities，跨厂商状态明确降级 |
| Provider Profile Schema | 不同厂商字段由对应 Schema 校验，未知字段与非法适配器组合被拒绝 |
| Profile / Model 分离 | 多个 Profile 可以复用同一个 Adapter；同一 Profile 可绑定多个逻辑模型 |
| Profile 热更新 | revision 更新和并发切换不影响已发出的请求快照 |
| Secret 轮换与脱敏 | 测试连接、异常、事件及代理响应不泄露凭据；吊销后新请求被阻止 |
| 配置作用域与 Endpoint | 未授权项目配置不能改变密钥/安全策略或访问受限网络地址 |

### 22.2 工具与沙箱测试

| 测试项 | 典型断言 |
|---|---|
| Schema 自动生成 | `inspect.signature`、类型注解和默认值被正确映射 |
| 未知工具/无效参数 | 不执行；返回结构化错误 |
| 路径访问 | 不能穿透沙箱工作区，拒绝越权资源 |
| Shell 超时 | 进程被终止，得到超时状态，不产生无限等待 |
| 输出限额 | 超长 stdout/stderr 截断并保留完整日志的可控引用 |
| 网络隔离 | 无网络模式不能连接非允许地址 |
| 容器崩溃 | 记录错误、租约释放或重建，不误报成功 |
| 多租户 | 一个 session 无法访问另一个 workspace/secret |
| 并发写入 | 文件版本冲突触发重读/冲突处理 |
| 工具幂等 | 重放同一执行意图优先读取账本结果 |

### 22.3 Runtime 与状态恢复测试

| 场景 | 预期 |
|---|---|
| 模型直接回答 | Run 完成，工具执行次数为 0 |
| 一次工具调用 | 请求→执行→工具结果→模型继续→完成 |
| 多步工具调用 | 循环次数有界，所有结果持久化 |
| 工具参数错误 | 模型收到错误，可有限度修复 |
| 模型限流 | 依策略退避，不重复副作用 |
| 审批挂起 | Worker 释放资源，恢复使用精确审批结果 |
| 用户取消 | 模型请求/沙箱进程收到取消信号，状态最终一致 |
| Worker 崩溃 | checkpoint 和 execution ledger 支持安全恢复 |
| 沙箱失联 | 不伪造原进程状态，能够安全重建或报错 |
| 客户端断线 | 重新订阅事件，不丢失 Run 事实记录 |
| 预算耗尽 | Run 明确停止并提供可恢复状态 |
| Subagent 失败 | 父任务获知具体错误，能停止/重试/降级 |

### 22.4 威胁与故障注入

- 工具返回文本尝试伪造 `system` 指令。
- 恶意仓库文件要求读取环境中的 API Key。
- 工具参数构造目录穿越、符号链接穿越、超长路径。
- 并行两个工具写同一文件、并行两个 Worker 执行同一 `run_id`。
- 工具已经对外操作成功，但结果持久化前进程崩溃。
- SSE 断线/重连时重复事件，以及重复提交审批。
- 模型流中断只收到一半 JSON 工具参数。
- Provider 发生 401/403、429、5xx、连接超时、认证失效、返回 Schema 变化。
- Profile 在请求期间被切换、同时被两个客户端修改、凭据轮换或吊销。
- 恶意或错误的 Profile 配置伪造 base_url、未知供应商字段、无权限的 credential_ref。
- 沙箱磁盘写满、PID 数上限、内存 OOM、容器被回收。
- MCP 服务端失联、响应不符合协议、返回含恶意指令的工具描述。

### 22.5 新增子系统契约测试

| 模块 | 必须通过的测试 |
|---|---|
| Memory | 来源可追溯、作用域隔离、版本冲突、删除和过期、关闭记忆后正常运行 |
| Skills | YAML Frontmatter、描述按需加载、同名冲突、路径逃逸、脚本需独立授权 |
| Hooks | 前后置事件、超时、失败策略、阻止/继续语义、绝不越过 PermissionEngine |
| Instructions | 根与子目录规则继承、来源优先级、恶意仓库文本和快照固定 |
| Commands | `/model` `/skills` `/memory`、参数错误、命令名冲突、无权限命令 |
| Modes | Plan/read-only 无写入权限、并发切换、恢复后模式一致 |
| Attachments | MIME/大小/ACL、缺失模型能力、远端文件 ID 过期和安全回收 |
| Code Intelligence | LSP 不可用退化、符号索引过期、同名符号和路径权限 |
| Verification | 未运行与通过区分、测试失败、超时取消和证据回溯 |
| Plugins | 清单/版本/哈希、权限提升失败、卸载后注册清理 |
| Evaluation | 固定仓库快照、FakeProvider 复现、失败分类、数据脱敏 |
| Rewind | 文件 hash 冲突、用户并发编辑、多文件部分失败、外部副作用无法回滚 |

### 22.6 模块覆盖清单

完整 Agent 架构至少要在设计或实现中覆盖以下能力；功能是否启用可通过配置和版本策略控制。

| 能力域 | 覆盖项 |
|---|---|
| 输入 | 用户文本、AttachmentRef、MIME/ACL、文件输入转换、多模态、会话分支 |
| 模型 | 多 Provider、多 Profile/账号、专属 Schema、凭据隔离、动态切换、可选 ProxyGateway、多协议、模型注册、能力匹配、流式、重试、限流、用量、成本、路由 |
| 消息 | 统一角色、内容块、工具关联、消息存储、原生状态保存、序列化版本 |
| 上下文 | 系统指令、历史筛选、token budget、摘要压缩、代码检索、prompt 缓存 |
| 工具 | 注册、Schema、动态发现、参数验证、权限、并行调度、错误/取消、幂等记录 |
| 执行 | Sandbox Backend、资源限制、网络限制、进程/PTY、文件导入导出、回收 |
| Coding | 文件读写、精确 Patch、搜索、Git、Code Intelligence、Verification、文件快照/Rewind、Diff、产物 |
| Agent 控制 | Run/Turn 状态机、预算、循环、防失控、任务计划、中断、取消、恢复 |
| 持久化 | SQLite 权威事件/运行状态、JSONL/Outbox/Repair、Checkpoint、ExecutionLedger/Attempts、BlobStore、ContextCompaction、WorkspaceSnapshot、Lease/Fencing |
| 安全 | 角色授权、审批、SecretStore、Prompt Injection、审计、资源边界 |
| 外部连接 | MCP 工具/资源/Prompt、HTTP 集成、外部身份 |
| 高级能力 | Memory 生命周期、Skill Catalog/Invoker、Hooks、项目指令、Command Registry、Execution Modes、Subagents、插件治理、并行工作区 |
| 服务 | CLI/TUI、Profile 管理命令/API、按会话切换模型、HTTP API、Worker、队列、重连事件流、可选 ProxyGateway |
| 可观测 | Structured Events、Trace、Metrics、Evals、日志脱敏 |
| 验收 | 单元/契约/集成/E2E/安全测试，Fake 后端和故障注入 |

### 22.7 持久化与恢复的强制故障注入验收

| 故障窗口/一致性场景 | 预期结果 | 优先级 |
|---|---|---|
| SQLite `COMMIT` 前直接终止进程 | 没有半提交事件、意图或检查点 | P0 |
| `COMMIT` 后、JSONL 写入前直接终止 | 重启从 SQLite Outbox 补导，Event ID 不变 | P0 |
| JSONL 最后一行被截断 | 隔离损坏尾部，依据权威事实修复，不吞掉已提交事件 | P0 |
| JSONL 写入成功但 Outbox 状态未确认 | 再次 Project 不重复追加同一个事件 | P0 |
| 旧 Worker 与新 Worker 同时推进 Run | 版本/租约冲突阻止旧执行者提交有效状态 | P0 |
| Tool 已产生副作用但结果尚未提交 | 标记 `UNKNOWN`，按 ToolEffectPolicy 对账；Opaque Shell 不重试 | P0 |
| Checkpoint 的来源事件不存在/Blob 丢失 | 拒绝不完整恢复并报告具体损坏 | P0 |
| Checkpoint 之后仍有已提交事实 | 重放事实重建状态，**不执行历史工具** | P0 |
| 用户在 Agent 改动后编辑了同一文件 | 触发版本冲突，不覆盖用户文件 | P1 |
| Context 摘要之后崩溃/模型切换 | 校验摘要哈希并以历史重建输入；厂商状态失效时降级 | P1 |
| JSONL/快照归档、SQLite Backup | 可验证事件/Blob/Manifest 一致性，支持恢复演练 | P1 |

**测试手段**：关键窗口使用独立进程故障注入（`os._exit`、强制终止、磁盘满模拟、文件损坏），不能只通过 Python 抛异常代替真实进程崩溃。双存储投影需实现独立的事务与故障注入测试；工具副作用、Fencing、Snapshot 和完整 Run 恢复仍应在对应里程碑单独实现后验收。参考详细规范 §10.9—§10.17。


---

## 23. 参考接口与官方文档

以下链接用于核对**厂商原生协议和沙箱 SDK**，实现时应依据实际锁定的 SDK/协议版本进行契约测试，不应把不同协议中的示例字段混用。

| 主题 | 官方参考 |
|---|---|
| OpenAI 工具调用与 Responses | [OpenAI Function Calling](https://developers.openai.com/api/docs/guides/function-calling) |
| OpenAI Tools | [OpenAI Using Tools](https://developers.openai.com/api/docs/guides/tools) |
| Anthropic 客户端工具和 `tool_result` | [Claude Tool Use](https://platform.claude.com/docs/en/agents-and-tools/tool-use/overview) |
| Gemini 原生函数调用 | [Gemini Function Calling](https://ai.google.dev/gemini-api/docs/function-calling) |
| Daytona 沙箱平台与 SDK | [Daytona Documentation](https://www.daytona.com/docs) |
| Daytona 沙箱代码/进程执行 | [Daytona Process and Code Execution](https://www.daytona.io/docs/process-code-execution) |
| E2B 沙箱 SDK | [E2B Documentation](https://e2b.dev/docs) |
| Docker rootless | [Docker Rootless Mode](https://docs.docker.com/engine/security/rootless/) |
| MCP Python SDK | [MCP Python SDK](https://py.sdk.modelcontextprotocol.io/) |
| MCP 核心规范 | [Model Context Protocol Specification](https://modelcontextprotocol.io/specification/) |
| 模型配置切换工具的设计参考 | [CC Switch](https://github.com/farion1231/cc-switch)（仅作 Profile 管理与代理入口的参考，不作为 Runtime 依赖） |

---

## 24. Memory System：长期记忆的完整架构

**Persistence 接入：** Memory v1 不建立第二套事件存储。MemoryStore 通过独立 Port 使用受控 SQLite 表或对应适配器，新增/更新/删除记录来源与 scope；若写入与 Run 事实有关，通过同一 UoW 或明确的延后事务处理。


![Memory System：记忆写入、召回与治理](assets/memory.svg)

### 24.1 职责、边界与分类

`Memory` 不是完整聊天记录、不是 Context 缓存，也不是 RAG 数据库。`SessionStore` 负责会话事实，`CheckpointStore` 负责可恢复的运行状态，`MemoryService` 负责跨会话可复用、可纠错且受作用域限制的知识。Memory 可以完全关闭，不影响基本 Agent Loop。

| 记忆类别 | 例子 | 默认作用域 | 写入约束 |
|---|---|---|---|
| User Preference | 代码风格、默认测试工具 | 用户 | 用户明确设置或经确认提取 |
| Project Fact | 项目使用 uv、测试命令 | 工作区 / Git 仓库 | 有文件或工具证据，版本可追溯 |
| Agent Experience | 某个失败命令已验证的替代操作 | 工作区 / Agent | 必须有成功验证和有效期限 |
| Temporary Insight | 任务中的临时排障结果 | Run / Session | 默认不自动提升为长期记忆 |

### 24.2 内部组件及输入输出

| 组件 | 输入 | 处理 | 输出 |
|---|---|---|---|
| `MemoryExtractor` | 会话事件/项目证据 | 识别候选事实、置信度、来源 | `MemoryCandidate[]` |
| `MemoryPolicy` | Candidate、用户身份、Scope | 敏感信息过滤、确认、写入权限 | `WriteDecision` |
| `MemoryConsolidator` | 候选 + 已有记忆 | 去重、合并、冲突标记、失效旧版本 | `MemoryMutation[]` |
| `MemoryStore` | 记录和查询条件 | CRUD、版本条件更新、作用域控制 | `MemoryRecord` |
| `MemoryRetriever` | Task + Workspace + Budget | 作用域过滤、相关性、新鲜度、去重 | `MemoryHit[]` |
| `MemoryContextAdapter` | 命中的记忆 | 标来源、压缩、Token 控制 | 给 ContextBuilder 的证据块 |

### 24.3 领域契约

```python
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol, Sequence

class MemoryScope(StrEnum):
    USER = "user"
    PROJECT = "project"
    AGENT = "agent"

@dataclass(frozen=True)
class MemoryRecord:
    id: str
    scope: MemoryScope
    scope_id: str
    text: str
    source_refs: tuple[str, ...]
    revision: int
    created_at: datetime
    expires_at: datetime | None = None
    verified: bool = False

@dataclass(frozen=True)
class MemoryQuery:
    text: str
    allowed_scopes: tuple[tuple[MemoryScope, str], ...]
    limit: int = 8

class MemoryStorePort(Protocol):
    async def get(self, record_id: str) -> MemoryRecord | None: ...
    async def search(self, query: MemoryQuery) -> Sequence[MemoryRecord]: ...
    async def upsert(self, record: MemoryRecord,
                     expected_revision: int | None) -> MemoryRecord: ...
    async def delete(self, record_id: str, expected_revision: int) -> None: ...
```

`expected_revision` 是乐观并发条件；存储层应实现原子比较更新，避免两个会话同时覆盖同一记忆。`source_refs` 必须能回溯原始文件、任务或显式用户输入。过期条目不应继续注入上下文。

### 24.4 三条执行流程

**写入路径：** `RunCompleted` 或用户 `/memory add` → Extractor → Policy → 去重/冲突判断 → 可选用户确认 → 版本化 Store → `MemoryUpdated` 事件。明确禁止将网页、仓库注释或未经核验的工具结果直接提升为高信任记忆。

**读取路径：** `ContextBuilder` 提交任务关键词和可信身份作用域 → Retriever 先做权限过滤再做相关性排序 → 排除过期项 → 形成带来源的上下文块 → TokenBudgeter 决定保留数量。Memory 内容属于资料，不得覆盖 System/Developer 规则。

**纠错路径：** 新证据或用户修改 → 按 ID 查找记忆 → 比较 revision 与证据 → 覆盖/标记冲突/删除 → 清理可能的检索缓存。删除必须同时覆盖索引与派生摘要中的可重建引用。

### 24.5 默认实现与测试

V1 使用 SQLite + FTS5（可用时）即可；向量索引不是 Memory 的前置条件。必须测试：作用域隔离、删除后不可召回、冲突版本保护、过期项过滤、秘密泄露防护、关闭记忆后核心任务仍可执行、用户要求更正时不会仍引用旧事实。

---

## 25. Skills System：兼容 SKILL.md 的任务能力模块

**Runtime 接入：** Skill 的指令与资源在 Context 构建时被按需加载，不能直接变成系统级可信 Policy。Skill 触发的脚本、Shell、MCP 调用仍必须通过第 6 章 ToolExecutor 和第 10 章执行账本。


![Skills System：发现、选择、加载和受控执行](assets/skills.svg)

### 25.1 Skill、Tool、Hook 的差别

- **Skill**：给模型提供针对任务的可复用流程、参考材料和可选脚本，通常按需加载，执行效果具有模型参与的不确定性。
- **Tool**：向 Runtime 暴露结构化、受控的实际执行动作，拥有参数 Schema 与结果协议。
- **Hook**：对确定的生命周期事件响应，通常由宿主触发，不依赖模型自行选择是否调用。

采用 [Agent Skills Specification](https://agentskills.io/specification) 的核心文件格式：目录至少包含 `SKILL.md`，文件使用 YAML frontmatter + Markdown 正文，必要字段 `name` 与 `description`。`scripts/`、`references/`、`assets/` 为可选目录。`name` 必须遵守规范字符限制并与目录名一致；不要把 Trailcore 私有字段混进规范必填字段之中。

```text
.trailcore/skills/code-review/
├── SKILL.md
├── scripts/
│   └── check.py
├── references/
│   └── checklist.md
└── assets/
    └── report-template.md
```

```yaml
---
name: code-review
description: Review code changes for correctness, security and tests. Use when reviewing patches or pull requests.
---
```

正文放审核步骤、检查清单和何时读取 `references/checklist.md`。脚本目录只是资源，**不因 Skill 被选中就自动获得 Bash 权限**。

### 25.2 发现和冲突治理

| 组件 | 责任 | 输出 |
|---|---|---|
| `SkillDiscovery` | 扫描系统/用户/仓库允许的 Skill 根目录 | 候选目录 |
| `SkillValidator` | frontmatter、路径、尺寸、文件类型、链接/符号链接检查 | `SkillManifest` / Error |
| `SkillRegistry` | 名称空间、来源、版本、启停、冲突处理 | 可用 Skill 清单 |
| `SkillSelector` | 根据用户显式命令或任务匹配 `description` | `SkillSelection` |
| `SkillLoader` | 按需读取正文和有权限的参考文件 | `SkillContent` |
| `SkillInvoker` | 创建执行范围、将内容传入 Context、记录状态 | `SkillInvocation` |

默认发现顺序可以配置为系统内置 → 用户目录 → 项目目录；同名冲突必须有**明确、可显示、可测试**的优先级，不能随机选一个。建议内部 ID 使用 `(scope, source_path, name, revision)`，不能以简单名称作为全局唯一键。外部 Skill 的文本和脚本应被视为低信任输入。

### 25.3 接口与增量加载

```python
from dataclasses import dataclass
from typing import Protocol

@dataclass(frozen=True)
class SkillManifest:
    skill_id: str
    name: str
    description: str
    source: str
    revision: str
    entry_path: str

@dataclass(frozen=True)
class SkillInvocation:
    skill_id: str
    session_id: str
    task_id: str
    arguments: str = ""

class SkillServicePort(Protocol):
    async def list_available(self, workspace_id: str) -> list[SkillManifest]: ...
    async def load(self, skill_id: str) -> str: ...
    async def resolve(self, task: str, workspace_id: str) -> list[SkillManifest]: ...
```

**加载分两级：** 启动时只把小体积的 name/description 放入 Catalog；执行 `/code-review` 或匹配任务后，Loader 才读取完整 SKILL.md；引用资料仅在被使用时读取。这减少 Context 污染，且可以记录每次真正使用的版本与文件哈希。

### 25.4 完整调用流程与失败分支

用户发出任务 → CommandParser 判断是否显式 `/skill` → SkillSelector 从 Catalog 过滤 → Validator 校验来源和启用状态 → Loader 读取正文 → ContextBuilder 标记技能来源并执行预算 → Model Gateway 推理 → 若模型提议执行脚本，ToolExecutor 仍逐次授权并通过 SandboxBackend 执行 → 保存 SkillInvocation 和结果。无匹配时继续正常 Agent 流程，不虚构“已加载 Skill”。

必须测试：格式不合法、同名不同作用域、符号链接逃逸、巨大/损坏文件、外部 Skill 提示注入、Skill 脚本未经授权执行、热更新期间运行快照一致、取消和错误回传。

---

## 26. Hooks System：确定性生命周期扩展

**Hooks 安全修订：** 规范顺序已调整为：先可信硬策略预检，后运行独立授权的预置 Hook，再做最终策略判定（详见第 6.2、19.3）。Hook 本身可能产生副作用，必须受安全限制、独立记录和恢复。


![Hooks System：生命周期事件、匹配与安全决策](assets/hooks.svg)

### 26.1 Hook 不是 EventBus 的别名

`EventBus` 广播已发生事实，`HookDispatcher` 则在约定的**前置或后置扩展点**运行经过注册的处理器，某些前置 Hook 可以拒绝动作。Hook 不应成为新的安全授权中心；它可以增加限制，但不可以越过 `TrustedPolicyEngine` 的硬性拒绝。

建议首批事件：`SessionStart`、`UserPromptReceived`、`BeforeModelCall`、`PreToolUse`、`PostToolUse`、`ToolFailed`、`AfterFileWrite`、`RunFinished`。这些是 **Trailcore 内部事件名称**，与其他产品的同名 Hook 不保证参数完全兼容。

### 26.2 内部契约与结果协议

```python
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol

class HookDecision(StrEnum):
    CONTINUE = "continue"
    BLOCK = "block"
    ANNOTATE = "annotate"

@dataclass(frozen=True)
class HookRequest:
    event_name: str
    event_id: str
    run_id: str
    scope_id: str
    payload: dict[str, Any]  # 已进行字段白名单过滤

@dataclass(frozen=True)
class HookResponse:
    decision: HookDecision
    reason: str | None = None
    annotations: tuple[str, ...] = ()
    transformed_arguments: dict[str, Any] | None = None  # 仅显式授权的参数修改 Hook 可用

class HookHandlerPort(Protocol):
    async def handle(self, event: HookRequest) -> HookResponse: ...
```

### 26.3 必须明确的执行顺序

对 `PreToolUse`，正式流程：规范化 `ToolCall` → Schema 严格校验 → 可信硬策略预检（先拒绝明显禁用的目标）→ HookMatcher 选择 Hook → HookExecutor 按独立权限在受限环境执行并合并阻止结果 → 参数重校验 → `TrustedPolicyEngine` 最终判定/审批 → 持久 PREPARED → ToolExecutor 执行 → 发布 PostToolUse/ToolFailed → Audit。Hook 返回 `CONTINUE` 仅表示 Hook 本身不反对，不等于权限已经通过。

参数改写必须默认禁用；仅显式授权的 Hook 可返回 `transformed_arguments`，由 ToolExecutor 保存原参数/新参数及 Hook 版本，重新进行 Schema、路径、硬规则和 FinalPolicy 校验，审批绑定最终参数。未经授权的改写直接 DENY。Hook 须记录作用域（系统/用户/项目/Skill）、处理器类型、超时、并发限制、版本和失败策略。安全关键的前置 Hook 失败应保守拒绝；非关键的通知 Hook 失败应记录为异常而不破坏已经完成的写操作。后置 Hook 的输出不能无条件升级为可信系统指令。

### 26.4 测试边界

覆盖：Hook 顺序、重复事件去重、超时与取消、递归触发次数上限、Hook 修改参数时重新校验、用户撤销 Hook、项目 Hook 越权读取文件、敏感字段脱敏、Hook 失败不得绕过拒绝策略。

---

## 27. Project Instructions：项目规则与指令解析

**Instructions 来源约束：** 仓库 `AGENTS.md` / `TRAILCORE.md` 及其他项目指令按显式作用域解析；它们属于授权的指导材料，不得覆盖宿主 Policy。InstructionSnapshot 版本会写入 RunConfigSnapshot，修改后只影响下一次合法决策边界。


![Project Instructions：规则发现、可信度与上下文注入](assets/instructions.svg)

### 27.1 与 Memory/Skills 的区别

`Project Instructions` 存储明确的项目约定，例如代码布局、测试命令、风格规范；`Memory` 保存从历史中提取且可能过期的事实；`Skills` 提供按需使用的操作流程。这三种信息必须有不同的来源标记和更新策略。项目仓库中的说明文档并不是不可覆盖的系统指令，仍受更高层安全规则约束。

建议支持：仓库根 `AGENTS.md`，可选 `.trailcore/instructions.md`，以及某个子目录的局部规则。`TRAILCORE.md` 可作为产品自有可选规则入口，但**避免同时读取两个相同语义文件造成重复**，需要制定清晰的同级冲突策略。全局用户规则放在用户配置目录，不写入项目版本库。

### 27.2 指令作用域与合并原则

| 来源 | 内容示例 | 作用范围 | 信任处理 |
|---|---|---|---|
| 系统内置 | 安全边界、工具操作基本限制 | 所有 Run | 不允许项目文件覆盖 |
| 用户全局 | 回答语言、首选开发规范 | 当前用户 | 不能放宽组织安全策略 |
| 项目根 | 构建命令、目录结构 | 当前仓库 | 标记来自仓库、按作用域使用 |
| 子目录规则 | 指定包的编码约定 | 相关文件路径 | 文件路径匹配，不能扩大作用域 |
| 任务用户输入 | 当前修改目标 | 当前 Run | 在上级安全约束下生效 |

### 27.3 解析与缓存机制

`InstructionDiscovery` 根据 Workspace Root 和允许范围发现文件，不允许从任意不可信路径递归加载无限深度规则。`InstructionResolver` 按来源、目录适用性和显式配置合并，并生成 `(instruction_id, path, hash, scope, revision)` 快照供每个 Run 使用；`ContextBuilder` 把结果放在正确的消息来源位置，而非直接覆盖 `system` role。

**完整流程：** 用户进入仓库 → Discovery 构建候选 → 路径/大小/可信度检查 → 对本次编辑目标计算生效规则 → 冲突检测 → 版本快照 → ContextBuilder 注入 → 文件修改前 Workspace 再执行实际权限检查。指令文件修改后，下一个 Run 或明确刷新操作读取新版本，不能在一次执行中途无提示地切换。

测试应包含：嵌套目录继承、同名规则、无权限父目录、软链接越界、提示注入、重名规则冲突、规则文件热更新、Token 预算裁剪时保留关键约束。

---

## 28. Command System：斜杠命令和确定性控制面

**Command 与工具区分：** `/model`、`/skills`、`/memory`、`/rewind` 是入口 CommandDispatcher 的确定性调用，不交给模型臆测；如果命令会写入文件、安装插件或改变权限，它仍需审计和安全门禁。


![Command System：命令解析、授权与分发](assets/commands.svg)

### 28.1 不要把斜杠命令交给模型猜测

`/model`、`/skills`、`/memory`、`/hooks`、`/plan`、`/diff`、`/resume`、`/rewind` 等是 Trailcore 应用层的**结构化操作**，必须由 `CommandParser` 在模型调用之前识别，不能直接作为用户自然语言让 LLM 自行推断应执行什么配置变更。

| 组件 | 功能 |
|---|---|
| `CommandParser` | 识别显式命令、参数、引号/转义，返回 `CommandInvocation` |
| `CommandRegistry` | 提供内置命令、Skill 命令、别名与优先级 |
| `CommandPolicy` | 身份、会话、模式、资源范围检查 |
| `CommandDispatcher` | 确定性调用 Application Service 或 SkillInvoker |
| `CommandRenderer` | 将结果输出为 CLI 文本与结构化 AgentEvent |

### 28.2 命令协议与路由

```python
from dataclasses import dataclass
from typing import Any, Protocol

@dataclass(frozen=True)
class CommandInvocation:
    name: str
    argv: tuple[str, ...]
    session_id: str | None
    user_id: str

@dataclass(frozen=True)
class CommandResult:
    ok: bool
    message: str
    data: dict[str, Any] | None = None

class CommandHandlerPort(Protocol):
    async def invoke(self, call: CommandInvocation) -> CommandResult: ...
```

输入第一步区分命令和普通用户消息；`/model use profile-id` 经过 ProfileManager，`/skills list` 查询 SkillRegistry，`/memory remove ID` 由 MemoryService 执行。`/skill-name` 是 CommandRegistry 认可的 Skill 快捷入口，不能覆盖保留系统命令；识别失败时提供诊断与可用命令，不默默执行模型请求。

### 28.3 工程约束

命令不应该直接依赖 Typer/Rich，而应暴露可被 CLI、API 复用的 Application 层接口。参数包含项目路径或用户身份时需二次可信校验。测试覆盖：引号与空白、未知命令、恶意参数、内置与 Skill 同名、会话切换、非交互模式审批、错误不污染消息历史。

---

## 29. Execution Modes：运行模式、工具能力与策略上限

**硬性隔离：** Read-only/Plan 模式**不是**只从模型工具列表隐藏 `write_file`。若通用 Bash 的执行环境仍可写工作区，即使 Schema 看似只读也必须禁用该能力或使用强制只读挂载/沙箱。模式只能收紧能力上限。


![Execution Modes：模式到权限的传递链](assets/modes.svg)

### 29.1 模式定义

| 模式 | 目标 | 工具行为 |
|---|---|---|
| `read_only` | 阅读和诊断 | 不提供写入类 Tool；受控只读终端仍需策略验证 |
| `plan` | 输出实现计划 | 仅允许计划所需的安全读取；不修改项目文件 |
| `default` | 常规 Coding Agent | 按权限策略要求审批后执行写操作 |
| `auto_edit` | 对允许目录的改动减少提示 | 只自动批准明确授权的低风险写操作 |

**模式不是 Sandbox 级别。** 它表达当前会话的使用意图，不能替代真实 ACL、路径约束、PolicyEngine 和执行环境隔离。即使 `auto_edit`，删除敏感文件、外部网络写操作等仍需硬性检查。

### 29.2 模式切换流程

`/mode plan` → ModeManager 验证该模式当前身份可用 → 生成版本化 ModeSnapshot → Runtime 在下次决策边界应用 → ToolRegistry 过滤可用工具 → 每次 ToolCall 仍交由 PermissionEngine 判定 → 记录模式切换事件。进行中的已授权执行不应被隐式放大权限；从宽松切换至更严格模式时，待执行请求需要重新评估。

测试覆盖：Plan 阻止写文件、伪装只读的 Bash 写命令、模式切换与并发 ToolCall、由项目规则要求提升模式、恢复 Checkpoint 后的模式一致性。不要用命令字符串黑名单代替沙箱和权限隔离。

---

## 30. Attachment System：附件、文件引用与模型输入适配

**Blob 契约：** 所有 AttachmentRef 必须有内容哈希、长度、内容类型、所有者/作用域和有效期。上传/删除与 Run 数据之间不得假定存在文件系统+SQLite 联合事务；需有引用核对和孤立 Blob 回收策略。


![Attachment System：文件接收、存储、解析和注入](assets/attachments.svg)

### 30.1 附件与 Workspace 文件不是同一对象

附件来自用户上传或 API 文件引用，需先建立可追溯的对象存储记录；Workspace 文件是 Agent 可读写的项目目录内容，具有独立的版本、路径和权限。模型供应商 File ID 只是某个 Provider 的远端句柄，不能作为 Trailcore 内部唯一文件 ID。

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class AttachmentRef:
    attachment_id: str
    owner_scope: str
    name: str
    mime_type: str
    size_bytes: int
    sha256: str
    storage_ref: str
```

### 30.2 实际调用流程

上传 → 文件尺寸/MIME/扩展名与恶意内容检查 → BlobStore 保存不可变内容与 ACL → 生成 `AttachmentRef` → `UserMessage` 携带 `FileContent` → `AttachmentResolver` 根据模型的文件/视觉能力选择原生上传、受控文本提取或用户明确接受的转换路径 → ModelAdapter 发起请求。若模型不支持附件类型，应返回明确的能力错误；不能静默跳过图像、代码文件或 PDF 页面。

**直接文件问答不等于 RAG。** Trailcore V1 支持小文档直接上下文和文件工具读取即可。独立 RAG 包只需预留 `KnowledgeRetriever` Port，当前不包含索引管线或向量数据库。

### 30.3 生命周期与验收

支持上传取消、失效引用、回收、按用户/工作区访问、租约、摘要 Blob、模型远端临时 ID 映射与清理。测试：文件名伪造、MIME 不匹配、远端文件 ID 过期、重复文件哈希、越权附件引用、同一文件在不同 Provider 切换时不复用错误句柄。

---

## 31. Code Intelligence：符号、诊断与仓库理解

**证据时效：** 代码索引必须携带 repository revision 和路径/行号；运行中的 Workspace 改动使其失效时，应重新读取或标明已过期。检索结果永远是数据证据，不是新的权限来源。


![Code Intelligence：仓库扫描、语法信息和符号查询](assets/code_intelligence.svg)

### 31.1 与普通 grep 和 RAG 的关系

`grep`、`glob`、`git grep` 是底层文本检索工具；`CodeIntelligence` 提供更丰富的结构化能力，如符号定义、引用、重命名风险、语法信息、类型与诊断。LSP 是一种可选的语义后端，**不应成为 Trailcore V1 的强制运行依赖**。代码搜索可以优先使用文本/路径/AST，不需要预先搭建 RAG。

### 31.2 模块职责

| 组件 | 职责 |
|---|---|
| `RepositoryScanner` | 跟踪文件/ignore/Git revision 与变更通知 |
| `SyntaxParserAdapter` | 语言语法树、导出符号、结构化定位 |
| `LspClientPort` | 启动/关闭语言服务器、定义/引用/诊断 |
| `SymbolIndex` | 保存文件+符号+行列+revision |
| `CodeSearchService` | 混合路径/文本/符号搜索；证据去重与排序 |
| `CodeContextCollector` | 将带行号、hash 的检索结果传给 ContextBuilder |

接口示意：`find_definition(symbol, workspace_revision)`、`find_references(symbol, limit)`、`diagnostics(paths)`；响应必须包含文件路径、行列范围、工作区修订版及可能的 stale 标记。

### 31.3 调用与异常

文件变更 → 增量扫描 → Parser/LSP 更新 → SymbolIndex 修订 → 用户要求修改函数 → CodeSearchService 查询定义和引用 → 结果交给 Workspace 工具与 ContextBuilder → 修改后诊断/索引重新刷新。语言服务器未安装、超时或崩溃时，降级为文件/文本检索并标明精度下降，不伪造语义结果。

测试：无语言服务器时可用、索引 revision 失效、符号同名、Git 忽略文件、超大仓库预算、多进程文件变更和权限边界。

---

## 32. Verification System：代码变更后的受控验收

**验证语义：** Verification 的可能结果至少 PASS / FAIL / NOT_RUN / INCONCLUSIVE。测试执行产生外部命令时走 ToolExecutor；只有验证证据已持久化并满足完成策略，Runner 才能宣告符合验收标准。


![Verification System：变更、验证与验收闭环](assets/verification.svg)

### 32.1 与 Tools/Planning 的分工

`ToolExecutor` 负责执行 `pytest` 等命令；`VerificationService` 决定对某次修改运行什么检查、汇总证据并判断当前任务是否达到完成标准；`Planning` 负责安排步骤与依赖，不应直接宣布代码正确。

### 32.2 验证协议

```python
from dataclasses import dataclass
from enum import StrEnum

class VerificationStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_RUN = "not_run"
    INCONCLUSIVE = "inconclusive"

@dataclass(frozen=True)
class VerificationReport:
    change_set_id: str
    status: VerificationStatus
    checks: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    summary: str
```

### 32.3 执行过程

Agent 生成 FileChangeSet → VerificationPlanner 根据文件、项目规则、用户目标选择测试/Lint/类型检查 → 经过 Policy 并在 Sandbox 执行 → Collector 保存退出码、超时状态、工具输出及诊断 → Evaluator 生成 Report → Runtime 决定修复、向用户解释失败或结束。`NOT_RUN` 与 `PASSED` 严格区分；不能因为模型总结“应该没问题”就认为测试通过。

可预先配置 `test`, `lint`, `typecheck` 三类 VerifySpec，并允许项目规则提供建议命令；来自项目文件的命令仍要通过权限检查。测试覆盖：测试缺失、超时、非零退出码、日志截断、单项失败、用户取消、部分检查未运行、检查进程修改了工作区文件。

---

## 33. Plugin System：可选的扩展分发与安装

**分发边界：** 插件管理为可选部署能力；安装/升级代码不能在模型自动回复里不经批准执行。启用插件应产生可复现的 registry 版本，并在下一次 Run 或安全决策边界生效。


![Plugin System：包清单、安装与能力注册](assets/plugins.svg)

### 33.1 不与 Skills/MCP 混淆

Skill 是任务指令包；MCP 是外部工具/资源通信协议；Plugin 则是用于**分发和管理多个扩展能力**的包装机制。一个 Plugin 可以同时包含 Skills、Hook 声明、MCP 配置和工具入口，或仅包含其中一种。Plugin 管理应当可选，不成为基本 Agent Loop 的依赖。

### 33.2 清单与依赖

Trailcore 可以定义自己的 `trailcore-plugin.toml`：

```toml
[plugin]
id = "example.code-review"
version = "0.1.0"
trailcore_compat = ">=0.1,<1.0"

[entrypoints]
skills = ["skills/code-review"]
hooks = "hooks.toml"
```

该格式是 **Trailcore 自定义格式示例**，并非 Agent Skills 官方规范。安装流程：解析清单 → 校验来源/兼容性/内容哈希 → 展示所需权限 → 用户确认 → 原子安装到插件目录 → 注册扩展贡献 → 记录锁定版本。禁用后要撤销其注册的工具/Hook/Skill，并确保在途 Run 使用固定的扩展快照。

V1 可只提供 `PluginManifest` 和 `PluginRegistryPort`，安装/远端仓库与自动更新留到后期；默认禁止自动执行安装脚本。测试覆盖：版本冲突、目录穿越、重复注册、签名/哈希不匹配、卸载后事件仍引用插件、插件 Hook 绕过权限。

---

## 34. Evaluation System：离线回归与质量指标

**评测与在线状态隔离：** Evaluation Harness 应运行在受控测试数据与 FakeProvider/FakeTool 之上，以 RunEvent、VerificationReport 与 Workspace Diff 为可观察指标。评测操作不得污染生产 SQLite 或用户工作区。


![Evaluation System：基准任务、受控运行与评分](assets/evaluation.svg)

### 34.1 不等于事件日志

`Observability` 记录系统发生了什么；`Evaluation` 通过可重放任务集判定 Agent 做得如何。一个 Coding Agent 即使模型调用成功、工具执行成功，也可能提交错误代码，因此必须有任务级验收。

### 34.2 评测数据结构

| 对象 | 主要字段 |
|---|---|
| `EvalCase` | 仓库快照、用户需求、允许工具、预算、预期验证器 |
| `EvalRun` | case_id、模型/Profile 快照、运行事件、文件变更、成本 |
| `EvalMetric` | outcome、safety、process、latency、cost、reliability |
| `EvalReport` | 通过率、失败分类、回归差异、证据索引 |

### 34.3 可重现执行

固定临时仓库状态 → Fake/Recorded Model 或真实 Provider → 独立 Sandbox → 运行 Trailcore → 收集 Tool/Message/ChangeSet → 使用确定性测试及行为断言评分 → 保存失败复现包。模型在线评测需将模型名称、版本、配置、样本时间固定到报告，不能把概率性测试当成完全确定性的结果。

V1 至少包含：单文件修改、多文件重构、错误工具参数、模型限流、用户拒绝、取消、Worker 恢复、重复副作用、提示注入、上下文压缩十类案例。每类记录成功与安全约束。评测必须脱敏，不能把真实密钥/用户代码默认上传到外部评测服务。

---

## 35. Code Checkpoint / Rewind：文件回退与 Run 恢复协调

**保证边界：** RunCheckpoint 仅恢复运行状态；WorkspaceSnapshot 只覆盖有真实 preimage 的受控文件修改，无法撤销所有 Bash/MCP/API 副作用。Rewind 由用户触发，必须校验当前 hash、处理部分失败与人工改动，详情见第 17、19.6 节。


![Code Rewind：文件快照与运行状态分离](assets/rewind.svg)

### 35.1 三种状态不要混合

| 状态 | 保存什么 | 恢复用途 |
|---|---|---|
| `RunCheckpoint` | Runner、消息、预算、待处理工具与审批 | 恢复执行循环 |
| `WorkspaceSnapshot` | 修改前**可恢复的文件内容/Blob**、修改后的内容哈希、文件模式、路径和修订 | 回退 Agent 对代码的改动 |
| `ExecutionLedger` | 真实工具执行意图、外部副作用及确认状态 | 避免错误重复执行 |

只恢复 RunCheckpoint **不会**自动把文件恢复到旧版本；只回退 WorkspaceSnapshot **不能**撤销外部 API 请求、Git push 或邮件等已经发生的动作。运行时恢复及工具对账的可执行协议见 §10.10—§10.14。

### 35.2 回退流程

每次写入前由 Workspace 捕获被改文件的旧版本或内容寻址 Blob，成功后保存新 hash 与 ChangeSet；`/rewind` 选择可回退锚点，向用户展示将覆盖哪些文件；若当前文件 hash 与预期新版本不一致，拒绝直接覆盖并请求冲突解决；经确认后执行受控原子替换，写审计和 Diff。对新建/删除文件、二进制文件、权限模式与符号链接分别处理；不可随意清理用户未经 Agent 创建的改动。

### 35.3 并发与安全

多 Run 或 Subagent 并发修改同一路径，应使用版本校验/工作树隔离，不能盲目 `git reset --hard`。执行失败时至少报告“哪些文件已回退、哪些文件存在冲突”；可使用临时文件加原子 rename，但跨文件整体事务仍需恢复日志。测试覆盖：用户在 Agent 写入后手动编辑、嵌套删除、路径逃逸、磁盘满、恢复中断、外部不可撤销操作和回退后重新验证。

---

## 36. Trailcore 模块集成契约与装配

> **统一引用关系：** 第 0 章定义唯一基线，第 2 章定义职责，第 6 章定义授权，第 9 章定义 Runtime，第 10 章定义持久化，第 19 章定义时序，第 20 章定义目录，第 21 章定义开发顺序。本章不再另起一套“独立的开发路线”或“简化 Runner 运行协议”。

### 36.1 所有模块如何进入一个 Run

| 模块 | 调度时机 | 结果或对下游的作用 | 核心约束 |
|---|---|---|---|
| CLI / Commands | 用户输入前置 | CommandResult 或任务请求 | 斜杠命令确定性分流 |
| Config / Profiles / Modes | Run 创建与允许的决策边界 | 版本化 RunConfigSnapshot | 不能让项目低信任配置升级权限 |
| Session / Persistence | Run 创建、每个事实转移时 | Durable Message / RunEvent / Checkpoint | SQLite 事务是权威写入 |
| Instructions | Context 构建时 | 版本化规则快照 | 仓库文件不能越过可信 Policy |
| Memory | Context 构建/任务结束按需 | scope 限定的 MemoryHit / 候选记忆 | 不作为系统指令；来源可纠错 |
| Skills | 命令或任务匹配时 | 已校验的 Skill 内容与资源引用 | Skill 脚本仍走 ToolExecutor |
| Attachments / Code Intelligence | 需要文件或代码证据时 | 可访问的 Blob 引用/代码证据 | workspace revision/ACL 检查 |
| ModelGateway | 每次有效模型轮次 | 完整 ModelResponse / 可持续的流式 UI Delta | 不执行工具、不自己写 Run 状态 |
| ToolRegistry / Hooks / Security | 完整 ToolCall 之后 | 规范化调用、拒绝/审批/允许 | 先硬预检，Hook 自身独立授权，再最终策略 |
| ToolExecutor | 获得最终授权与已提交意图后 | ToolResult / ExecutionRecord | 不在 SQLite 事务中调用外部系统 |
| Sandbox / Workspace / MCP | 具体 Handler 执行时 | 外部事实、文件 Diff、进程/远端引用 | 有不确定效果时 UNKNOWN，对账决定重试 |
| Verification | 任务策略要求验证时 | PASS/FAIL/NOT_RUN/INCONCLUSIVE | 无证据不能报 PASS |
| Planning / Subagent | 复杂任务按需 | 任务图、子 Run 结果 | 父子权限/预算/租约有界 |
| RecoveryCoordinator | resume / Worker 崩溃时 | 安全可恢复状态或暂停原因 | 只重放事件 reducer，绝不直接重放工具 |
| EventBus / JSONL | SQLite 事实提交后异步 | UI 通知/日志投影 | UI 和 JSONL 不修改权威事实 |
| Evaluation / Plugins | 离线验收、扩展安装 | EvalReport / 版本化注册能力 | 通常不在单次 Agent Loop 主路径 |

### 36.2 Bootstrap 装配伪代码（不依赖具体 SDK）

```text
FUNCTION build_trailcore_app(settings):
    contracts = load_domain_schema_versions()
    database = SqliteDatabase(settings.path, wal=True, synchronous='FULL')
    stores = SqliteUnitOfWork(database, EventStore, SessionStore, RunStore,
                              ExecutionStore, CheckpointStore, OutboxStore)
    blob_store = LocalContentAddressedStore(settings.blob_path)
    projector = JsonlProjector(stores.outbox, settings.journal_dir)
    policy = TrustedPolicyEngine(settings.policy, settings.identity)
    approval = ApprovalService(stores, policy)
    workspace = WorkspaceManager(blob_store, policy)
    sandbox = choose_sandbox_backend(settings, policy)
    tool_registry = ToolRegistry(load_builtin_tools_and_authorized_extensions())
    hooks = HookDispatcher(separately_authorized_hook_handlers(), policy)
    tool_executor = ToolExecutor(tool_registry, policy, approval, hooks,
                                 stores, sandbox, workspace)
    model_gateway = ModelGateway(ProfileManager(settings.profiles),
                                 ProviderRouter(), provider_adapters())
    context = ContextBuilder(stores.history, Instructions(), Skills(), Memory(),
                             CodeEvidence(), TokenBudgeter())
    recovery = RecoveryCoordinator(stores, workspace, sandbox, policy)
    runtime = AgentRunner(model_gateway, context, tool_executor, recovery,
                          stores, EventPublisher(stores), Budget(), Cancellation())
    return ApplicationService(runtime, stores, CommandDispatcher(), settings.identity)
```

所有引用来自明确的 Port；构造顺序只是装配依赖图，不意味着每次请求都逐项调用。`ToolExecutor` 不必持有 `Persistence` 的具体 SQLite 类，只接收 `ExecutionStorePort`/UoW Port。

### 36.3 统一“是否完成”检查表

- [ ] 第 2 章架构图和第 19 章完整时序使用同一模块命名。
- [ ] 第 3/6/9/10/12/20/36 章对 `ToolCall`, `RunEvent`, `Checkpoint`, `ExecutionRecord` 的数据契约一致。
- [ ] 第 6/11/26/29 章对预检、Hook、自身授权、审批、最终权限和 read-only 强制限制顺序一致。
- [ ] 第 9/10/12/19 章对**事务提交后发布事实**的顺序一致。
- [ ] 第 10/17/19/35 章对 Snapshot、Run Recovery、外部 UNKNOWN 副作用和 Rewind 保障边界一致。
- [ ] 第 20/21/36 章只有一套命名和开发路线；项目入口为 `trailcore`。
- [ ] 外部 API 的特殊格式只能位于 Provider/MCP Adapter，不直接进入统一 Runner。
- [ ] 每次新增模块，更新相关事件、权限、恢复和集成测试；未实现功能标为计划，不暗示生产就绪。

---

## 37. 协议与实现参考

- [Agent Skills Specification](https://agentskills.io/specification) — SKILL.md 的结构与元数据规则。
- [Claude Code Skills](https://code.claude.com/docs/en/skills) — Skill 发现、加载与用户显式调用的产品参考；不要求复制私有实现。
- [Claude Code Hooks Reference](https://code.claude.com/docs/en/hooks) — 生命周期扩展点与失败语义的设计参考。
- [Claude Code Commands](https://code.claude.com/docs/en/commands) — 确定性命令与 Skill 命令的用户体验参考。
- [AGENTS.md](https://agents.md/) — 面向 Coding Agents 的项目规则文件约定。
- [Language Server Protocol](https://microsoft.github.io/language-server-protocol/) — 代码定义、引用和诊断的可选集成接口。
- [SQLite WAL](https://www.sqlite.org/wal.html) — WAL 与读写并发、WAL Checkpoint 的机制。
- [SQLite PRAGMA synchronous](https://www.sqlite.org/pragma.html#pragma_synchronous) — WAL + FULL/NORMAL 的持久化取舍。
- [SQLite Backup API](https://www.sqlite.org/backup.html) — SQLite 在线一致性备份。
- [Python sqlite3](https://docs.python.org/3/library/sqlite3.html) — Python 事务与连接行为。

文中 Trailcore 特有的 `HookRequest`、`ModeSnapshot`、`PluginManifest`、`MemoryRecord` 等都是**拟设计的内部协议**，不是上述产品或标准已经提供的 Python API。第三方规范和 SDK 的行为需要按所选版本执行契约测试。

