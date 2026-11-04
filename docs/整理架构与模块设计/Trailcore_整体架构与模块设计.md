# Trailcore · 整体架构与模块设计

> **文档类别**：总体架构设计（Architecture Design） · **版本**：3.0 · **状态**：目标架构，不代表源代码已经全部实现  
> **统一命名**：仓库、Python 包、CLI 均为 `trailcore`，采用 Python 3.12 / `uv` 单包 / `src/` 布局。  
> **架构基线**：自研 AgentRuntime + Contracts/Ports + Bootstrap + SQLite（权威事实）/JSONL（投影）/Blob（大对象）。  
> **规则权威**：完整状态机、事务、权限、执行和故障恢复以 [工程实现规范](../系统架构与工程实现规范/Trailcore_系统架构与工程实现规范.md) 为准。本文件提供工程全景、职责边界与实施映射；不另造第二套协议。

本文件回答五个开发问题：**系统有哪些模块、模块为何独立、谁调用谁、哪些事实必须先提交、源码应如何组织并逐模块实现**。

**阅读路线**：第 2—4 节看模块与源码，第 5—9 节看核心时序，第 10—16 节看依赖、交付与故障验收。图形使用随文档打包的 SVG。

## 目录

- [0. 文档边界](#0-文档边界)
- [1. 目标、范围和设计原则](#1-目标范围和设计原则)
- [2. 总体架构](#2-总体架构)
- [3. 目标仓库与源码目录](#3-目标仓库与源码目录)
- [4. 每个模块的职责、输入、输出和协作](#4-每个模块的职责输入输出和协作)
- [5. 统一数据模型和标识](#5-统一数据模型和标识)
- [6. 一次 Run 的完整执行时序](#6-一次-run-的完整执行时序)
- [7. ToolCall 的授权与执行机制](#7-toolcall-的授权与执行机制)
- [8. SQLite、JSONL、Blob 和恢复链路](#8-sqlitejsonlblob-和恢复链路)
- [9. Context、Model 与可选能力如何接入](#9-contextmodel-与可选能力如何接入)
- [10. 依赖方向和装配规则](#10-依赖方向和装配规则)
- [11. 模块设计文档与交付契约](#11-模块设计文档与交付契约)
- [12. 模块开发与验收](#12-模块开发与验收)
- [13. 文档路径与维护规则](#13-文档路径与维护规则)
- [14. 架构评审清单](#14-架构评审清单)
- [15. 典型场景与故障矩阵](#15-典型场景与故障矩阵)
- [16. 关键接口及实施验收样例](#16-关键接口及实施验收样例)

---

## 0. 文档边界

本文件规定模块地图、目标源码布局、调用边界和集成验收；工程执行细则以 [《系统架构与工程实现规范》](../系统架构与工程实现规范/Trailcore_系统架构与工程实现规范.md) 第 0、6、9、10、19、20 章为准。公共对象与状态机只定义一套，修改时同步检查对应图片、测试和源码。本文保留 9 张 SVG 作为模块、时序、存储和恢复图，不设置重复的图片清单。

## 1. 目标、范围和设计原则

### 1.1 产品目标

Trailcore 是一个能够理解代码仓库、提出计划、调用工具、受控修改文件、执行验证、保存运行进度并安全恢复的可扩展 Coding Agent。第一客户端是终端 CLI；核心 Agent 内核不依赖具体终端渲染框架。

目标能力：

- 多模型接入：Provider / Profile / Model / API Protocol 分离；内部统一消息，协议适配器转换原生请求与流式响应。
- 有界 Agent Loop：模型推理、工具执行、状态变更、预算、取消、审批及恢复具有确定性控制边界。
- 可靠执行：工具调用前持久化意图，执行结果、消息、事件和 Checkpoint 一致提交。
- 工作区操作：受控读取、Patch、Bash、Git、Diff、Verification、Snapshot 和 Rewind。
- 可扩展性：Skills、Hooks、Memory、Commands、MCP、Modes、Planning、Subagents 和 Plugins 按需介入。
- 可测试性：外部模型、数据库、沙箱和工具均可通过 Fake/Port 替换；关键故障路径具备测试证据。

完整 RAG、插件市场与跨机器多主调度不属于核心执行链；不改变必需的安全和数据契约。

### 1.2 核心架构约束

| 编号 | 必须保持的约束 | 设计目的 |
|---|---|---|
| A-01 | `AgentRunner` 负责调度，不直接调用模型 SDK、数据库 SQL 或 Shell | 稳定内核、可测试 |
| A-02 | 统一 `contracts/` + `ports/`，由 `bootstrap/` 完成具体装配 | 控制依赖方向 |
| A-03 | 模型返回的 ToolCall 是不可信操作意图，不是执行许可 | 防止模型越权 |
| A-04 | 权限预检、可选授权 Hook、最终 Policy/Approval 先于副作用执行 | 明确安全边界 |
| A-05 | SQLite 已提交事实为在线唯一权威；JSONL 是可修复投影 | 避免双写不一致 |
| A-06 | 外部副作用前持久化 `PREPARED`，实际执行不在 SQLite 长事务内 | 支持审计和恢复 |
| A-07 | `UNKNOWN` 副作用不能盲目重试；Recovery 只重放状态事实 | 防止重复写入或外部操作 |
| A-08 | Session 历史与模型上下文视图分离；Context 每轮按需构建 | 支持长会话和切换模型 |
| A-09 | WorkspaceSnapshot / Rewind 与 RunCheckpoint / Recovery 分开 | 避免错误回退承诺 |
| A-10 | 可选扩展不得提升可信 Policy 权限 | 保持可扩展而受控 |
| A-11 | Session 已提交历史、模型可见视图、Provider 原生状态分离 | 切换模型和恢复时不破坏已确认事实 |
| A-12 | 模型工具调用来自完整响应中的有序内容块，不保存两份独立工具调用真值 | 防止重复派发 |

---

## 2. 总体架构

### 2.1 逻辑分层

![图 1：Trailcore 总体组件地图](assets/architecture/01-system-map.svg)

**读图规则**：实线表达主要调用/响应协作，虚线表达数据供给或事实写入。该图不表示所有节点组成一条串行流水线，也不表示图中的 SQLite 与外部文件系统存在统一 ACID 事务。完整时间顺序见第 6—8 节。

### 2.2 图的边界与三条协作路径

图 1 是**组件协作地图**，而不是严格的调用栈。真正执行一次请求时，至少存在三条并行但有边界的链路：

- **控制链**：CLI / ApplicationService → Runner → Context/Model 或 ToolExecutor → 状态机终态。Runner 唯一决定继续、暂停、恢复或结束。
- **事实链**：应用服务、Runner 和 ToolExecutor → Persistence UoW → SQLite COMMIT → 已提交事件发布和 JSONL 投影。这个链路为任何关键状态变化提供可恢复依据。
- **能力链**：模型提供决策数据；Handler 经授权访问 Sandbox/Workspace/MCP；Instructions/Memory/Skills 只在被需要时提供上下文或受控能力。

**跨链约束**：模型不能直接调用 Handler；Context 不能读取不可信内容后提升系统权限；外部副作用必须在 PREPARED 和必要快照提交之后才能发生。

### 2.3 四类结构的理解方式

1. **控制**：`app/`、`runtime/`、`recovery/` 负责决定“开始、继续、暂停、恢复、终止”。
2. **能力**：`models/`、`tools/`、`sandbox/`、`workspace/` 提供“推理、执行、读写和验证”能力。
3. **数据**：`contracts/`、`sessions/`、`context/`、`persistence/` 负责“表达、构造、存储和读取事实”。
4. **扩展**：Skills、Hooks、Memory、MCP、Plugins 等在明确的入口接入，不替代 Runner 或 Policy。

---

## 3. 目标仓库与源码目录

### 3.1 完整目标目录

以下目录是统一的 **Python 单包**源码边界。借鉴 Pi 的 API 层与 Agent 层隔离、Goose 的 Provider 契约与实现分离，不复制二者的多包构建布局。

```text
trailcore/
├── README.md
├── pyproject.toml
├── uv.lock
├── src/trailcore/
│   ├── contracts/
│   │   ├── messages.py           # Message / ContentPart / PersistedMessage
│   │   ├── models.py             # ModelRequest / ModelResponse / ModelEvent / ModelCapabilities
│   │   ├── tools.py              # ToolDefinition / ToolCall / ToolResult
│   │   ├── runs.py               # Run / Turn / RunState / PauseReason
│   │   ├── execution.py          # ExecutionRecord / ExecutionAttempt
│   │   ├── events.py             # RunEvent / PersistedEvent
│   │   ├── context.py            # ContextSnapshot / CompactionRecord
│   │   ├── provider_state.py     # ProviderStateRef / ProviderScope
│   │   ├── config.py             # RunConfigSnapshot
│   │   ├── checkpoints.py        # RunCheckpoint
│   │   ├── workspace.py          # WorkspaceChangeSet
│   │   └── security.py           # PolicyDecision
│   ├── ports/
│   │   ├── model.py              # ModelGatewayPort / ProviderAdapterPort
│   │   ├── storage.py            # UoW / Store / ProviderStateStorePort
│   │   ├── tools.py              # ToolExecutorPort / ToolHandlerPort
│   │   ├── sandbox.py
│   │   ├── workspace.py
│   │   └── security.py
│   ├── bootstrap/               # Settings / Composition Root
│   ├── interfaces/cli/          # CLI 输入和渲染
│   ├── interfaces/api/          # 可选 HTTP API
│   ├── app/                     # ApplicationService / CommandDispatcher
│   ├── runtime/                 # AgentRunner / StateMachine / Budget / Cancellation
│   ├── sessions/                # Session 生命周期 / 完整历史查询
│   ├── context/
│   │   ├── builder.py           # 已提交事实与证据生成 ContextSnapshot
│   │   ├── selector.py          # 历史选择 / 配对
│   │   ├── model_view.py        # 模型可见消息编译，不修改原始事实
│   │   ├── token_budget.py
│   │   └── compaction.py
│   ├── models/
│   │   ├── gateway.py           # 模型调用统一入口
│   │   ├── registry.py          # 逻辑模型与能力
│   │   ├── provider_catalog.py  # 供应商配置格式与支持协议
│   │   ├── profiles.py          # Profile 及版本
│   │   ├── config_resolver.py   # 解析一次请求的配置快照
│   │   ├── router.py            # 能力和策略路由
│   │   ├── adapter_registry.py  # adapter_id → 具体协议适配器
│   │   ├── stream_assembler.py  # 统一 ModelEvent → 完整结果
│   │   ├── usage.py
│   │   ├── retry.py
│   │   └── adapters/
│   │       ├── openai_responses.py
│   │       ├── openai_chat.py
│   │       ├── anthropic_messages.py
│   │       ├── gemini_generate.py
│   │       └── bedrock_converse.py  # 适用时实现
│   ├── tools/                   # Registry / Schema / Executor / Builtins
│   ├── security/                # Policy / Approval / Credentials
│   ├── persistence/
│   │   ├── sqlite/              # UoW / MessageStore / EventStore / Ledger / Checkpoint / Outbox
│   │   ├── jsonl/               # 已提交事实投影与修复
│   │   └── blob/                # 内容寻址 Blob / ProviderState 数据
│   ├── recovery/                # Lease / 纯事件重放 / 外部副作用对账
│   ├── sandbox/                 # 执行后端与进程控制
│   ├── workspace/               # 文件操作 / Snapshot / Git / Rewind
│   ├── events/                  # 事实事件发布 / 临时 UI 流
│   ├── instructions/  ├── commands/  ├── modes/
│   ├── skills/        ├── hooks/     ├── memory/
│   ├── mcp/           ├── attachments/ ├── code_intelligence/
│   ├── verification/  ├── planning/  ├── subagents/
│   ├── plugins/       └── evaluation/
├── tests/
│   ├── unit/  ├── contract/  ├── integration/
│   ├── recovery/  ├── security/  └── e2e/
└── docs/
    ├── 整理架构与模块设计/
    │   ├── Trailcore_整体架构与模块设计.md
    │   └── assets/architecture/*.svg
    └── 系统架构与工程实现规范/
        ├── Trailcore_系统架构与工程实现规范.md
        └── assets/*.svg
```

`models/adapters/` 按 **API Protocol** 组织实现，`Provider Profile` 表示连接配置，`ModelEntry` 表示逻辑模型路由。旧路径 `models/providers/`、`models/contracts.py`、`models/stream.py` 不再作为另一套并行实现目录；公共契约只在 `contracts/`。`context/model_view.py` 生成模型可见视图，不能修改原始历史。

### 3.2 三种完全不同的目录

- **源代码**：仓库下 `src/trailcore/`，放 Trailcore Python 包。
- **运行状态**：用户状态目录（例如 `~/.trailcore/state/trailcore.db`、`journals/`、`blobs/`），放 SQLite、JSONL、Blob、Snapshot 与备份。
- **被操作项目**：用户选定的 Workspace，放应用源码、测试与 Git；不应混入 Trailcore 的持久化数据库。

### 3.3 为什么不再增加通用 `core/`、`services/` 巨型目录

以领域职责分模块，辅以 `contracts/ports/bootstrap` 统一约束，通常比把所有代码机械地分到 `core/infrastructure/services` 更清楚。`runtime/` 是流程控制，`models/` 是模型能力，`persistence/` 是状态能力，`workspace/` 是项目变更能力。对于不可避免的横向协作，只允许通过 Port、可信应用服务或专门的协调器实现，不允许相互循环导入。

---

## 4. 每个模块的职责、输入、输出和协作

### 4.1 基础模块

| 模块 | 主要职责 | 依赖边界 |
|---|---|---|
| `contracts/` | 公共类型、合法组合、序列化和协议版本 | 不依赖第三方 SDK、数据库或模型厂商 |
| `ports/` | ModelGateway、ProviderAdapter、ToolExecutor、Store、Policy 等抽象接口 | 只引用公共契约 |
| `bootstrap/` | 依赖装配、生命周期、可信配置 | 唯一组合具体实现 |
| `interfaces/` + `app/` | CLI/API 输入、确定性命令、创建/恢复 Run | 不拥有 Agent Loop |
| `runtime/` | 决策循环、Run 状态、预算和取消、工具调度 | 仅消费规范化模型响应；不解析原生 JSON |
| `sessions/` | Session/Run 历史查询与事实引用 | 不重排或改写已提交消息 |
| `context/` | 选择事实、保留工具配对、压缩和编译模型可见视图 | 不执行工具，不持有厂商 HTTP 实现 |
| `models/` | 路由、Profile、能力协商、API 协议适配、流式聚合 | 不决定工具授权，不写运行终态 |
| `tools/` | 注册、参数 Schema、可信工具执行协调 | 调用前经过 Policy/Approval/Ledger |
| `security/` | 权限、身份、凭据引用、审批 | 模型与低信任文本不得提升权限 |
| `persistence/` | SQLite 权威事实/UoW、JSONL 投影、Blob、原生续接状态引用 | 原生数据加访问控制与版本；JSONL 不主导恢复 |
| `recovery/` | Lease/Fencing、纯状态重放、UNKNOWN 对账 | 不重放 Shell/远端副作用 |
| `sandbox/` + `workspace/` | 受控进程/文件/Git、快照与回退 | 不自行授予业务权限 |
| `events/` | 已提交事实通知与临时 UI Delta 通道 | 临时流不能变成权威历史 |

### 4.2 扩展模块

| 目录 | 功能 | 主要接入位置 | 关键约束 |
|---|---|---|---|
| `instructions/` | 系统、项目和用户规则解析 | ContextBuilder | 仓库文本不能越过可信授权 |
| `commands/` | `/model`、`/memory`、`/rewind` 等确定性命令 | CommandDispatcher | 控制命令不由 LLM 直接执行 |
| `modes/` | 只读、规划、普通执行等能力上限 | Run 初始化 + Policy | read-only 模式不能暴露可写 Shell |
| `skills/` | SKILL.md 发现、选择、内容/资源加载 | Command / Context | Skill 脚本仍通过 ToolExecutor |
| `hooks/` | PreToolUse、PostToolUse 等确定性扩展 | Tool 生命周期 | Hook 自身单独授权，不能放宽 DENY |
| `memory/` | 跨任务长期知识的提取、检索、更正 | Context 构建和任务结束 | 只作为有来源的数据，不能成为系统权限 |
| `mcp/` | MCP Server 连接与工具适配 | Registry / Handler | 仍经 Schema、Policy、Ledger 和回传 |
| `attachments/` | 附件引用、内容类型和 Provider 输入适配 | ContextBuilder | 检查 ACL 和模型能力 |
| `code_intelligence/` | AST/LSP、符号、诊断、代码证据 | Context / Tools | 引用带路径与工作区版本 |
| `verification/` | pytest/lint 等受控验证和报告 | 工具后或 Run 完成前 | 未运行不得报告 PASS |
| `planning/` | 计划、任务依赖和有界调度 | Runtime | 更新状态可恢复；不自动获得新权限 |
| `subagents/` | 子 Run、任务委派、预算和结果合并 | Runtime | 子任务有独立状态和权限上限 |
| `plugins/` | 扩展安装、启停、声明和能力注册 | Bootstrap / Registry | 不绕过可信 Policy 与契约 |
| `evaluation/` | 离线评测、质量回归、故障测试 | 测试/开发流程 | 不是一次普通 Run 的必经路径 |

### 4.3 三个必须区分的边界

- **静态依赖**：`runtime/` 调用 `ModelGatewayPort`，不能直接导入 OpenAI/Anthropic SDK；`bootstrap/` 注入实现。
- **模型视图**：`sessions/` 给出完整已提交历史，`context/model_view.py` 将可见部分转换为统一 `Message[]`；`models/adapters/` 再编码为原生 API 请求。
- **工具执行**：Adapter 只归一化模型意图。Runner 将已提交的 `ToolCall` 交给 ToolExecutor；工具执行并非 ProviderAdapter 的职责。

### 4.4 关键协作关系的边界契约

| 关系 | 输入 → 输出 | 不得发生 |
|---|---|---|
| `SessionStore → ContextBuilder` | 版本化已提交消息/事件 → ContextSnapshot | 删除旧事实、重复执行工具 |
| `ContextSnapshot → ModelViewCompiler` | 已选历史和目标能力 → 规范化 `Message[]` | 隐藏必要 ToolCall/ToolResult 配对、把工具输出提升为系统指令 |
| `ModelGateway → AdapterRegistry` | `ResolvedModel(adapter_id)` → 协议适配器 | 根据模型名字猜 API 格式 |
| `ProviderAdapter ↔ Model API` | 标准请求 ↔ 原生请求、原生事件 ↔ ModelEvent | 静默丢失必需模态、推理续接签名或工具 ID |
| `StreamAssembler → AgentRunner` | 完整终态 `ModelResponse` → 已确认模型意图 | 派发未结束的工具参数片段 |
| `Runner → ToolExecutor` | 已提交 ToolCall + Trusted Context → 确认结果/暂停 | 跳过 Policy、Approval 或 Ledger |
| `Persistence → Recovery` | 事实事件/Checkpoint/执行账本 → 可恢复状态 | 将纯事件重放解释为执行 Shell |

## 5. 统一数据模型和标识

### 5.1 Session、Run、Turn、ToolCall 的关系

![图 3：Session、Run、Turn 与工具执行记录的关联](assets/architecture/03-domain-identities.svg)

- **Session**：持续对话空间。多个用户目标可以共用一个 `session_id`。
- **Run**：一次用户目标的执行。一个 Session 可以有多个 Run。审批恢复或进程恢复同一 Run 时，`run_id` 不变。
- **Turn**：一次完整模型交互。一个 Run 可包含多次 Turn。
- **ToolCall**：模型提供的结构化调用意图。`call_id` 在同一 Run 内唯一；结果与 `(run_id, call_id)` 对应。
- **ExecutionRecord / Attempt**：一次逻辑工具调用和一次实际派发尝试分别记录，不可混用。

### 5.2 必须贯穿系统的对象

| 对象 | 核心语义 | 归属 |
|---|---|---|
| `Message`、`ContentPart` | 一个逻辑消息及有序的文本/媒体/工具调用/工具结果等块 | `contracts/messages.py` |
| `PersistedMessage` | 已提交的 Message + `session_id`、`event_id`，通过事件获取 `session_seq` | `contracts/messages.py` |
| `ModelRequest` | `run_id/turn_id`、逻辑模型、规范化 `messages[]`、工具、能力及快照引用 | `contracts/models.py` |
| `ModelResponse` | 本次调用的**有序 assistant 消息集合**、终止原因、用量和原生状态引用 | `contracts/models.py` |
| `ModelEvent` | 可聚合的规范化流式事件，包含内容索引和关联键 | `contracts/models.py` |
| `ProviderStateRef` | 不可移植原生续接内容的受控引用，绑定 Provider/协议/模型/版本 | `contracts/provider_state.py` |
| `ToolCall` / `ToolResult` | `(run_id, call_id)` 相关联的工具意图与已确认结果 | `contracts/tools.py` |
| `Run` / `Turn` / `RunEvent` | 任务状态、模型轮次和 SQLite 权威事实 | `contracts/runs.py`、`contracts/events.py` |
| `ExecutionRecord` / `ExecutionAttempt` | 逻辑工具操作与各次实际派发记录 | `contracts/execution.py` |
| `ContextSnapshot` / `CompactionRecord` | 选中事实和压缩边界，绝不覆盖历史 | `contracts/context.py` |
| `RunCheckpoint` / `WorkspaceChangeSet` | Run 控制恢复与工作区回退的独立证据 | 对应 Contracts |

**唯一真值规则**：assistant 的 `ToolCallPart` 是模型调用意图的权威内容；Runtime 根据它派生 `ToolCall` 并提交账本。不得另外持久保存一份可独立改写的 `ModelResponse.tool_calls[]`。`ToolResultPart` 是 ToolResult 的消息投影，不是新的执行结果事实。

### 5.3 三套状态机不能混成一种

| 状态域 | 核心状态或阶段 | 判定依据 | 不能推断的结论 |
|---|---|---|---|
| `RunStatus` + `PauseReason` | CREATED / RUNNING / WAITING_APPROVAL / PAUSED / COMPLETED / FAILED / CANCELLED / INTERRUPTED；对账用 `PAUSED + RECONCILIATION` | 已提交 Run 事实 | RUNNING 不代表当前正在执行 Shell |
| `RunnerPhase` | INIT / BUILD_CONTEXT / WAIT_MODEL / MODEL_COMMITTED / WAIT_TOOL / RECONCILE / VERIFY / FINALIZE | Runner 的当前控制位置 | 不能替代 RunStatus 或外部效果证据 |
| `ExecutionStatus` | PREPARED / RUNNING / SUCCEEDED / FAILED / UNKNOWN / CANCELLED | ExecutionLedger 和对账证据 | RUNNING 或超时不能证明外部动作成功或失败 |

`RunStatus` 控制整体任务生命周期，`RunnerPhase` 定位下一步执行位置，`ExecutionStatus` 记录一次外部动作的效果认定。它们可一起写入一个检查点或事件，却不能互相代替。

### 5.4 ID、计数器与唯一性要求

- 一个 Session 可有多个 Run；一个 Run 可有多个 Turn 和 ToolCall。**Resume 同一个 Run 不分配新 Run ID**。
- `ToolResult` 以 `(run_id, call_id)` 精确关联已提交的 ToolCall；逻辑执行记录以同一对键唯一，不因重试另建一条逻辑记录。
- `ExecutionAttempt` 可以有多个，但必须在可对账、重新授权、符合重试策略的前提下创建；不能因为存在 Attempt 表就宣称提供 exactly-once。
- `session_seq` 按 Session 递增，`run_seq` 按 Run 递增，必须在 SQLite 写事务内分配，禁止以时间戳或 Python 进程自增变量代替。
- `message_id` 是消息身份，`event_id` 是事实事件身份。`messages.event_id` 指向权威事件；消息顺序依据关联的 `session_seq`。

---

## 6. 一次 Run 的完整执行时序

### 6.1 场景

用户输入：

用户通过 CLI 提出目标：修复当前项目中失败的测试。
该任务可能包含多次模型推理、读取文件、运行 Bash、应用 Patch、再次验证，直至完成或者被安全暂停。

### 6.2 规范时序

![图 4：一次 Coding Run 的端到端时序](assets/architecture/04-run-sequence.svg)

### 6.3 按责任理解

| 阶段 | 所有者 | 关键输出及约束 |
|---|---|---|
| 创建 | CLI/ApplicationService + UoW | Session、Run、UserMessage 已提交 |
| 决定目标/编译输入 | ModelRouter → ConfigResolver → ContextBuilder + ModelViewCompiler | 冻结协议与能力后，从权威历史生成 `Message[]`，保留配对及可信等级 |
| 模型路由 | ModelGateway + Profile/Router/AdapterRegistry | 验证能力和 `adapter_id`，生成不可变调用配置 |
| 网络响应 | ProviderAdapter + StreamAssembler | 原生事件归一化、聚合、处理非完整输出/推理续接 |
| 模型事实 | Runner + UoW | 提交完整 ModelResponse 对应的 Message 和 ToolCall 意图 |
| 执行授权 | ToolRegistry + Policy/Approval/Hooks | DENY / ASK / ALLOW，有效参数完整且符合权限 |
| 工具副作用 | ExecutionLedger + Handler/Sandbox/Workspace/MCP | PREPARED → preimage → Attempt → Handler |
| 结果提交 | UoW / Checkpoint / Outbox | 结果、事件、账本关联提交；UNKNOWN 暂停对账 |
| 继续或结束 | Runtime + Context | 仅基于已提交事实进入下一轮/终态 |
| 推送与投影 | EventBus + JSONL Projector | SQLite COMMIT 后发布；流式 UI 增量不作恢复依据 |

### 6.4 一个可追踪的执行样例

下面展示一次 `run_002` 的**示例事件顺序**。事件名称与序号用于解释关系，不表示每个实现必须产生数量完全相同的事件；真实事件清单以工程规范第 10 章为准。

| `run_seq` | 事实事件 | 状态含义 | 下一步允许发生什么 |
|---:|---|---|---|
| 1 | `run.started` | 开始一次目标执行 | 构建 Context |
| 2 | `model.response.completed` | 完整模型响应已确认 | 检查完整 ToolCall |
| 3 | `tool.execution.prepared` | 有明确已提交的意图 | 完成必要 preimage、准备 Attempt |
| 4 | `tool.execution.started` | Attempt 已提交，命令可能已发送 | 调用 Handler / 等待观察结果 |
| 5 | `tool.execution.completed` | Ledger + ToolMessage + Event 已确认 | 在新 Context 中使用工具结果 |
| 6 | `model.response.completed` | 模型基于确认事实给出新动作或终答 | 继续工具调用或进入 Verify |
| 7 | `run.completed` | 必要验证与最终状态已提交 | 正式向客户端宣告完成 |

特别要区分**流式 UI 增量**与**已提交事实**：模型正在吐字时，CLI 可以显示临时 Delta；但这些字符不是数据库事实，也不能触发未完整组装的 ToolCall。只有完整、规范化并已提交的模型响应，才能进入工具调度。

### 6.5 Runner 的循环控制原则

```text
restore state with lease / fencing
while RunStatus == RUNNING:
    check cancellation, max_turns, token_budget, deadline
    context = ContextBuilder.build_new_snapshot(committed_history, policy)
    response = ModelGateway.generate(context, provider_config)
    if incomplete(response): persist interrupted state; stop or safe retry
    commit complete assistant response + tool-call intents
    if response contains ToolCall:
        for call with controlled concurrency:
            dispatch via ToolExecutor (may return DENY / ASK / UNKNOWN)
            if suspended: persist pause and return
        reload committed RunState; continue
    if final response:
        run required verification under the same security boundary
        commit final message + terminal RunEvent; return
    apply bounded turn policy and continue
```

伪代码用于说明调用责任而非可直接执行的实现；特别是 ToolExecutor 自行负责“意图、Attempt、实际执行、结果确认”之间的事务边界，Runner 不应绕开它操作 Handler。

---

## 7. ToolCall 的授权与执行机制

### 7.1 工具完整执行链

![图 5：ToolCall 的授权与外部执行流程](assets/architecture/05-tool-gate.svg)

### 7.2 工具状态与错误语义

- `DENY`：工具没有执行，拒绝作为结构化结果提交，必要时反馈模型。
- `ASK`：持久化审批请求，Run 进入 `WAITING_APPROVAL`；审批后必须再次校验 actor、参数哈希、工作区、策略版本和有效期。
- `PREPARED`：执行意图已提交，**并非**实际动作完成。
- `RUNNING`：Attempt 已记录且可能已发出；崩溃后仍须对账实际效果。
- `SUCCEEDED / FAILED`：结果已确认；工具传输/执行状态与业务退出码需分开。
- `UNKNOWN`：外部是否产生副作用无法判定，暂停自动重试。

**举例**：`pytest -q` 的进程正常结束且 `exit_code=1`，可能意味着测试失败，而不是 ToolExecutor 的运行故障。Shell、Git push、远端 API 等不透明副作用若结果未知，不能简单“超时再试”。

### 7.3 写文件的附加要求

对于由 Trailcore 管理的 `write_file/apply_patch`：授权 → **事务提交 PREPARED** → 读取并持久化前像/前置哈希 → **事务提交快照引用及 RUNNING Attempt** → 条件写入 → 记录后像/ChangeSet → **事务提交 ToolResult、Ledger、ToolMessage、RunEvent、Checkpoint**。Rewind 必须在写回前检查当前文件仍符合期望后像哈希；用户后来改过文件时禁止直接覆盖。

### 7.4 DENY、ASK、ALLOW 和 UNKNOWN 的不同处理

| 分支 | 是否能执行外部动作 | 记录与恢复要求 | 模型接收到什么 |
|---|---|---|---|
| DENY | 否 | 已提交的拒绝理由与关联结果 | 结构化拒绝结果，必要时改计划 |
| ASK | 等待批准期间否 | 持久化 ApprovalRequest、参数哈希、actor、Policy 版本、到期时间；释放执行资源 | Run 暂停，收到明确审批后重新校验 |
| ALLOW | 仅完成 PREPARED/必要 preimage/Attempt 后 | 参数、作用域、执行者 fence、执行账本可查询 | 执行后收到已确认结果 |
| UNKNOWN | 默认停止后续可能重复副作用的自动执行 | 标记不确定并进入 Reconciler | 只有确认效果后才能继续 |

`ToolExecutor` 是工具门禁总入口，`SandboxBackend` 是**执行隔离**。Policy 决定“可不可以执行”，Sandbox 决定“在哪里、以什么隔离条件执行”。没有这两种边界的任何一种，都不能视为可靠 Coding Agent。

---

## 8. SQLite、JSONL、Blob 和恢复链路

### 8.1 四种对象不要混淆

| 对象 | 权威用途 | 是否可以重建 | 不承担什么 |
|---|---|---|---|
| SQLite (`Session/Run/RunEvent/Message/Ledger/Checkpoint`) | 在线已提交事实和状态 | 必须备份；视图可以依据事实校验/重建 | 不存无限长 stdout |
| JSONL | SQLite 事件的顺序投影，方便审计、诊断和导出 | **可以从 SQLite 重建** | 不主导 Run 状态和恢复 |
| BlobStore | 工具长输出、附件、摘要和文件前像等不可变内容 | 部分需要从备份恢复；不能假设可无损重建 | 不决定任务是否完成 |
| WorkspaceSnapshot / ChangeSet | 记录文件内容与版本引用，支持受控回退 | 根据保存的 Blob 和变更证据使用 | 不等于 RunCheckpoint |

### 8.2 存储事务与 JSONL 投影

![图 6：SQLite、Outbox、JSONL 与 Blob 的存储拓扑](assets/architecture/06-persistence.svg)

SQLite COMMIT 与 JSONL append 不是双介质原子事务：提交后进程崩溃，Projector 需从 Outbox 补导；JSONL 已写半行则校验修复；已写成功但未确认导出则按 `event_id`/序号去重。不能反向把 JSONL 的未提交文本当作权威事实。

### 8.3 V1 存储实体关系

```text
Session(session_id)
 ├── Run(run_id, session_id, status, phase, version)
 │    ├── Turn(turn_id)
 │    ├── ToolCall(run_id, call_id)
 │    │    └── ExecutionRecord(execution_id)
 │    │         └── ExecutionAttempt(attempt_id)
 │    └── RunCheckpoint(run_id, source_run_seq)
 ├── Message(message_id, event_id, run_id?)
 └── RunEvent(event_id, session_seq, run_id?, run_seq?)
      └── JsonlOutbox(event_id)
```

以上为**逻辑实体视图**，并非完整数据库外键表设计；SQLite 具体 DDL、索引、唯一约束、CAS、Lease/Fencing 以正式工程规范第 10 章为准。

### 8.4 安全恢复

![图 7：崩溃恢复与 UNKNOWN 对账决策](assets/architecture/07-recovery.svg)

**Run 恢复 != 文件回退 != 模型流续接**：Checkpoint 保存可序列化的控制状态与水位，Recovery 重建安全状态；WorkspaceSnapshot 支持文件回退；模型流在崩溃后可能需要重新请求，不能声称恢复原协程或未提交的 token 增量。

### 8.5 SQLite + JSONL 的失败窗口

| 故障位置 | SQLite 状态 | 恢复策略 |
|---|---|---|
| SQLite COMMIT 前崩溃 | 原子事务未确认；不能把本次动作当作已提交事实 | 回滚未提交记录；外部副作用在此之前本就不应触发 |
| SQLite COMMIT 后、JSONL 前崩溃 | 已提交事实有效，Outbox 仍待处理 | Projector 恢复补投影，不改变 Run 已确认状态 |
| JSONL 最后一行写了一半 | SQLite 事实完好，文件尾部不完整 | 独占锁下检查与修复文件尾部，再补写缺失事件 |
| JSONL 完整写入但未回写投影进度 | SQLite + JSONL 均有事件 | 比较 `event_id` / 序号 / 哈希，跳过重复写入 |
| Bash 已执行但结果未提交 | PREPARED/RUNNING，外部效果可能存在 | Ledger + 沙箱/工作区/远端对账，不能自动重试 UNKNOWN |
| 文件快照 Blob 缺失 | SQLite 引用可能仍在 | 报损坏并 fail-safe，不能声称可安全回退 |

### 8.6 为什么不让 JSONL 作为第二套权威

SQLite 事务无法与 JSONL 文件追加组成跨介质的 ACID 提交。Trailcore V1 选择 **SQLite 保存可验证事实事件和投影状态，JSONL 只映射这些已提交事实**，以消除“双权威数据库互相覆盖”的设计歧义。

`run_events` 是权威事实流；`runs` 和 `messages` 是查询与状态视图；`run_checkpoints` 是带水位的加速恢复快照；`tool_executions` / `tool_attempts` 是外部效果证据；`jsonl_outbox` 是投影待办。它们以一个短事务提交一致的组合变更，不要求多次 `save()` 自己推导出事务性。

### 8.7 三种不相同的“恢复”

- **Session 恢复**：从已提交 Message/Event 恢复持续对话历史。
- **Run Recovery**：结合 Checkpoint、已提交事件、Lease/Fence、Ledger 和外部状态，对照安全边界恢复控制流。
- **Workspace Rewind**：用户显式选择变更锚点，在哈希与文件版本不冲突时恢复可控文件内容；不承诺撤销任意 Bash、Git push 或 API 效果。

---

## 9. Context、Model 与可选能力如何接入

![图 9：ContextBuilder 与 ModelGateway 的协作边界](assets/architecture/09-context-model.svg)

### 9.1 Context 不等于 Session 原始历史

会话保存**不可变、版本化事实**，模型只能接收一次请求编译出的派生视图。先按任务的基础要求由 Router 选择目标并冻结模型/协议能力，再据此选取和编译上下文。借鉴 Pi 中 `AgentMessage → convertToLlm → Message` 的边界，但 Trailcore 使用 SQLite 历史事实和 `ContextSnapshot`，不额外引入一套可写的 AgentMessage 历史。

```text
SessionStore: 已提交消息 / 执行事实 / 原生状态引用
    + ModelRouter → ResolvedModel(adapter_id, capabilities)
    ↓ ContextBuilder: 按目标能力选择、权限、来源、预算、压缩
ContextSnapshot
    ↓ ModelViewCompiler: 角色和内容合法性、工具配对、目标能力
ModelRequest(messages[], provider_state_ref?)
    ↓ ModelGateway / ProviderAdapter: 原生编码 / 事件归一化
    ↓
ModelEvent → StreamAssembler → 完整 ModelResponse
    ↓
Runtime 提交事实；工具意图经过 ToolExecutor
```

同源 Provider 的私有推理/签名在明确可续接时才按原协议使用。跨 Provider 切换保留可移植文本、工具调用与工具结果，排除不可移植推理状态；如果关键能力无法表示，显式报错或经定义的降级，不能静默丢字段。

### 9.2 模型网关的内部责任分工

| 组件 | 职责 |
|---|---|
| `ModelRegistry` / `ModelCapabilities` | 逻辑模型、远端 ID、上下文/工具/多模态能力 |
| `ProviderCatalog` / `ProfileManager` | 服务商认证配置、可用 API 协议、版本和多账户 |
| `ModelRouter` / `ConfigResolver` | 解析逻辑模型并冻结 `ResolvedModel` |
| `AdapterRegistry` | 根据显式 `adapter_id` 选择适配器，支持同服务商多协议 |
| `ProviderAdapter` | 原生请求、HTTP/SSE、错误映射与原生状态读写 |
| `StreamAssembler` | 多内容块索引聚合、结束原因、完整性校验 |
| `ProviderStateStore` | 受控保存原生续接引用与必要 Blob |
| `UsageMeter` / `RetryPolicy` | Token、费用、限流和重试判定 |

**模型名称不能决定协议类型。** Provider Profile 与 ModelEntry 是不同维度；不同模型或服务商可能复用相同协议。先选目标模型与协议，再按其能力编译模型输入。

### 9.3 可选系统挂载点

![图 8：扩展能力按需接入，而不是直接插入 AgentRunner 内核](assets/architecture/08-extension-points.svg)


- Commands：在用户请求进入 Agent Loop 前执行确定性命令。
- Instructions / Skills / Memory / Code Intelligence / Attachments：在 Context 输入选择阶段参与，来源和权限分级。
- Hooks：在经授权的生命周期扩展点执行，不能替代最终 Policy。
- MCP：通过统一 ToolRegistry + Handler 暴露能力，而非绕开执行器。
- Planning / Subagents：由 Runner 按复杂度创建任务或 Child Run，父子预算与权限受限。
- Verification：工具后或最终完成前按策略运行；没有证据不能报告通过。
- Plugins：主要在装配/发现阶段添加可用能力；不为单个模型 Turn 任意安装新代码。
- Evaluation：独立的离线回归和质量衡量，不是普通 Run 的强制节点。

---

## 10. 依赖方向和装配规则

### 10.1 静态依赖原则

![图 2：核心模块与基础设施面向 Contracts/Ports 的静态依赖图](assets/architecture/02-dependencies.svg)


```text
contracts/       # 无 SDK/SQLite/CLI 依赖，定义稳定模型
   ↑
ports/           # 只引用 contracts/ 和抽象协议
   ↑                         ↑
app/runtime/context/tools    models/persistence/sandbox/workspace
（使用 Ports）              （实现 Ports）
              ↑
bootstrap/ 负责在进程入口组合具体对象
interfaces/ → ApplicationService
```

本图以“谁可引用谁”为准：核心业务模块和外部适配器都向内依赖 Contracts/Ports；Bootstrap 是**组合根**，可引用具体实现，不是通用业务层。

### 10.2 明确禁止的直接依赖

- `runtime/runner.py` → `models/adapters/openai_responses.py`：禁止，改用 ModelGatewayPort。
- `runtime/runner.py` → `persistence/sqlite/database.py`：禁止，改用 Store/UoW Ports。
- `runtime/runner.py` → `subprocess.run(...)`：禁止，使用 ToolExecutor/SandboxPort。
- `context/builder.py` → `tools/executor.py`：禁止 Context 隐式执行工具。
- `persistence/` → `runtime/runner.py`：禁止基础设施反向依赖 Runner 实现。
- Skill/Hook/MCP → 跳过 Policy 和 Ledger 的工作区写入：禁止。

### 10.3 Bootstrap 装配示意

```text
BUILD_TRAILCORE_APP(settings):
  VALIDATE 身份、凭据引用、Policy/Mode 与 schema_version
  ASSEMBLE SQLite UoW / SessionStore / EventStore / Outbox / Blob / ProviderStateStore
  ASSEMBLE ProviderCatalog / ProfileManager / ModelRouter / AdapterRegistry
  REGISTER protocol adapters; ASSEMBLE ModelGateway + StreamAssembler
  ASSEMBLE ContextBuilder + ModelViewCompiler（目标能力先解析）
  ASSEMBLE ToolRegistry / Policy / Approval / Hooks / ToolExecutor / Sandbox / Workspace
  ASSEMBLE RecoveryCoordinator + AgentRunner(只消费 Ports)
  RETURN ApplicationService + CLI/API
```

所有外部副作用在 UoW 短事务之外进行；Bootstrap 是唯一引用具体实现的组合根。

### 10.4 一次进程启动的装配顺序

1. 读取用户与项目配置，校验敏感凭据引用，解析可信 Policy 和 Mode。
2. 初始化 SQLite / Schema Migration / UoW / Stores，再初始化 BlobStore、Outbox 与 Projector。
3. 构造模型 Profile / Router / ProviderAdapter，注册可用的 ToolDefinition 与 Schema。
4. 构造 Sandbox、Workspace、Policy、Approval、Hooks、ToolExecutor，并将 Storage Port 注入到 Executor。
5. 构造 ContextBuilder、RecoveryCoordinator、AgentRunner，最后由 ApplicationService 暴露给 CLI/API。
6. 启动按需事件投影/后台 Worker。进程退出时依赖生命周期应能被反向有序关闭。

装配时使用具体实现；调用方只看 Port。这样 FakeProvider、FakeSandbox 和可控故障存储能够完整替换外部依赖，不需要在 Runner 中添加厂商或数据库 `if/else`。

### 10.5 统一路径与命名

- 唯一公共类型位于 `contracts/`，唯一协议适配实现位于 `models/adapters/`；禁止 `models/contracts.py` 或 `models/providers/` 各自再定义同名 Message/ModelResponse。
- 单仓库单包 `src/trailcore/`；CLI 入口位于 `interfaces/cli/`，装配位于 `bootstrap/`。
- 模型视图编译位于 `context/model_view.py`，不负责 Provider 的 JSON/SDK 映射。
- `ProviderKind`、`ProviderProfile`、`adapter_id`、`remote_model_id`、逻辑 `model_id`、`ProviderStateRef` 不得合并成单一字段。

## 11. 模块设计文档与交付契约

### 11.1 逐模块详细设计文档

本文件是总览。后续每个重要模块使用独立文件：

```text
docs/modules/
├── runtime.md
├── models.md
├── context.md
├── sessions.md
├── tools.md
├── persistence.md
├── recovery.md
├── security.md
├── sandbox.md
├── workspace.md
├── skills.md
├── hooks.md
├── memory.md
├── mcp.md
└── ...
```

每份详细设计文件统一包括：**目标与非目标、职责/边界、内部组件、数据结构、提供/使用的 Port、执行时序、状态/错误/取消语义、持久化边界、典型伪代码、正常/异常/故障测试、源码目录映射、对权威规范的引用**。

### 11.2 文档—代码—测试映射

| 文档 | 源码 | 首批测试 |
|---|---|---|
| `docs/modules/runtime.md` | `src/trailcore/runtime/` | `tests/unit/runtime/`、`tests/integration/` |
| `docs/modules/models.md` | `src/trailcore/models/`、`src/trailcore/context/model_view.py` | `tests/contract/models/`、`tests/contract/providers/` |
| `docs/modules/tools.md` | `src/trailcore/tools/` | `tests/unit/tools/`、`tests/security/` |
| `docs/modules/persistence.md` | `src/trailcore/persistence/` | `tests/integration/persistence/`、`tests/recovery/` |
| `docs/modules/recovery.md` | `src/trailcore/recovery/` | `tests/recovery/` |
| `docs/modules/workspace.md` | `src/trailcore/workspace/` | `tests/integration/workspace/` |

一个模块只有具备**可调用接口、Fake 实现、契约测试、正常流程、异常流程和适用的进程崩溃测试**，才能标为完成；创建目录、定义空类或写出伪代码不算功能实现。

### 11.3 每份模块设计应当提供可执行的契约

以 `tools.md` 为例，建议采用固定章节：模块目标/非目标 → 入口与对外 Port → 内部组件 → 数据对象 → 正常时序 → 取消/异常/重试 → 权限与持久化边界 → 伪代码 → Fake 实现 → 测试矩阵 → 源码映射 → 对权威规范的引用。

行为接口伪代码：

```text
ToolExecutorPort.HANDLE_TOOL(run_context, tool_call) -> ToolDispatchOutcome
ToolDispatchOutcome = 已确认 ToolResult | WAITING_APPROVAL | PAUSED_RECONCILIATION | DENIED
规则：Port 只定义调用契约；真实执行、权限和账本由实现负责。
```
`ToolDispatchOutcome` 应区分结果已提交、等待审批、等待对账、已拒绝等状态，不应该只返回一个布尔值 `success`。该 Port 的测试至少包括无效 Schema、DENY、ASK 后参数改变、UNKNOWN 不盲重试，以及“结果提交后 Runner 才进入下一轮”。

若一个模块尚未完成**超时/取消语义、Fake 适配器、契约测试及适用的进程 kill 故障测试**，即使创建了目录与类，也只标记为“设计/部分实现”，不可标记生产可用。

---

## 12. 模块开发与验收

按依赖关系逐模块完成正式实现，不通过简化版跳过公共契约。每个模块交付：明确职责、所有公开字段与 Port、完整实现、Fake/Adapter、单元与契约测试、错误/取消语义；涉及持久化或外部副作用的模块还需故障注入与恢复测试。

- **Contracts / Ports**：运行时校验、序列化/反序列化、Schema 版本与接口契约一致。
- **Model Adapter / Context**：以 `adapter_id` 分发，转换统一 Message；工具 ID、块顺序及原生续接能力通过契约测试，半截 ToolCall 不执行。
- **Policy / Executor / Workspace**：硬拒绝先于 Hook，审批重新绑定参数；PREPARED → preimage → Attempt → Handler → outcome。
- **Persistence / Recovery**：Run 状态、消息、事件、账本、Checkpoint 及 Outbox 一致提交，UNKNOWN 不盲重试。
- **Runtime / Context / Extensions**：只消耗已提交事实，扩展不提升权限，所有循环有界可取消。

模块完成须对应可运行测试，不能以空类、`pass`、文档已写或单个演示脚本代替验收。详细用例以工程规范 §21、§22 和本文件 §16 为准。

## 13. 文档路径与维护规则

```text
docs/
├── 整理架构与模块设计/
│   ├── Trailcore_整体架构与模块设计.md
│   └── assets/architecture/*.svg
└── 系统架构与工程实现规范/
    ├── Trailcore_系统架构与工程实现规范.md
    └── assets/*.svg
```

源码、测试和模块设计均以工程规范的唯一数据契约与流程约束为准。新增模块详设时应有正式 Port、职责、错误语义和测试，不建立平行的数据模型。更改授权、工具执行、恢复或依赖关系时，同时核对引用图像；SVG 直接作为独立资源保存，不使用 Mermaid 内嵌图形。

## 14. 架构评审清单

- [ ] 仓库、Python 包和 CLI 名称统一为 `trailcore`，文档都在 `docs/`，根目录只有 README 等工程配置。
- [ ] 目标源码模块与文档模块名称一致；新增模块先明确职责和提供/使用的 Port。
- [ ] Runtime 不直接依赖 Provider SDK、SQLite 或 Bash 实现。
- [ ] `Session → Run → Turn` 与 `ToolCall → ExecutionRecord → Attempt` 的 ID 和关联清楚。
- [ ] `session_seq`/`run_seq` 由 SQLite 写事务分配；Run 状态与事实提交一致。
- [ ] 完整 ToolCall 先落盘，工具经过 Schema、可信 Policy、可选 Hook 和审批。
- [ ] 副作用前先提交 PREPARED，工具结果确认和模型下一轮之间存在明确事务边界。
- [ ] JSONL 可重建；Outbox 允许补写和去重；Blob 引用可校验。
- [ ] Crash/Resume 先检查 Lease、Checkpoint、Ledger，UNKNOWN 不盲重试。
- [ ] Workspace Rewind 不被混同于 Run Recovery。
- [ ] Skills、Memory、Hooks、MCP 等扩展没有绕开权限或事实存储。
- [ ] 各模块拥有 Fake、契约测试、故障测试和可追溯的文档映射。
- [ ] 不同 Provider 的文本+工具混合响应、部分 SSE、工具配对、推理续接及跨模型切换有验证证据。
- [ ] 开发状态区分“计划 / 设计 / 已实现 / 已测试 / 可交付”。

---

## 15. 典型场景与故障矩阵

### 15.1 场景一：同一 Session 内连续提问

用户第一次请求 `分析仓库结构`，创建 `run_001`；第二次请求 `修复刚才指出的 Bug`，创建 `run_002`，但两次共享 `session_001`。第二次 `ContextBuilder` 可以从 SQLite 选择第一次已提交的相关事实。**不允许通过拼接未提交的 UI Delta 伪造上一轮模型历史**。

### 15.2 场景二：一次 Run 有三个模型 Turn

- `turn_001`：模型要求读取文件，产生 `call_001`，提交意图后执行，结果持久化。
- `turn_002`：模型根据已提交的文件观察决定 `apply_patch`，提交 PREPARED、快照、Attempt，条件写入并记录 ChangeSet。
- `turn_003`：模型请求运行 `pytest -q`，ToolResult `exit_code=1` 说明测试未通过，Runner 根据策略进入下轮修复或失败终态，而不是将“Shell 已返回”当成“测试已通过”。

### 15.3 场景三：审批期间程序退出

`ToolExecutor` 将精确参数摘要、批准主体、Mode/Policy 版本和有效期写入 ApprovalRequest，并将 Run 转为 WAITING_APPROVAL。等待审批不持有 SQLite 长事务或持续占用 Worker。用户同意后必须**重新校验**工具版本、参数、当前工作区修订和可信策略，再重新取得租约与执行权。

### 15.4 场景四：工具执行完毕但尚未写结果时崩溃

SQLite 有 PREPARED/RUNNING 和 Attempt，但可能没有最终 ToolResult。恢复器不能把“无 ToolResult”直接解释为“尚未执行”，也不能盲目重跑 Shell。它要先核查真实进程、工作区哈希、远端对象或幂等键；能确定就补记事实，无法确定就标 UNKNOWN 并暂停。

### 15.5 场景五：CLI 断线和 JSONL 投影落后

CLI 连接断开并不一定意味着 Run 被取消；独立的取消命令需要提交明确意图。重连时客户端可通过已提交事件游标补齐事实。JSONL 投影即使落后，也不应改变 SQLite 中 Run 的确认状态。

## 16. 关键接口及实施验收样例

### 16.1 关键不变量的故障测试

| 编号 | 不变量 | 验收断言 |
|---|---|---|
| INV-01 | 模型未完整返回 ToolCall 时不能派发执行 | 将 Provider stream 随机截断，工具 Handler 调用次数必须为零 |
| INV-02 | 外部副作用执行前有可查询意图 | 在工具派发边界杀死进程，重新打开数据库可审计 PREPARED/Attempt |
| INV-03 | ToolResult 已提交后才成为下一轮上下文依据 | 注入数据库提交失败，Runner 不得继续向模型提交该工具成功事实 |
| INV-04 | UNKNOWN 结果不得无条件重试 | 模拟外部动作已发生而回执丢失，恢复不能再次执行对应副作用 |
| INV-05 | JSONL 文件不是第二套权威状态 | COMMIT 后崩溃可补写投影，重复投影不得产生重复 event_id |
| INV-06 | 文件回退不能覆盖用户后续修改 | 故意改动 after_hash，Rewind 必须报告冲突并停止该文件回退 |
| INV-07 | 旧 Worker 不能推进已失效 Run | Fencing Token 更新后，旧 Worker 的状态写事务必须被拒绝 |

### 16.2 建议的跨模块契约测试入口

```text
tests/
  contract/   message_roundtrip / provider_mapping / cross_provider_handoff / model_gateway_contract / tool_executor_contract / store_port_contract
  integration/ run_create_and_message_commit / outbox_projection / patch_and_verify
  recovery/    kill_during_attempt / unknown_side_effect / checkpoint_replay
  security/    deny_before_hook / ask_revalidation / path_escape / read_only_mode
  e2e/         cli_fix_pytest_with_fake_provider / resume_after_restart
```

这些是**测试用例主题**，实际文件名与框架可在模块实施时统一。测试证据应回链到模块设计手册和开发状态表。

### 16.3 工程冻结时需要统一检查

- 一份权威 RunEvent/Message/ToolCall/ExecutionRecord Schema，不存在多套近似但字段不同的类型。
- 一份明确的 Runner 主循环和工具执行门禁，无平行的“简化版可直接执行工具”路径。
- 一份 SQLite 事务边界和 Outbox 策略，任何副作用操作都先有持久化意图。
- 一份恢复判定表，明确安全重试、需要对账、不可恢复三类结果。
- 一份目标工程目录、模块 Port 索引和图形源文件，所有修改同步通过评审。

---

