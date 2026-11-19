# Lumina-Agent · 微光

面向仿真人聊天的可复用系统框架。旧业务代码、测试和启动入口已清理，当前只有目录、设计文档和正式创表 SQL，没有可运行服务或可用 SDK。

## 库与服务宿主

计划以一个 Python 发行包提供八个可独立导入的系统，发行名沿用 `lumina-agent`，导入命名空间为 `imagent`。系统通过明确契约接收依赖，宿主选择并组装系统、策略和适配器。具体 API 和包构建后续实现。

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
      local_sqlite/             可选派生缓存适配器
    vector_store/               Chroma 等索引适配器
    llm/                        文字模型和结构化输出适配器
    embedding/                  向量模型适配器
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

各系统内部按职责保留 domain、application，以及必要的 engines、prompting 子目录。当前叶子目录只放 `.gitkeep`，没有类、接口实现、契约文件或测试样本。

系统核心不反向依赖 `app/`。导入系统不自动连接数据库、读取 `.env`、调用模型或启动线程。单独使用时由调用者提供仓储、模型、索引或时钟；完整人物流程由应用编排和统一工作单元管理提交。

## 数据归属

完整聊天宿主默认采用：

- **MySQL**：完整聊天、长期记忆正文与关系、人物快照、目标、工作记忆检查点、任务和变化记录。
- **本地 Chroma**：可重建的向量索引。
- **本地 SQLite（可选）**：派生缓存及本机索引版本登记。

正式业务表统一使用 `imagent_` 前缀。23 张表是整个宿主的正式创表方案，独立使用系统不自动建库；选择默认适配器时仍须满足其表依赖。其他宿主可以注入自己的存储实现。已有旧表的升级另写迁移，本次没有连接或修改实际数据库。

## 文档

- [系统架构：八系统职责、依赖方向与执行流程](docs/架构设计.md)
- [插件与跨语言契约：独立导入、策略替换、打包和 Python/TypeScript 对照](docs/插件与跨语言契约.md)
- [MySQL 与本地数据的归属及初始化说明](docs/sql/README.md)
- [MySQL 正式创表文件](docs/sql/mysql/imagent_init.sql)
- [可选本地 SQLite 创表文件](docs/sql/sqlite/imagent_local_init.sql)
- [参考资源说明](resources/README.md)

`.env`、`.env.example`、`pyproject.toml`、`uv.lock`、Git 历史和参考资料保留。依赖清单仍是旧服务配置，尚未配置库构建和按适配器拆分的可选依赖；后续随首批实现一起调整。当前没有服务启动、SDK 安装或业务测试命令。
