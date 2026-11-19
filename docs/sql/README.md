# 数据存储归属与目标 SQL

本目录是完整 imAgent 聊天宿主的正式创表设计。当前已实现八系统基础领域模型和连接启动，业务仓储后续按这份 SQL 实现。MySQL 保存权威数据，本地保存可重建的派生数据。服务启动自动执行 SQLite 缓存初始化 SQL；MySQL 创表仍需手动执行。

| 文件/位置 | 用途 | 当前状态 |
| --- | --- | --- |
| [mysql/imagent_init.sql](mysql/imagent_init.sql) | MySQL 8.0.16+ 的 23 张正式业务表，前缀 imagent_ | 新架构创表文件，不是旧版升级或数据导入 |
| [sqlite/imagent_local_init.sql](sqlite/imagent_local_init.sql) | 可选 SQLite 的 2 张本地缓存/索引登记表 | 可重复初始化，不升级已存在的表结构 |
| resources/storage/chroma/ | Chroma 自己管理的向量文件 | 没有额外的手写 SQL，也不直接改 Chroma 内部 SQLite |
| resources/storage/runtime/imagent-cache.sqlite3 | 本地 SQLite 默认位置 | 启动时自动创建文件和两张缓存表，可配置路径或关闭 |

新服务及测试后续统一使用上表按数据库分类的路径。旧版 SQL、测试和业务实现不在当前框架中保留；已有数据库的升级仍需另写迁移脚本。

## 1. 哪些放 MySQL，哪些放本地

| 数据 | MySQL | 本地 | 原因 |
| --- | --- | --- | --- |
| 完整聊天原文、发言顺序、会话归属 | message / conversation | 仅可缓存最近窗口 | 换设备、重启服务或丢失索引后仍完整保留 |
| 短期原话窗口 | 从 message 按会话和顺序读取 | 默认内存；可选 SQLite recent_window | 条数和上下文预算决定窗口，不再维护另一份权威聊天 |
| 当前话题和未完问题 | working_memory 检查点 | 可选 working_memory 缓存 | 进程重启后可接续；承诺和待办本体在 goal |
| 长期记忆正文、来源、证据与普通关联 | memory 与 source/evidence/link | Chroma 嵌入文本及节点引用 | 结构化业务关系不能仅存在向量库 |
| 记忆衰减与强化状态 | memory_retention | 本次回忆视图可缓存 | 实际回忆次数和稳定性属于角色长期数据 |
| 人物状态、情感、身份、关系、目标 | 各系统自己的表 | 需要时短暂读取，不作为本地权威快照 | 多端看到一致人物，不因某个服务实例丢盘而重置 |
| 反思的新认识 | type=thought 的 memory 与 evidence | 可生成向量索引 | 认知负责生成，记忆负责保存，不复制两份正文 |
| 可恢复任务、实际变化、消息投递 | runtime_task / runtime_trace / outbox | 普通应用日志可另落文件 | 不能因本地缓存丢失而丢掉唯一待办或已保存的回复 |
| 向量与本机索引版本登记 | 主库保存可重建的记忆和索引任务 | Chroma；SQLite local_vector_entry 可选 | 向量更新发生在主库事务之后，需要失败重试 |

SQLite 默认启用并在启动时初始化。可用 `LOCAL_SQLITE__ENABLED=false` 关闭，使用 MySQL + 内存窗口 + Chroma；用 `LOCAL_SQLITE__PATH` 修改文件位置，相对路径按项目根目录解析。

## 独立系统与存储插件

系统核心位于 src/imagent/systems，不直接拼接本文件中的 SQL。默认 MySQL、SQLite 和向量库实现位于 src/imagent/adapters，由宿主 app/bootstrap 选择和注入。

- 23 张 MySQL 表服务于整个人物宿主，单独导入系统时不自动建表，也不自动连接数据库。
- 仅使用记忆系统时，可以由调用者提供仓储、来源读取和可选索引能力，不需要启动其他七个系统。
- 选择默认 MySQL 适配器时，需要满足它使用的完整表依赖。例如记忆来源依赖 observation、stimulus_event，聊天来源还涉及 message/conversation，并经由基础人物表确定归属。独立导入不意味着这些外键依赖可省略。
- 其他存储插件自己声明初始化、事务能力和数据迁移要求。跨系统原子提交只能使用支持同一工作单元的适配器；不能将几个各自提交的数据库连接拼成一次假原子事务。
- 运行路径、数据库连接和媒体/索引位置由宿主显式传入；库不依赖当前工作目录或仓库中的 resources 路径。

当前两份 SQL 继续作为正式建库来源。以后发行内置数据库适配器时，要在构建流程中带上所需迁移资源并校验与本目录一致，不能要求安装包去读取开发仓库的 docs，也不维护第二份手写 DDL。

更多约定见 [插件与跨语言契约](../插件与跨语言契约.md)。本次不改变已有 SQL 表名和结构。

## 2. MySQL 表与系统对应

下表省略公共前缀 imagent_。后续结构变更另写迁移脚本。

| 归属 | 表 |
| --- | --- |
| 公共身份和隔离 | user_space、actor、character |
| 人格与身份 | identity |
| 人物状态 | character_state |
| 情感 | emotion_state；单次评价原因和 emotional_impact 在 trace |
| 历史与对话上下文 | conversation、message、working_memory |
| 事件与获知范围 | stimulus_event、observation |
| 记忆 | memory、memory_source、memory_evidence、memory_link、memory_retention、memory_processing |
| 人物关系 | relationship |
| 目标与行动 | goal、scheduled_action |
| 应用编排/投递 | runtime_task、runtime_trace、outbox |
| 认知与反思 | 使用 reflection 类型任务记录过程，通过记忆系统保存 thought 及 evidence，不另复制认识表 |

数据范围统一带 user_id + character_id；多数引用使用复合外键，避免用户、人物、会话之间串用 ID。关系目标使用同一用户空间的稳定 actor_id，不能用显示名称充当人物主键。

数据库没有承担全部业务判断。thought 证据至少两条、无环、来源有效性、双方已确认、获准字段和同一刺激只生效一次，由领域服务与统一事务提交保证。

### 三种不同的记忆关系

```mermaid
flowchart LR
    T[thought 认识] -->|memory_evidence：推导依据| E[event 经历]
    E -->|memory_source：获知来源| O[observation]
    O --> V[stimulus_event]
    V --> H[message 原始发言]
    E ---|memory_link：普通语义关联| N[另一条记忆]
    E --> R[memory_retention：衰减强化状态]
```

情绪和注意力不出现在 memory 主体中：当前情绪归 emotion_state，精力等归 character_state，本次 attention/emotional_impact 归 runtime_trace。保留引擎初始化时消费这些值。

## 3. 如何初始化

这是新架构的正式创表文件，本次没有执行导入。MySQL 先选中目标数据库，确认其中没有这些同名旧表，再执行对应脚本。若旧库已有 imagent_ 表，先另外设计迁移，不能靠重复执行本文件升级；普通 IM 表不在修改范围。

例如在项目根目录启动 mysql 命令行客户端：

```text
mysql --default-character-set=utf8mb4 -u 用户名 -p 数据库名
```

进入客户端后执行：

```sql
SOURCE docs/sql/mysql/imagent_init.sql;
```

也可在数据库图形工具中选库、打开 SQL 文件执行。文件没有 DROP，也没有演示用户、对话或真实密钥。MySQL DDL 不是整文件事务；中途失败要检查已创建内容，不能假设自动恢复为空库。不要重复执行首次建表脚本。

启用本地缓存后，服务启动会读取本目录 SQLite SQL 自动初始化，无需手动执行。需要单独初始化文件时，也可在项目根目录运行下面的标准库示例：

```python
from pathlib import Path
import sqlite3

target = Path("resources/storage/runtime/imagent-cache.sqlite3")
target.parent.mkdir(parents=True, exist_ok=True)
connection = sqlite3.connect(target)
try:
    connection.executescript(
        Path("docs/sql/sqlite/imagent_local_init.sql").read_text(encoding="utf-8")
    )
finally:
    connection.close()
```

已有表的结构升级应新增迁移文件。SQLite 的 IF NOT EXISTS 只避免重复建表，不保证旧结构变成新结构。

## 4. 写入、索引与故障处理

### 权威数据只在 MySQL 提交

接收原话时先写 message 和任务。人物变化提交时，核对 state_version、租约、回复代次和幂等键；消息与 outbox 在同一短事务中写入。模型网络调用在事务外完成。

回复已经保存并发布后，记忆整理失败只让后续任务失败或部分完成，不回滚实际发言。形成节点、来源、保留状态、处理标记和 index_sync 任务同事务提交。

### Chroma 不是第二个主库

索引项至少有 node_id、user_id、character_id、content_version、embedding_fingerprint；指纹由模型、接口标识和维度等形成，不含密钥。chat 节点首阶段不向量化。

索引工作者成功写入 Chroma 后，再登记本机 local_vector_entry。SQLite 登记失败可以重新 upsert；MySQL 的任务只有核对目标版本后才能完成。后续内容更新会产生更高版本，旧任务不能把新文本覆盖成旧版本。

检索候选必须回 MySQL 验证归属、内容版本、事实有效性和证据范围。本地登记表不是最终可信证明；Chroma 数据丢失或更换模型时仍要重建索引。仅更新记忆强度不重新生成向量。

单实例索引写入按人物/节点串行处理，写前重读主库最新版本。若以后多个进程共写同一索引，须使用统一索引工作者或能保证版本顺序的共享服务；仅比较版本后无锁写入仍有竞态。

### SQLite 缓存可丢弃

缓存键必须包含用户、人物和会话/查询等范围，检查源版本、消息水位和 TTL；其中任一不匹配就回主库重建。回忆缓存还应受最短 TTL 与新时间计算约束，不能复用过时强度。

主库事务完成后失效缓存。对外发送与再次决策前仍重新核对主库代次/版本；缓存只用于准备上下文，不作为提交依据。MySQL 不可用时明确失败，不进入本地离线写入再合并的第二条业务路径。

## 5. 时间和兼容边界

新设计沿用四系统实验的北京时间约定：

- MySQL 使用 DATETIME(6)，业务约定字段是北京时间；新仓储每个连接设置 time_zone = '+08:00'，写入前完成时区转换。
- SQLite 保存带 +08:00 的 ISO 文本；缓存时间只做缓存失效，不定义人物时间。
- API/模型上下文使用带时区时间，界面显示 Asia/Shanghai。

旧版仓储使用 +00:00 的连接和 UTC 时间约定，相关代码已清理。后续适配器按新约定设置连接并显式转换时间；旧值迁移先恢复实际时间点，再转北京时间。

`user_id` 来自可信接入层，不能信任客户端随意传入的用户标识。框架目录调整不意味着顺便重做登录、普通 IM 表、媒体存储或模型密钥管理。

参考：[MySQL CHECK 约束](https://dev.mysql.com/doc/refman/8.0/en/create-table-check-constraints.html)、[MySQL 时区说明](https://dev.mysql.com/doc/refman/8.0/en/time-zone-support.html)、[SQLite 外键启用说明](https://www.sqlite.org/foreignkeys.html)。
