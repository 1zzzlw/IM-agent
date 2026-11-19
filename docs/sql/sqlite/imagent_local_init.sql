-- imAgent 可选的本地派生缓存；不是完整聊天或人物状态的权威数据库。
-- 建议位置 resources/storage/runtime/imagent-cache.sqlite3。
-- MySQL 不可用时不得据此继续提交角色状态或假装消息已持久化。
-- 不允许以本地缓存覆盖主库；没有跨库事务，缓存可整库重建。
-- SQLite 3.38+，使用内置 JSON 函数；应用每个连接也设置 busy_timeout。
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA journal_mode = WAL;

BEGIN IMMEDIATE;

CREATE TABLE IF NOT EXISTS imagent_local_cache (
    user_id TEXT NOT NULL CHECK (length(user_id) > 0),
    character_id TEXT NOT NULL CHECK (length(character_id) > 0),
    cache_kind TEXT NOT NULL CHECK (cache_kind IN ('recent_window','working_memory','recall_view')),
    cache_key TEXT NOT NULL CHECK (length(cache_key) > 0),
    -- 键中包含会话/查询等稳定标识；跨库 ID 不建立假的本地外键。
    conversation_id TEXT,
    source_version INTEGER NOT NULL CHECK (source_version >= 0),
    message_watermark INTEGER NOT NULL DEFAULT 0 CHECK (message_watermark >= 0),
    payload_json TEXT NOT NULL CHECK (json_valid(payload_json)),
    created_at TEXT NOT NULL
        DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now', '+8 hours') || '+08:00'),
    expires_at TEXT NOT NULL,
    PRIMARY KEY (user_id, character_id, cache_kind, cache_key),
    CHECK (julianday(created_at) IS NOT NULL AND julianday(expires_at) IS NOT NULL
           AND julianday(expires_at) > julianday(created_at))
);
CREATE INDEX IF NOT EXISTS idx_local_cache_expiry ON imagent_local_cache(expires_at);

CREATE TABLE IF NOT EXISTS imagent_local_vector_entry (
    user_id TEXT NOT NULL CHECK (length(user_id) > 0),
    character_id TEXT NOT NULL CHECK (length(character_id) > 0),
    namespace TEXT NOT NULL CHECK (length(namespace) > 0),
    -- namespace 区分模型/维度/部署实例；指纹不得包含 API Key。
    embedding_fingerprint TEXT NOT NULL CHECK (length(embedding_fingerprint) > 0),
    dimensions INTEGER NOT NULL CHECK (dimensions > 0),
    memory_id TEXT NOT NULL CHECK (length(memory_id) > 0),
    indexed_version INTEGER NOT NULL CHECK (indexed_version >= 1),
    indexed_at TEXT NOT NULL
        DEFAULT (strftime('%Y-%m-%dT%H:%M:%f', 'now', '+8 hours') || '+08:00'),
    PRIMARY KEY (user_id, character_id, namespace, memory_id)
);

COMMIT;

-- local_vector_entry 只登记 Chroma 成功写入的版本，不存向量或长期记忆正文。
-- 丢失本地库时可从 MySQL + Chroma 元数据恢复；检索仍需回主库验证内容版本。
-- 用户/角色/会话/记忆 ID 必须由适配器向 MySQL 校验，本文件不复制主库身份表。
-- 所有本地时间写入带 +08:00 的 ISO 文本；主库更新时间变化或 TTL 到期即失效。
