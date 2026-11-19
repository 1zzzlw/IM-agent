-- imAgent 目标系统架构：MySQL 权威数据初始化。
-- 适用于 MySQL 8.0.16+ / InnoDB。先选中目标数据库，再执行本文件。
-- 正式业务表统一使用 imagent_ 前缀，不在表名中加入架构版本。
-- 这是新架构的首次建表脚本，不是旧版升级脚本，也不兼容当前仓储代码。
-- 不创建数据库、不删除旧表、不插入角色/消息/模型密钥；DDL 不保证整文件事务回滚。
-- 仅在这些目标表尚不存在时执行。后续结构变更应另写迁移，不能靠重复执行初始化升级。
-- 新架构统一北京时间：每个应用连接都须 SET time_zone = '+08:00'。
-- DATETIME(6) 本身不携带时区；API 必须序列化成带 +08:00 的时间。
SET NAMES utf8mb4 COLLATE utf8mb4_bin;
SET time_zone = '+08:00';

-- 一、身份归属与各系统快照。user_id 来自现有 IM，不再创建另一套登录账号。
CREATE TABLE imagent_user_space (
  user_id VARCHAR(64) NOT NULL COMMENT '可信 IM 用户标识',
  settings_json JSON NOT NULL COMMENT '通知和展示偏好，不保存角色人格或密钥',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='用户隔离边界';

CREATE TABLE imagent_actor (
  actor_id CHAR(36) NOT NULL COMMENT '人物稳定 ID；同名不代表同一人物',
  user_id VARCHAR(64) NOT NULL,
  kind VARCHAR(16) NOT NULL COMMENT 'user / character / virtual',
  display_name VARCHAR(100) NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (actor_id),
  UNIQUE KEY uq_actor_scope (user_id, actor_id),
  CONSTRAINT fk_actor_user FOREIGN KEY (user_id) REFERENCES imagent_user_space (user_id),
  CONSTRAINT ck_actor_kind CHECK (kind IN ('user','character','virtual'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='用户投影、数字角色及已知虚拟人物的基本标识';

CREATE TABLE imagent_character (
  character_id CHAR(36) NOT NULL COMMENT '与 kind=character 的 actor_id 相同，类型由创建服务校验',
  user_id VARCHAR(64) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'active',
  state_version BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '跨系统状态提交的 CAS 版本',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (character_id),
  UNIQUE KEY uq_character_scope (user_id, character_id),
  CONSTRAINT fk_character_actor FOREIGN KEY (user_id, character_id) REFERENCES imagent_actor (user_id, actor_id),
  CONSTRAINT ck_character_status CHECK (status IN ('active','archived'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='数字角色及统一提交版本';

CREATE TABLE imagent_identity (
  character_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  background_json JSON NOT NULL COMMENT '角色身份背景；设定与实际经历区分',
  personality_json JSON NOT NULL COMMENT '稳定性格及人格调节参数',
  values_json JSON NOT NULL COMMENT '价值取向及稳定边界',
  preferences_json JSON NOT NULL COMMENT '稳定偏好',
  expression_json JSON NOT NULL COMMENT '表达习惯',
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (character_id),
  CONSTRAINT fk_identity_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='人格与身份系统；不保存当前情绪和活动';

CREATE TABLE imagent_character_state (
  character_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  energy DOUBLE NOT NULL DEFAULT 0.7,
  busyness DOUBLE NOT NULL DEFAULT 0.1,
  activity VARCHAR(200) NOT NULL,
  attention_focus VARCHAR(200) NOT NULL,
  environment_json JSON NOT NULL COMMENT '人物实际处境及其来源，非用户自身处境',
  current_intent VARCHAR(500) NOT NULL,
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (character_id),
  CONSTRAINT fk_state_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT ck_state_energy CHECK (energy BETWEEN 0 AND 1),
  CONSTRAINT ck_state_busyness CHECK (busyness BETWEEN 0 AND 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='人物状态系统当前快照；attention 是本轮评价结果，另存 trace';

CREATE TABLE imagent_emotion_state (
  character_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  joy DOUBLE NOT NULL DEFAULT 0.1,
  sadness DOUBLE NOT NULL DEFAULT 0.1,
  anger DOUBLE NOT NULL DEFAULT 0.1,
  fear DOUBLE NOT NULL DEFAULT 0.1,
  trust DOUBLE NOT NULL DEFAULT 0.1 COMMENT '即时信任感，不等于关系表的长期信任',
  curiosity DOUBLE NOT NULL DEFAULT 0.1,
  baseline_json JSON NOT NULL COMMENT '各维基线；计算规则由情感系统管理',
  updated_at DATETIME(6) NOT NULL COMMENT '恢复计算基准，查询不反复覆盖它',
  PRIMARY KEY (character_id),
  CONSTRAINT fk_emotion_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT ck_emotion_range CHECK (
    joy BETWEEN 0 AND 1 AND sadness BETWEEN 0 AND 1 AND anger BETWEEN 0 AND 1
    AND fear BETWEEN 0 AND 1 AND trust BETWEEN 0 AND 1 AND curiosity BETWEEN 0 AND 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='情感系统快照；触发原因和冲击程度在 trace 中追溯';

-- 二、完整历史、实际获知内容和工作记忆。完整历史不会随遗忘曲线删除。
CREATE TABLE imagent_conversation (
  conversation_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  title VARCHAR(200) NOT NULL DEFAULT '',
  is_archived TINYINT NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (conversation_id),
  UNIQUE KEY uq_conversation_scope (user_id, character_id, conversation_id),
  KEY idx_conversation_character (user_id, character_id, created_at),
  CONSTRAINT fk_conversation_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT ck_conversation_archive CHECK (is_archived IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='同一人物可有多个会话；会话不同不隔断人物长期记忆';

CREATE TABLE imagent_message (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '历史分页和短期窗口的稳定顺序号',
  message_id CHAR(36) NOT NULL COMMENT '消息稳定业务 ID，重试复用',
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  conversation_id CHAR(36) NOT NULL,
  sender_actor_id CHAR(36) NOT NULL,
  role VARCHAR(16) NOT NULL COMMENT 'user / assistant',
  content LONGTEXT NOT NULL COMMENT '实际发言原文；不根据情绪、强度或反思改写',
  parts_json JSON NOT NULL COMMENT '文字/媒体引用的扩展内容块，不保存媒体二进制',
  reply_to_message_id CHAR(36) NULL,
  payload_hash CHAR(64) NOT NULL COMMENT '相同消息 ID 重试时核对内容',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  UNIQUE KEY uq_message_id (message_id),
  UNIQUE KEY uq_message_scope (user_id, character_id, conversation_id, message_id),
  KEY idx_message_window (user_id, character_id, conversation_id, id),
  CONSTRAINT fk_message_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_message_sender FOREIGN KEY (user_id, sender_actor_id) REFERENCES imagent_actor (user_id, actor_id),
  CONSTRAINT fk_message_reply FOREIGN KEY (user_id, character_id, conversation_id, reply_to_message_id) REFERENCES imagent_message (user_id, character_id, conversation_id, message_id),
  CONSTRAINT ck_message_role CHECK (role IN ('user','assistant')),
  CONSTRAINT ck_message_content CHECK (CHAR_LENGTH(content) > 0),
  CONSTRAINT ck_message_parts CHECK (JSON_TYPE(parts_json) = 'ARRAY'),
  CONSTRAINT ck_message_not_self CHECK (reply_to_message_id IS NULL OR reply_to_message_id <> message_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='MySQL 完整聊天历史；没有内部推理或伪造的等待占位';

CREATE TABLE imagent_stimulus_event (
  event_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  conversation_id CHAR(36) NULL,
  message_id CHAR(36) NULL COMMENT '消息刺激引用原文，避免再复制完整正文',
  kind VARCHAR(32) NOT NULL COMMENT 'message / environment / due / recalled / action_result',
  origin VARCHAR(32) NOT NULL COMMENT 'user / system / virtual_event / admin',
  event_key VARCHAR(160) NOT NULL COMMENT '同一刺激的幂等键',
  payload_json JSON NOT NULL COMMENT '实际收到的事件数据；虚拟事件不能冒充用户现实经历',
  occurred_at DATETIME(6) NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (event_id),
  UNIQUE KEY uq_event_scope (user_id, character_id, event_id),
  UNIQUE KEY uq_event_key (user_id, character_id, event_key),
  CONSTRAINT fk_event_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_event_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_event_message FOREIGN KEY (user_id, character_id, conversation_id, message_id) REFERENCES imagent_message (user_id, character_id, conversation_id, message_id),
  CONSTRAINT ck_event_kind CHECK (kind IN ('message','environment','due','recalled','action_result')),
  CONSTRAINT ck_event_origin CHECK (origin IN ('user','system','virtual_event','admin')),
  CONSTRAINT ck_event_message_scope CHECK ((message_id IS NULL OR conversation_id IS NOT NULL) AND (kind <> 'message' OR message_id IS NOT NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='可驱动各系统的事件；事件存在不等于角色已获知';

CREATE TABLE imagent_observation (
  observation_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  event_id CHAR(36) NOT NULL,
  method VARCHAR(24) NOT NULL COMMENT 'direct / reported / initial_seed',
  perceived_json JSON NOT NULL COMMENT '角色实际获知的范围；不包含未读正文和他人私密状态',
  obtained_at DATETIME(6) NOT NULL,
  memory_processed_at DATETIME(6) NULL COMMENT '本批即使没有形成新记忆也标记已整理',
  PRIMARY KEY (observation_id),
  UNIQUE KEY uq_observation_scope (user_id, character_id, observation_id),
  UNIQUE KEY uq_observation_event (user_id, character_id, event_id),
  KEY idx_observation_pending (user_id, character_id, memory_processed_at, obtained_at),
  CONSTRAINT fk_observation_event FOREIGN KEY (user_id, character_id, event_id) REFERENCES imagent_stimulus_event (user_id, character_id, event_id),
  CONSTRAINT ck_observation_method CHECK (method IN ('direct','reported','initial_seed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='原始消息与角色知识之间的获知边界';

CREATE TABLE imagent_working_memory (
  conversation_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  topics_json JSON NOT NULL COMMENT '当前话题及其来源消息 ID',
  open_items_json JSON NOT NULL COMMENT '未完问题、待澄清内容；承诺本体在 goal 表',
  through_message_id CHAR(36) NULL COMMENT '此视图已覆盖到哪条消息',
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (conversation_id),
  CONSTRAINT fk_working_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_working_message FOREIGN KEY (user_id, character_id, conversation_id, through_message_id) REFERENCES imagent_message (user_id, character_id, conversation_id, message_id),
  CONSTRAINT ck_working_topics CHECK (JSON_TYPE(topics_json) = 'ARRAY'),
  CONSTRAINT ck_working_items CHECK (JSON_TYPE(open_items_json) = 'ARRAY')
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='工作记忆的持久检查点；最近 N 条原话仍直接从 message 取';

-- 三、长期记忆。GA 的类型与证据、A-Mem 的语义关联、独立的衰减强化状态。
CREATE TABLE imagent_memory (
  node_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  conversation_id CHAR(36) NULL COMMENT '初始设定和生活记忆可以不属于聊天会话',
  type VARCHAR(16) NOT NULL COMMENT 'chat / event / thought',
  description TEXT NOT NULL,
  subject VARCHAR(200) NOT NULL,
  predicate VARCHAR(200) NOT NULL,
  object_text TEXT NOT NULL,
  importance DOUBLE NOT NULL COMMENT '1..10；不等于记忆清晰程度',
  confidence DOUBLE NOT NULL COMMENT '来源和判断可信程度；不随遗忘曲线自动下降',
  epistemic_type VARCHAR(16) NOT NULL COMMENT 'observed / reported / inferred',
  context TEXT NOT NULL COMMENT 'A-Mem 背景描述；不能覆盖原事实',
  keywords_json JSON NOT NULL,
  tags_json JSON NOT NULL,
  category VARCHAR(100) NOT NULL DEFAULT '',
  depth INT UNSIGNED NOT NULL DEFAULT 0 COMMENT '反思层级，由证据关系确定',
  validity VARCHAR(16) NOT NULL DEFAULT 'active' COMMENT '事实有效性，与淡忘分开',
  supersedes_id CHAR(36) NULL COMMENT '明确纠正哪条旧认识；一般事实变化只记录有效时间',
  valid_from DATETIME(6) NULL,
  valid_until DATETIME(6) NULL,
  content_version BIGINT UNSIGNED NOT NULL DEFAULT 1 COMMENT '嵌入文本变化才递增，单纯强化不递增',
  created_at DATETIME(6) NOT NULL,
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (node_id),
  UNIQUE KEY uq_memory_scope (user_id, character_id, node_id),
  KEY idx_memory_lookup (user_id, character_id, type, validity, created_at),
  CONSTRAINT fk_memory_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_memory_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_memory_previous FOREIGN KEY (user_id, character_id, supersedes_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT ck_memory_type CHECK (type IN ('chat','event','thought')),
  CONSTRAINT ck_memory_description CHECK (CHAR_LENGTH(description) > 0),
  CONSTRAINT ck_memory_importance CHECK (importance BETWEEN 1 AND 10),
  CONSTRAINT ck_memory_confidence CHECK (confidence BETWEEN 0 AND 1),
  CONSTRAINT ck_memory_epistemic CHECK (epistemic_type IN ('observed','reported','inferred')),
  CONSTRAINT ck_memory_validity CHECK (validity IN ('active','superseded')),
  CONSTRAINT ck_memory_arrays CHECK (JSON_TYPE(keywords_json) = 'ARRAY' AND JSON_TYPE(tags_json) = 'ARRAY'),
  CONSTRAINT ck_memory_time CHECK (valid_from IS NULL OR valid_until IS NULL OR valid_until > valid_from),
  CONSTRAINT ck_memory_version CHECK (content_version >= 1),
  CONSTRAINT ck_memory_not_self CHECK (supersedes_id IS NULL OR supersedes_id <> node_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='长期记忆主数据；不存本轮 attention / emotional_impact';

CREATE TABLE imagent_memory_source (
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  memory_id CHAR(36) NOT NULL,
  observation_id CHAR(36) NOT NULL,
  PRIMARY KEY (user_id, character_id, memory_id, observation_id),
  KEY idx_source_observation (user_id, character_id, observation_id),
  CONSTRAINT fk_source_memory FOREIGN KEY (user_id, character_id, memory_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT fk_source_observation FOREIGN KEY (user_id, character_id, observation_id) REFERENCES imagent_observation (user_id, character_id, observation_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='记忆经观察追溯事件和原始消息';

CREATE TABLE imagent_memory_evidence (
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  thought_id CHAR(36) NOT NULL,
  evidence_id CHAR(36) NOT NULL,
  PRIMARY KEY (user_id, character_id, thought_id, evidence_id),
  KEY idx_evidence_reverse (user_id, character_id, evidence_id),
  CONSTRAINT fk_evidence_thought FOREIGN KEY (user_id, character_id, thought_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT fk_evidence_memory FOREIGN KEY (user_id, character_id, evidence_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT ck_evidence_not_self CHECK (thought_id <> evidence_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='有方向的认识依据；thought 类型、至少两条证据及无环性由领域服务校验';

CREATE TABLE imagent_memory_link (
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  left_id CHAR(36) NOT NULL,
  right_id CHAR(36) NOT NULL,
  PRIMARY KEY (user_id, character_id, left_id, right_id),
  KEY idx_link_reverse (user_id, character_id, right_id),
  CONSTRAINT fk_link_left FOREIGN KEY (user_id, character_id, left_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT fk_link_right FOREIGN KEY (user_id, character_id, right_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT ck_link_order CHECK (left_id < right_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='无方向的语义关联；按稳定 ID 排序只保存一次，不代表因果或证据';

CREATE TABLE imagent_memory_retention (
  memory_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  initial_strength DOUBLE NOT NULL,
  strength_after_recall DOUBLE NOT NULL,
  stability_days DOUBLE NOT NULL,
  anchor_at DATETIME(6) NOT NULL,
  recall_count BIGINT UNSIGNED NOT NULL DEFAULT 0,
  last_recalled_at DATETIME(6) NULL,
  algorithm_version VARCHAR(32) NOT NULL DEFAULT 'ebbinghaus-v1',
  PRIMARY KEY (memory_id),
  CONSTRAINT fk_retention_memory FOREIGN KEY (user_id, character_id, memory_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT ck_retention_strength CHECK (initial_strength BETWEEN 0 AND 1 AND strength_after_recall BETWEEN 0 AND 1),
  CONSTRAINT ck_retention_stability CHECK (stability_days > 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='可插拔衰减强化引擎状态；清晰程度读取时计算，不整库定时重写';

CREATE TABLE imagent_memory_processing (
  memory_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  association_version BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '已完成关联维护的内容版本',
  reflected_version BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '已参与反思的内容版本',
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (memory_id),
  CONSTRAINT fk_processing_memory FOREIGN KEY (user_id, character_id, memory_id) REFERENCES imagent_memory (user_id, character_id, node_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='整理进度；某台机器的索引同步进度不混入这里';

-- 四、人物关系、目标与行动。认知系统生成建议，目标系统各自校验后接受。
CREATE TABLE imagent_relationship (
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL COMMENT '角色看待对方的关系方向',
  target_actor_id CHAR(36) NOT NULL,
  label VARCHAR(100) NOT NULL,
  familiarity DOUBLE NOT NULL DEFAULT 0,
  trust_level DOUBLE NOT NULL DEFAULT 0,
  closeness DOUBLE NOT NULL DEFAULT 0,
  boundaries_json JSON NOT NULL COMMENT '交往边界及沟通偏好',
  understanding_json JSON NOT NULL COMMENT '有来源的对他人认识，保留事实/推测区别',
  source_thought_id CHAR(36) NULL COMMENT '最近一次更新的认识依据；完整历史在 trace 中',
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (user_id, character_id, target_actor_id),
  CONSTRAINT fk_relation_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_relation_target FOREIGN KEY (user_id, target_actor_id) REFERENCES imagent_actor (user_id, actor_id),
  CONSTRAINT fk_relation_thought FOREIGN KEY (user_id, character_id, source_thought_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT ck_relation_range CHECK (familiarity BETWEEN 0 AND 1 AND trust_level BETWEEN 0 AND 1 AND closeness BETWEEN 0 AND 1),
  CONSTRAINT ck_relation_not_self CHECK (character_id <> target_actor_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='长期关系；双方关系不自动对称，离线时长不自动扣信任';

CREATE TABLE imagent_goal (
  goal_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  kind VARCHAR(24) NOT NULL COMMENT 'goal / commitment / unfinished',
  description TEXT NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'proposed',
  priority DOUBLE NOT NULL DEFAULT 0.5,
  mutually_agreed TINYINT NOT NULL DEFAULT 0 COMMENT '共同约定须由实际双方确认，不能由模型自行宣布',
  due_at DATETIME(6) NULL,
  source_event_id CHAR(36) NULL,
  source_thought_id CHAR(36) NULL,
  version BIGINT UNSIGNED NOT NULL DEFAULT 0,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (goal_id),
  UNIQUE KEY uq_goal_scope (user_id, character_id, goal_id),
  KEY idx_goal_due (user_id, character_id, status, due_at),
  CONSTRAINT fk_goal_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_goal_event FOREIGN KEY (user_id, character_id, source_event_id) REFERENCES imagent_stimulus_event (user_id, character_id, event_id),
  CONSTRAINT fk_goal_thought FOREIGN KEY (user_id, character_id, source_thought_id) REFERENCES imagent_memory (user_id, character_id, node_id),
  CONSTRAINT ck_goal_kind CHECK (kind IN ('goal','commitment','unfinished')),
  CONSTRAINT ck_goal_status CHECK (status IN ('proposed','active','paused','completed','cancelled')),
  CONSTRAINT ck_goal_priority CHECK (priority BETWEEN 0 AND 1),
  CONSTRAINT ck_goal_agreement CHECK (mutually_agreed IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='目标与行动系统的业务事项，非进程任务队列';

CREATE TABLE imagent_scheduled_action (
  action_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  conversation_id CHAR(36) NULL,
  goal_id CHAR(36) NULL,
  kind VARCHAR(24) NOT NULL COMMENT 'reminder / contact / activity',
  due_at DATETIME(6) NOT NULL,
  status VARCHAR(16) NOT NULL DEFAULT 'scheduled',
  preconditions_json JSON NOT NULL COMMENT '执行前重查关系边界、双方确认、当前状态及事项有效性',
  result_json JSON NOT NULL COMMENT '实际执行结果引用，未执行不填虚构结果',
  action_key VARCHAR(160) NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (action_id),
  UNIQUE KEY uq_action_scope (user_id, character_id, action_id),
  UNIQUE KEY uq_action_key (user_id, character_id, action_key),
  KEY idx_action_due (status, due_at),
  CONSTRAINT fk_action_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_action_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_action_goal FOREIGN KEY (user_id, character_id, goal_id) REFERENCES imagent_goal (user_id, character_id, goal_id),
  CONSTRAINT ck_action_kind CHECK (kind IN ('reminder','contact','activity')),
  CONSTRAINT ck_action_status CHECK (status IN ('scheduled','running','completed','cancelled','failed'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='未来要做的业务动作；到期不等于已经发生';

-- 五、编排与可靠提交。任务、阶段日志、客户端投递记录均不是新的业务系统。
CREATE TABLE imagent_runtime_task (
  task_id CHAR(36) NOT NULL,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  conversation_id CHAR(36) NULL,
  trigger_event_id CHAR(36) NULL,
  action_id CHAR(36) NULL,
  kind VARCHAR(32) NOT NULL COMMENT 'dialogue / memory_formation / memory_association / reflection / index_sync / event / action',
  task_key VARCHAR(160) NOT NULL,
  request_hash CHAR(64) NOT NULL,
  payload_json JSON NOT NULL COMMENT '输入引用和版本，不含模型密钥',
  result_json JSON NOT NULL COMMENT '实际输出和提交结果引用',
  status VARCHAR(16) NOT NULL DEFAULT 'queued',
  base_state_version BIGINT UNSIGNED NULL,
  generation BIGINT UNSIGNED NOT NULL DEFAULT 0 COMMENT '会话新消息使旧回复代次失效，不冒充远端已取消',
  run_after DATETIME(6) NOT NULL,
  lease_owner VARCHAR(100) NULL,
  lease_until DATETIME(6) NULL,
  attempts INT UNSIGNED NOT NULL DEFAULT 0,
  error_code VARCHAR(64) NULL,
  error_message TEXT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  finished_at DATETIME(6) NULL,
  PRIMARY KEY (task_id),
  UNIQUE KEY uq_task_scope (user_id, character_id, task_id),
  UNIQUE KEY uq_task_key (user_id, character_id, kind, task_key),
  KEY idx_task_claim (status, run_after, lease_until),
  CONSTRAINT fk_task_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_task_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_task_event FOREIGN KEY (user_id, character_id, trigger_event_id) REFERENCES imagent_stimulus_event (user_id, character_id, event_id),
  CONSTRAINT fk_task_action FOREIGN KEY (user_id, character_id, action_id) REFERENCES imagent_scheduled_action (user_id, character_id, action_id),
  CONSTRAINT ck_task_kind CHECK (kind IN ('dialogue','memory_formation','memory_association','reflection','index_sync','event','action')),
  CONSTRAINT ck_task_status CHECK (status IN ('queued','running','succeeded','partial','failed','cancelled'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='可恢复运行任务；不以 SQLite 队列承担唯一投递责任';

CREATE TABLE imagent_runtime_trace (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  task_id CHAR(36) NULL,
  event_id CHAR(36) NULL,
  stage VARCHAR(64) NOT NULL,
  summary VARCHAR(500) NOT NULL,
  before_version BIGINT UNSIGNED NULL,
  after_version BIGINT UNSIGNED NULL,
  payload_json JSON NOT NULL COMMENT '注意力/情感评价、模型可见输出、字段前后值及来源 ID；不保存隐藏思维链或密钥',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (id),
  KEY idx_trace_character (user_id, character_id, id),
  KEY idx_trace_task (user_id, character_id, task_id, id),
  CONSTRAINT fk_trace_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_trace_task FOREIGN KEY (user_id, character_id, task_id) REFERENCES imagent_runtime_task (user_id, character_id, task_id),
  CONSTRAINT fk_trace_event FOREIGN KEY (user_id, character_id, event_id) REFERENCES imagent_stimulus_event (user_id, character_id, event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='记忆实验室和系统变化观察的数据来源';

CREATE TABLE imagent_outbox (
  id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT COMMENT '持久投递游标，查询必须同时限定 user_id',
  user_id VARCHAR(64) NOT NULL,
  character_id CHAR(36) NOT NULL,
  conversation_id CHAR(36) NULL,
  message_id CHAR(36) NULL,
  event_type VARCHAR(64) NOT NULL,
  dedupe_key VARCHAR(160) NOT NULL,
  payload_json JSON NOT NULL COMMENT '经过权限裁剪的对外内容，不直接复制内部 trace',
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  dispatched_at DATETIME(6) NULL,
  PRIMARY KEY (id),
  UNIQUE KEY uq_outbox_dedupe (user_id, character_id, dedupe_key),
  KEY idx_outbox_user_cursor (user_id, id),
  KEY idx_outbox_pending (dispatched_at, id),
  CONSTRAINT fk_outbox_character FOREIGN KEY (user_id, character_id) REFERENCES imagent_character (user_id, character_id),
  CONSTRAINT fk_outbox_conversation FOREIGN KEY (user_id, character_id, conversation_id) REFERENCES imagent_conversation (user_id, character_id, conversation_id),
  CONSTRAINT fk_outbox_message FOREIGN KEY (user_id, character_id, conversation_id, message_id) REFERENCES imagent_message (user_id, character_id, conversation_id, message_id),
  CONSTRAINT ck_outbox_message_scope CHECK (message_id IS NULL OR conversation_id IS NOT NULL)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_bin COMMENT='消息/状态提交与 SSE 或 IM 投递之间的事务发件箱';

-- 本脚本只定义目标表。下列规则由后续领域服务/事务实现，不能由外键替代：
-- 1. actor.kind 与角色身份、消息发送者 role 的对应校验。
-- 2. thought 的证据数量、类型、无环和失效传播；所有模型引用必须来自允许集合。
-- 3. 同一刺激的影响只提交一次；获准字段白名单、state_version CAS 与租约校验。
-- 4. 用户原话不等于客观事实；邀请不等于已确认约定，执行计划不等于实际经历。
-- 5. 强化采用本轮有效且真正使用的记忆，不能在候选检索时批量强化。
-- 6. 记忆及 index_sync 任务同事务提交，Chroma 成功后再登记本机索引版本。
-- 7. 消息及 outbox 同事务提交；投递幂等，记忆整理失败不回滚已发布回复。
