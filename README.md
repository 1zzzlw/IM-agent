# Lumina-Agent · 微光

面向仿真人聊天的可复用系统框架。当前已实现八系统的基础领域对象，MySQL、Redis、Nacos 的连接启动，以及本地 SQLite 文件与缓存表的自动初始化。聊天、模型调用、记忆处理算法和业务仓储尚未接入。

## 配置与启动

需要 Python 3.12+ 和 uv。在项目根目录执行：

```powershell
cd E:\AgentProject\imAgent
uv sync --extra server
# 没有 .env 时才执行；已有文件保留原值，参照模板补齐缺项。
if (!(Test-Path -LiteralPath .env)) { Copy-Item .env.example .env }
```

填写 `.env` 后启动：

```powershell
uv run --extra server python main.py
```

默认监听 `127.0.0.1:9090`。访问 `/docs` 查看接口，`/health/live` 检查进程，`/health/ready` 检查依赖，`/api/systems` 查看当前系统范围。

- **MySQL**：填写 `DATABASE__HOST/PORT/USER/PASSWORD/NAME`。数据库需事先存在；启动只执行连接检查，不自动执行创表 SQL。每个新物理连接设置北京时间 `+08:00`。
- **Redis**：填写 `REDIS__HOST/PORT/DB/PASSWORD`；有 ACL 用户时补 `REDIS__USERNAME`。本轮只连接，不写入业务缓存。
- **Nacos**：填写 `NACOS__SERVER_ADDR/SERVICE_NAME/GROUP_NAME/CLUSTER_NAME/REGISTER_IP`。注册端口默认使用 `APP__PORT`，端口映射时可单配 `NACOS__REGISTER_PORT`。`NACOS__NAMESPACE` 填命名空间 ID；空值表示 public。本轮只接服务注册与注销。
- **本地 SQLite**：默认启动时创建 `resources/storage/runtime/imagent-cache.sqlite3`，执行 `docs/sql/sqlite/imagent_local_init.sql`，初始化两张派生缓存表。重复启动保留已有数据和表结构；结构升级需另写迁移，不通过删库重建完成。用 `LOCAL_SQLITE__PATH` 修改位置，相对路径始终以项目根目录为基准；`LOCAL_SQLITE__ENABLED=false` 可关闭。无需安装额外驱动。

三个外部依赖和本地 SQLite 默认启用。暂时没有某项服务时，显式设置对应的 `DATABASE__ENABLED=false`、`REDIS__ENABLED=false` 或 `NACOS__ENABLED=false`。已有 `.env` 中的关闭开关继续生效。

开启的依赖连接失败会中止启动，并释放此前建立的连接。运行中依赖不可用，`/health/ready` 返回 503；关闭的依赖显示 `disabled`，不会伪装成已连接。Nacos 状态采用 SDK 的 gRPC 连接状态；MySQL、Redis 进行实时探测。本地 SQLite 检查文件和两张缓存表，文件丢失时返回不可用，不悄悄重建空库；MySQL 暂不检查业务表是否已经创建。

Nacos 2.x/3.x 默认需要同时可达 8848 和 gRPC 9848。跨机器访问还需将 `APP__HOST` 设为 `0.0.0.0`，`NACOS__REGISTER_IP` 填调用方能访问的实际 IP。正常退出会先注销 Nacos，再释放 Redis 和 MySQL。

配置只在宿主启动时加载，进程环境变量优先于根目录 `.env`。原有的 `DATABASE__MIN_CACHED/MAX_CACHED/MAX_CONNECTIONS/BLOCKING/CHARSET`、Nacos 分组/集群名称和四个 `REDIS_` 平铺调优变量仍兼容；Redis 新配置统一用 `REDIS__`，新名称优先。旧的 `MODELS/CHAT/RAG` 等配置暂不使用。Nacos 日志和缓存写入 `resources/storage/nacos/`。

## 库与服务宿主

以一个 Python 发行包提供八个可独立导入的系统，发行名为 `lumina-agent`，导入命名空间为 `imagent`。目前公开的是领域对象，服务用例和策略接口后续按实际功能补充。

```text
src/imagent/                    可复用库，按 src 布局组织
  contracts/                    少量公共类型、范围、时钟和错误契约
  systems/
    memory/                     记忆形成、检索、关联、保留状态
    character_state/            精力、活动、环境、注意力
    emotion/                    感受、混合和恢复
    dialogue/                   上下文表达与一次回复调用
    cognition/                  反思、新认识和修正建议
    relationship/               关系、信任与交往边界
    identity/                   身份、性格、价值观和稳定偏好
    goal_action/                目标、承诺和实际行动
  application/
    flows/                      可选的跨系统交流、记忆维护和事件编排
    reply_control/              连发合并、回复决策和旧结果作废
  plugins/                      注册、兼容检查和装配，待实现
  adapters/
    database/
      mysql/                    完整宿主的权威数据适配器
      local_sqlite/             自动初始化本地缓存文件/表及就绪检查
    vector_store/               Chroma 等索引适配器
    llm/                        文字模型和结构化输出适配器
    embedding/                  向量模型适配器
    redis/                      异步 Redis 连接
    nacos/                      服务注册、注销和 gRPC 状态
app/                            当前聊天服务的宿主
  api/                          HTTP/SSE 接入
  schemas/                      公开 DTO 与库对象之间的转换
  bootstrap/                    配置、凭据、路径、系统装配和生命周期
specs/
  contracts/                    JSON Schema 的唯一规范来源，待编写
  behavior/                     跨语言共享行为样本，待编写
tests/
  unit/                         单元检查
  integration/                  适配器、事务和宿主集成检查
  conformance/                  共享契约及行为一致性检查
docs/                           架构、插件契约与 SQL
resources/psychology/           保留的研究参考资料
```

各系统内部按职责保留 domain、application，以及必要的 engines、prompting 子目录。当前已实现 domain，其余业务层继续保留占位，不提供空壳服务冒充已实现能力。

系统核心不反向依赖 `app/`。导入系统不自动连接数据库、读取 `.env`、调用模型或启动线程。单独使用时由调用者提供仓储、模型、索引或时钟；完整人物流程由应用编排和统一工作单元管理提交。

## 初步领域对象

| 系统 | 公开对象 |
| --- | --- |
| 记忆 | `Observation`、`MemoryNode`、`RetentionState`、`WorkingMemory`、`RecallItem` |
| 人物状态 | `CharacterState`、`AttentionAppraisal` |
| 情感 | `EmotionVector`、`EmotionState`、`EmotionAppraisal` |
| 对话 | `Conversation`、`Message`、`DialogueReply` |
| 认知与反思 | `InsightDraft`、`ReflectionResult` |
| 人物关系 | `Relationship` |
| 人格与身份 | `Actor`、`Character`、`IdentityProfile` |
| 目标与行动 | `Goal`、`ScheduledAction` |

公共 `Scope` 标识用户/人物范围，`StimulusEvent` 表示刺激来源，`Clock` 允许注入时间。所有领域时间要求带时区，进入对象后规范成北京时间；不使用隐藏的当前时间作为持久数据的默认值。

`attention` 在人物状态评价中，`emotional_impact` 在情感评价中。长期记忆只保存正文、分类、事实有效性、来源、证据和普通关联；衰减强化参数独立放在 `RetentionState`。`RecallItem` 分别表达相似度和当前强度。跨节点的范围、存在性、证据环路及事务一致性仍需后续仓储/应用层校验，单个模型不能替代数据库约束。

```python
from imagent.contracts import Scope, SystemClock
from imagent.systems.character_state import CharacterState
from imagent.systems.emotion import EmotionState

scope = Scope(user_id="user-1", character_id="character-1")
now = SystemClock().now()
state = CharacterState(scope=scope, updated_at=now)
emotion = EmotionState(scope=scope, updated_at=now)
```

只使用这些对象时安装核心包即可，不需要数据库驱动。`mysql`、`redis`、`nacos` 是独立可选依赖，`server` 组合这些连接能力与 FastAPI 宿主依赖。构建库执行 `uv build`；发行物只包含 `src/imagent`，不包含 `.env`、数据库和服务宿主 `app/`。

## 框架检查

```powershell
uv run --extra server python -m unittest discover -s tests -v
```

现有检查使用 FastAPI TestClient，覆盖数据校验、配置优先级、事务回滚、连接失败清理、Nacos 注册/注销和健康状态变化。SQLite 使用临时目录中的真实数据库，验证自动初始化及数据保留；其他外部连接使用替身，不调用真实模型或写入 MySQL。外部服务联调需以你的实际连接配置启动验证。

## 数据归属

完整聊天宿主默认采用：

- **MySQL**：完整聊天、长期记忆正文与关系、人物快照、目标、工作记忆检查点、任务和变化记录。
- **本地 Chroma**：可重建的向量索引。
- **本地 SQLite（可选）**：派生缓存及本机索引版本登记。

正式业务表统一使用 `imagent_` 前缀。23 张表是整个宿主的正式创表方案，独立使用系统不自动建库；选择默认适配器时仍须满足其表依赖。其他宿主可以注入自己的存储实现。已有旧表的升级另写迁移，本次没有连接或修改实际数据库。

## 文档

- [01 项目需求文档](docs/01-项目需求文档.md)
- [02 项目功能文档](docs/02-项目功能文档.md)
- [03 人物行为与多 Agent 协作规则](docs/03-人物行为与多Agent协作规则.md)
- [04 典型场景与验收标准](docs/04-典型场景与验收标准.md)
- [05 项目开发计划表](docs/05-项目开发计划表.md)
- [系统架构：八系统职责、依赖方向与执行流程](docs/架构设计.md)
- [插件与跨语言契约：独立导入、策略替换、打包和 Python/TypeScript 对照](docs/插件与跨语言契约.md)
- [MySQL 与本地数据的归属及初始化说明](docs/sql/README.md)
- [MySQL 正式创表文件](docs/sql/mysql/imagent_init.sql)
- [可选本地 SQLite 创表文件](docs/sql/sqlite/imagent_local_init.sql)
- [参考资源说明](resources/README.md)

本轮保留实际 `.env` 值、正式 SQL 和参考资料；依赖及锁文件已按当前实现拆分。记忆存储 CRUD、保留引擎、检索、反思、情绪演化、上下文组装、对话模型调用、插件注册器和正式跨语言契约均留待后续实现。
