# Trailcore

> 一个面向代码理解、修改、测试与任务自动化的可扩展 Coding Agent 工程。
>
> Python 包名：`trailcore` · CLI 命令：`trailcore` · 建议运行时：Python 3.12 · 工程方式：`uv` 单包、`src/` 布局。

## 项目定位

Trailcore 计划实现一个**自研 Agent Runtime**，以统一数据契约和可替换接口连接模型、上下文、工具、权限、沙箱、工作区和持久化系统。目标不只是让模型调用工具，而是构建一个具备**状态管理、可恢复执行、安全授权和扩展能力**的 Coding Agent。

本仓库坚持以下原则：

- **运行时掌握控制权**：模型返回文本和工具调用意图，不能直接获得宿主机执行权限；Agent Runner 负责有界循环、状态转移和恢复协调。
- **跨模块使用统一契约**：`contracts/` 定义 Message、Run、ToolCall、ToolResult、RunEvent 等对象，`ports/` 提供抽象接口；厂商 API、SQLite、沙箱后端不进入 Runtime 核心代码。
- **外部副作用先持久化执行意图**：工具须经过 Schema 校验、可信 Policy、必要审批和执行账本后才能实际运行。
- **SQLite 是已提交事实的在线权威**：JSONL 为可补写、可校验的日志投影，BlobStore 保存不可变大内容；恢复时不盲目重放未知副作用。
- **模块化单体，逐步实现**：先完成模型、会话、工具和 Runtime 闭环，再接入 Skills、Hooks、Memory、MCP、Planning 和 Subagents 等可选能力。

## 仓库布局

```text
trailcore/
├── README.md                       # 项目定位与文档入口（本文件）
├── pyproject.toml                  # Python 包与 trailcore CLI 入口（计划）
├── uv.lock                         # 依赖锁文件（计划）
├── src/trailcore/                  # 产品代码；以模块边界组织
│   ├── contracts/                  # 通用领域契约
│   ├── ports/                      # 抽象接口
│   ├── bootstrap/                  # 配置解析和依赖装配
│   ├── interfaces/                 # CLI / 可选 API
│   ├── app/                        # ApplicationService
│   ├── runtime/                    # Agent Runner、状态机、预算和取消
│   ├── context/                    # 上下文构建与压缩
│   ├── sessions/                   # 会话和历史
│   ├── models/                     # ModelGateway、Router、Providers
│   ├── tools/                      # Registry、Validator、Executor、Builtins
│   ├── security/                   # Policy 和 Approval
│   ├── persistence/                # SQLite、JSONL、Blob
│   ├── recovery/                   # Checkpoint、重放和对账
│   ├── sandbox/                    # 可替换执行后端
│   ├── workspace/                  # 文件、Git、快照和 Rewind
│   ├── events/                     # 事件发布与订阅
│   └── ...                         # 可选扩展模块，详见架构文档
├── docs/                           # 所有设计和开发文档
├── tests/                          # 单元、契约、集成、安全和恢复测试
└── examples/                       # 逐阶段的可运行参考示例（计划）
```

**说明**：上面展示的是目标架构，不代表所有目录和能力已经实现。初始化时只创建实际需要的模块，不创建无意义的空实现。

## 文档导航

| 阅读目的 | 文档 | 内容 |
|---|---|---|
| **先理解整体工程** | [整体架构与模块设计](docs/Trailcore_整体架构与模块设计.md) | 完整目标目录、模块职责、协作流程、依赖规则、数据流、测试和开发阶段 |
| 深入具体实现 | `docs/specs/Trailcore_系统架构与工程实现规范.md` | 已有的工程实现规范，建议放入该路径；**不包含在当前两文件包中** |
| 后续模块细化 | `docs/modules/`（规划） | 逐模块的输入输出、接口、状态转换、异常与测试 |
| 后续开发路线 | `docs/development/`（规划） | 里程碑、验收条件、进度及编码约定 |
| 后续设计决策 | `docs/decisions/`（规划） | 架构决策记录（ADR） |

建议阅读顺序：**本 README → 整体架构与模块设计 → 工程实现规范第 0、19、9、6、10、20、21、36 章 → 对应模块细化文档**。

## 一次任务怎样流转

```mermaid
flowchart LR
    U[用户 / CLI] --> A[ApplicationService]
    A --> R[AgentRunner]
    R --> C[ContextBuilder]
    C --> M[ModelGateway]
    M --> R
    R --> T[ToolExecutor]
    T --> X[Sandbox / Workspace / MCP]
    X --> T
    T --> R
    R --> F[提交终态并反馈]
    P[(SQLite / UoW)]
    A -. 持久化 .-> P
    R -. 事件及状态 .-> P
    T -. 意图及结果 .-> P
```

以上是**协作关系示意**，不表示所有操作都在同一事务内：详细的先提交事实、工具门禁、执行账本和异常恢复次序以架构文档及正式规范为准。

## 开发纪律

1. 以 `contracts`、`ports` 和 `bootstrap` 维护清晰的依赖边界；禁止在 Runner 直接引入厂商 SDK、SQLite cursor 或宿主 Shell。
2. 所有跨模块接口交付数据契约、错误/取消语义、Fake 实现及契约测试。
3. 任何写入或外部副作用都必须先通过可信权限策略，并持久化明确的执行意图。
4. SQLite 事实在事务提交后才可用于恢复和正式发布；JSONL 不反向覆盖 SQLite。
5. 修改某项核心设计时同步更新权威规范、关联文档、测试与架构图。

## 当前说明

此 README 与架构文档构成**工程设计文档**，不是已经完成的产品功能声明。现阶段可以按文档中的阶段计划逐步搭建和实现源码。具体命令是否可运行，须以实际源代码和自动化测试结果为准。

---

**下一步**：打开 [`docs/Trailcore_整体架构与模块设计.md`](docs/Trailcore_整体架构与模块设计.md)，先确认模块边界、目录和运行时数据流，再从 Contracts / Ports / ModelGateway 开始实施。
