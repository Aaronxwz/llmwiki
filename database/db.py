# -*- coding: utf-8 -*-
"""
SQLite 数据库连接管理模块
提供数据库初始化、连接获取和关闭功能
"""
import sqlite3
import os
from flask import g, current_app


def get_db():
    """获取当前请求上下文的数据库连接"""
    if "db" not in g:
        g.db = sqlite3.connect(
            current_app.config["DATABASE_PATH"],
            detect_types=sqlite3.PARSE_DECLTYPES
        )
        g.db.row_factory = sqlite3.Row
    return g.db


def close_db(e=None):
    """关闭数据库连接"""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    """初始化数据库，创建所有表"""
    db_path = app.config["DATABASE_PATH"]
    # 确保目录存在
    os.makedirs(os.path.dirname(db_path) if os.path.dirname(db_path) else ".", exist_ok=True)

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # ========== 1. 知识库表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS knowledge (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            source_type TEXT NOT NULL DEFAULT 'manual',
            file_path TEXT,
            chunk_index INTEGER DEFAULT 0,
            total_chunks INTEGER DEFAULT 1,
            embedding BLOB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 为知识库表创建全文搜索索引（用于关键词辅助检索）
    cursor.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
            title, content,
            content='knowledge',
            content_rowid='id'
        )
    """)

    # 触发器：自动同步全文搜索索引
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge BEGIN
            INSERT INTO knowledge_fts(rowid, title, content)
            VALUES (new.id, new.title, new.content);
        END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge BEGIN
            INSERT INTO knowledge_fts(knowledge_fts, rowid, title, content)
            VALUES ('delete', old.id, old.title, old.content);
        END
    """)
    cursor.execute("""
        CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE ON knowledge BEGIN
            INSERT INTO knowledge_fts(knowledge_fts, rowid, title, content)
            VALUES ('delete', old.id, old.title, old.content);
            INSERT INTO knowledge_fts(rowid, title, content)
            VALUES (new.id, new.title, new.content);
        END
    """)

    # ========== 2. 问答历史记录表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS chat_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            question TEXT NOT NULL,
            answer TEXT NOT NULL,
            reasoning TEXT,
            retrieved_chunks TEXT,
            model_name TEXT,
            tokens_used INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 为会话创建索引，加速历史记录查询
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_history_session ON chat_history(session_id)
    """)

    # ========== 3. 文章表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS articles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            topic TEXT NOT NULL,
            outline TEXT NOT NULL,
            content TEXT NOT NULL,
            retrieved_chunks TEXT,
            model_name TEXT,
            status TEXT DEFAULT 'draft',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ========== 4. 系统配置表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sys_config (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            llm_base_url TEXT NOT NULL,
            llm_api_key TEXT NOT NULL,
            llm_model TEXT NOT NULL,
            emb_base_url TEXT NOT NULL,
            emb_api_key TEXT NOT NULL,
            emb_model TEXT NOT NULL,
            chunk_size INTEGER DEFAULT 500,
            chunk_overlap INTEGER DEFAULT 50,
            top_k INTEGER DEFAULT 5,
            similarity_threshold REAL DEFAULT 0.7,
            system_prompt TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 插入默认配置（如果表为空）
    cursor.execute("SELECT COUNT(*) FROM sys_config")
    if cursor.fetchone()[0] == 0:
        from config import (
            DEFAULT_LLM_BASE_URL, DEFAULT_LLM_API_KEY, DEFAULT_LLM_MODEL,
            DEFAULT_EMB_BASE_URL, DEFAULT_EMB_API_KEY, DEFAULT_EMB_MODEL,
            DEFAULT_CHUNK_SIZE, DEFAULT_CHUNK_OVERLAP, DEFAULT_TOP_K,
            DEFAULT_SIMILARITY_THRESHOLD, SYSTEM_PROMPT_TEMPLATE
        )
        cursor.execute("""
            INSERT INTO sys_config (
                id, llm_base_url, llm_api_key, llm_model,
                emb_base_url, emb_api_key, emb_model,
                chunk_size, chunk_overlap, top_k, similarity_threshold, system_prompt
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            1, DEFAULT_LLM_BASE_URL, DEFAULT_LLM_API_KEY, DEFAULT_LLM_MODEL,
            DEFAULT_EMB_BASE_URL, DEFAULT_EMB_API_KEY, DEFAULT_EMB_MODEL,
            DEFAULT_CHUNK_SIZE, DEFAULT_CHUNK_OVERLAP, DEFAULT_TOP_K,
            DEFAULT_SIMILARITY_THRESHOLD, SYSTEM_PROMPT_TEMPLATE
        ))

    # ========== 5. 用户表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user' CHECK(role IN ('admin', 'user')),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ========== 6. 分组表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # ========== 7. 用户-分组关联表 ==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_groups (
            user_id INTEGER NOT NULL,
            group_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, group_id),
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (group_id) REFERENCES groups(id) ON DELETE CASCADE
        )
    """)

    # ========== 8. 大模型配置表（支持多模型管理）==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS llm_models (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            base_url TEXT NOT NULL,
            api_key TEXT NOT NULL,
            model TEXT NOT NULL,
            extra_params TEXT,
            is_active INTEGER DEFAULT 1,
            is_default INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 兼容旧数据：添加 extra_params 列
    try:
        cursor.execute("ALTER TABLE llm_models ADD COLUMN extra_params TEXT")
    except sqlite3.OperationalError:
        pass

    # 初始化：如果 llm_models 为空，将 sys_config 中的 LLM 配置迁移为默认模型
    cursor.execute("SELECT COUNT(*) FROM llm_models")
    if cursor.fetchone()[0] == 0:
        cursor.execute("SELECT llm_base_url, llm_api_key, llm_model FROM sys_config WHERE id = 1")
        row = cursor.fetchone()
        if row and row["llm_base_url"] and row["llm_model"]:
            cursor.execute("""
                INSERT INTO llm_models (name, base_url, api_key, model, is_active, is_default)
                VALUES (?, ?, ?, ?, 1, 1)
            """, ("默认模型", row["llm_base_url"], row["llm_api_key"], row["llm_model"]))
            print("[DB] 已迁移 sys_config 中的 LLM 配置为默认模型")

    # ========== 9. 知识库管理表（支持多知识库）==========
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS knowledge_bases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            description TEXT,
            owner_id INTEGER NOT NULL,
            share_type INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS knowledge_base_shares (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kb_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (kb_id, user_id),
            FOREIGN KEY (kb_id) REFERENCES knowledge_bases(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # ========== 现有表结构升级（兼容旧数据）==========
    # knowledge 表添加 group_id 和 is_shared
    try:
        cursor.execute("ALTER TABLE knowledge ADD COLUMN group_id INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass  # 列已存在
    try:
        cursor.execute("ALTER TABLE knowledge ADD COLUMN is_shared INTEGER DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE knowledge ADD COLUMN created_by INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass
    # knowledge 表添加 kb_id（知识库外键）
    try:
        cursor.execute("ALTER TABLE knowledge ADD COLUMN kb_id INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass

    # chat_history 表添加 user_id
    try:
        cursor.execute("ALTER TABLE chat_history ADD COLUMN user_id INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass

    # articles 表添加 user_id 和 group_id
    try:
        cursor.execute("ALTER TABLE articles ADD COLUMN user_id INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass
    try:
        cursor.execute("ALTER TABLE articles ADD COLUMN group_id INTEGER DEFAULT NULL")
    except sqlite3.OperationalError:
        pass

    # 创建默认管理员账户（如果用户表为空）
    cursor.execute("SELECT COUNT(*) FROM users")
    if cursor.fetchone()[0] == 0:
        from werkzeug.security import generate_password_hash
        cursor.execute("""
            INSERT INTO users (username, password_hash, role)
            VALUES (?, ?, ?)
        """, ("admin", generate_password_hash("admin123"), "admin"))
        print("[DB] 创建默认管理员账户: admin / admin123")

    conn.commit()
    conn.close()
    print("[DB] 数据库初始化完成，表已创建:", db_path)
