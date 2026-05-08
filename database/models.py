# -*- coding: utf-8 -*-
"""
数据模型操作层
封装对三张核心表的所有 CRUD 操作
"""
import json
import pickle
import numpy as np
from .db import get_db


class KnowledgeBaseModel:
    """知识库（多知识库管理）表操作"""

    SHARE_PRIVATE = 0
    SHARE_ALL = 1
    SHARE_SPECIFIC = 2

    @staticmethod
    def insert(name, description=None, owner_id=None, share_type=0):
        db = get_db()
        cursor = db.execute(
            "INSERT INTO knowledge_bases (name, description, owner_id, share_type) VALUES (?, ?, ?, ?)",
            (name, description, owner_id, share_type)
        )
        db.commit()
        return cursor.lastrowid

    @staticmethod
    def update(kb_id, data: dict):
        db = get_db()
        allowed = ["name", "description", "share_type"]
        fields = []
        values = []
        for k, v in data.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return False
        values.append(kb_id)
        sql = f"UPDATE knowledge_bases SET {', '.join(fields)} WHERE id = ?"
        db.execute(sql, values)
        db.commit()
        return True

    @staticmethod
    def delete_by_id(kb_id):
        db = get_db()
        db.execute("DELETE FROM knowledge_bases WHERE id = ?", (kb_id,))
        db.commit()

    @staticmethod
    def get_by_id(kb_id):
        db = get_db()
        row = db.execute(
            """SELECT kb.*, u.username as owner_name
               FROM knowledge_bases kb
               LEFT JOIN users u ON kb.owner_id = u.id
               WHERE kb.id = ?""",
            (kb_id,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_owner(owner_id):
        db = get_db()
        rows = db.execute(
            """SELECT kb.*, u.username as owner_name
               FROM knowledge_bases kb
               LEFT JOIN users u ON kb.owner_id = u.id
               WHERE kb.owner_id = ? ORDER BY kb.id DESC""",
            (owner_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_all(user_id=None, is_admin=False):
        """获取用户有权限访问的所有知识库"""
        db = get_db()
        if is_admin:
            rows = db.execute(
                """SELECT kb.*, u.username as owner_name
                   FROM knowledge_bases kb
                   LEFT JOIN users u ON kb.owner_id = u.id
                   ORDER BY kb.id DESC"""
            ).fetchall()
        else:
            # 自己的 + 共享给所有用户的 + 共享给指定用户的
            rows = db.execute(
                """SELECT kb.*, u.username as owner_name
                   FROM knowledge_bases kb
                   LEFT JOIN users u ON kb.owner_id = u.id
                   WHERE kb.owner_id = ?
                      OR kb.share_type = 1
                      OR (kb.share_type = 2 AND EXISTS (
                          SELECT 1 FROM knowledge_base_shares kbs
                          WHERE kbs.kb_id = kb.id AND kbs.user_id = ?
                      ))
                   ORDER BY kb.id DESC""",
                (user_id, user_id)
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_accessible_kb_ids(user_id=None, is_admin=False):
        """获取用户可访问的知识库ID列表"""
        db = get_db()
        if is_admin:
            rows = db.execute("SELECT id FROM knowledge_bases").fetchall()
        else:
            rows = db.execute(
                """SELECT id FROM knowledge_bases
                   WHERE owner_id = ?
                      OR share_type = 1
                      OR (share_type = 2 AND id IN (
                          SELECT kb_id FROM knowledge_base_shares WHERE user_id = ?
                      ))""",
                (user_id, user_id)
            ).fetchall()
        return [r["id"] for r in rows]

    @staticmethod
    def can_access(kb_id, user_id, is_admin=False):
        """检查用户是否有权限访问知识库"""
        if is_admin:
            return True
        db = get_db()
        row = db.execute(
            """SELECT 1 FROM knowledge_bases
               WHERE id = ? AND (owner_id = ?
                  OR share_type = 1
                  OR (share_type = 2 AND EXISTS (
                      SELECT 1 FROM knowledge_base_shares WHERE kb_id = ? AND user_id = ?
                  )))""",
            (kb_id, user_id, kb_id, user_id)
        ).fetchone()
        return row is not None

    @staticmethod
    def is_owner(kb_id, user_id):
        db = get_db()
        row = db.execute(
            "SELECT 1 FROM knowledge_bases WHERE id = ? AND owner_id = ?",
            (kb_id, user_id)
        ).fetchone()
        return row is not None

    @staticmethod
    def set_share_type(kb_id, share_type):
        db = get_db()
        db.execute(
            "UPDATE knowledge_bases SET share_type = ? WHERE id = ?",
            (share_type, kb_id)
        )
        db.commit()
        # 如果改成非指定共享，清除指定共享记录
        if share_type != KnowledgeBaseModel.SHARE_SPECIFIC:
            db.execute("DELETE FROM knowledge_base_shares WHERE kb_id = ?", (kb_id,))
            db.commit()

    @staticmethod
    def add_share(kb_id, user_id):
        db = get_db()
        db.execute(
            "INSERT OR IGNORE INTO knowledge_base_shares (kb_id, user_id) VALUES (?, ?)",
            (kb_id, user_id)
        )
        db.commit()

    @staticmethod
    def remove_share(kb_id, user_id):
        db = get_db()
        db.execute(
            "DELETE FROM knowledge_base_shares WHERE kb_id = ? AND user_id = ?",
            (kb_id, user_id)
        )
        db.commit()

    @staticmethod
    def get_shared_users(kb_id):
        db = get_db()
        rows = db.execute(
            """SELECT u.id, u.username, u.role
               FROM knowledge_base_shares kbs
               INNER JOIN users u ON kbs.user_id = u.id
               WHERE kbs.kb_id = ? ORDER BY u.username""",
            (kb_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_count_by_owner(owner_id):
        db = get_db()
        row = db.execute(
            "SELECT COUNT(*) as cnt FROM knowledge_bases WHERE owner_id = ?",
            (owner_id,)
        ).fetchone()
        return row["cnt"] if row else 0


class KnowledgeModel:
    """知识库表操作"""

    @staticmethod
    def insert(title, content, source_type="manual", file_path=None,
               chunk_index=0, total_chunks=1, embedding=None,
               group_id=None, is_shared=0, created_by=None, kb_id=None):
        """插入单条知识"""
        db = get_db()
        emb_blob = pickle.dumps(embedding, protocol=pickle.HIGHEST_PROTOCOL) if embedding is not None else None
        cursor = db.execute(
            """INSERT INTO knowledge (title, content, source_type, file_path, chunk_index, total_chunks, embedding, group_id, is_shared, created_by, kb_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, content, source_type, file_path, chunk_index, total_chunks, emb_blob, group_id, is_shared, created_by, kb_id)
        )
        db.commit()
        return cursor.lastrowid

    @staticmethod
    def delete_by_id(kid):
        db = get_db()
        db.execute("DELETE FROM knowledge WHERE id = ?", (kid,))
        db.commit()

    @staticmethod
    def delete_by_kb_id(kb_id):
        db = get_db()
        db.execute("DELETE FROM knowledge WHERE kb_id = ?", (kb_id,))
        db.commit()

    @staticmethod
    def delete_all():
        db = get_db()
        db.execute("DELETE FROM knowledge")
        db.commit()

    @staticmethod
    def get_all(limit=1000, offset=0, group_ids=None, is_admin=False, search=None,
                filter_group_id=None, kb_ids=None):
        """获取知识库列表，支持按分组过滤、知识库过滤和搜索"""
        db = get_db()
        conditions = []
        params = []

        # 知识库权限过滤（优先）
        if kb_ids is not None:
            if len(kb_ids) > 0:
                placeholders = ",".join(["?"] * len(kb_ids))
                conditions.append(f"kb_id IN ({placeholders})")
                params.extend(kb_ids)
            else:
                # 没有可访问的知识库，返回空
                return []
        else:
            # 兼容旧逻辑：按分组过滤
            if is_admin:
                pass
            elif group_ids:
                placeholders = ",".join(["?"] * len(group_ids))
                conditions.append(f"(group_id IN ({placeholders}) OR is_shared = 1)")
                params.extend(group_ids)
            else:
                conditions.append("is_shared = 1")

        # 按分组筛选
        if filter_group_id is not None:
            conditions.append("group_id = ?")
            params.append(filter_group_id)

        # 搜索关键词
        if search:
            conditions.append("(title LIKE ? OR content LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""

        rows = db.execute(
            f"""SELECT id, title, content, source_type, file_path, chunk_index, total_chunks,
                      group_id, is_shared, created_by, kb_id, created_at
               FROM knowledge {where_clause}
               ORDER BY id DESC LIMIT ? OFFSET ?""",
            (*params, limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_count(group_ids=None, is_admin=False, search=None, filter_group_id=None, kb_ids=None):
        db = get_db()
        conditions = []
        params = []

        if kb_ids is not None:
            if len(kb_ids) > 0:
                placeholders = ",".join(["?"] * len(kb_ids))
                conditions.append(f"kb_id IN ({placeholders})")
                params.extend(kb_ids)
            else:
                return 0
        else:
            if is_admin:
                pass
            elif group_ids:
                placeholders = ",".join(["?"] * len(group_ids))
                conditions.append(f"(group_id IN ({placeholders}) OR is_shared = 1)")
                params.extend(group_ids)
            else:
                conditions.append("is_shared = 1")

        if filter_group_id is not None:
            conditions.append("group_id = ?")
            params.append(filter_group_id)

        if search:
            conditions.append("(title LIKE ? OR content LIKE ?)")
            params.extend([f"%{search}%", f"%{search}%"])

        where_clause = "WHERE " + " AND ".join(conditions) if conditions else ""
        row = db.execute(
            f"SELECT COUNT(*) as cnt FROM knowledge {where_clause}",
            tuple(params)
        ).fetchone()
        return row["cnt"] if row else 0

    @staticmethod
    def get_by_id(kid):
        db = get_db()
        row = db.execute(
            "SELECT id, title, content, source_type, file_path, chunk_index, total_chunks, group_id, is_shared, created_by, kb_id, created_at FROM knowledge WHERE id = ?",
            (kid,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_kb_id(kb_id, limit=1000, offset=0):
        db = get_db()
        rows = db.execute(
            """SELECT id, title, content, source_type, file_path, chunk_index, total_chunks,
                      group_id, is_shared, created_by, kb_id, created_at
               FROM knowledge WHERE kb_id = ? ORDER BY id DESC LIMIT ? OFFSET ?""",
            (kb_id, limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_count_by_kb_id(kb_id):
        db = get_db()
        row = db.execute(
            "SELECT COUNT(*) as cnt FROM knowledge WHERE kb_id = ?",
            (kb_id,)
        ).fetchone()
        return row["cnt"] if row else 0

    @staticmethod
    def get_all_with_embeddings(group_ids=None, is_admin=False, kb_ids=None):
        """获取带有向量的知识片段，支持按分组过滤和知识库过滤（用于语义检索）"""
        db = get_db()
        if kb_ids is not None:
            if len(kb_ids) == 0:
                return []
            placeholders = ",".join(["?"] * len(kb_ids))
            rows = db.execute(
                f"""SELECT id, title, content, embedding FROM knowledge
                    WHERE embedding IS NOT NULL AND kb_id IN ({placeholders})""",
                tuple(kb_ids)
            ).fetchall()
        elif is_admin:
            rows = db.execute(
                "SELECT id, title, content, embedding FROM knowledge WHERE embedding IS NOT NULL"
            ).fetchall()
        elif group_ids:
            placeholders = ",".join(["?"] * len(group_ids))
            rows = db.execute(
                f"""SELECT id, title, content, embedding FROM knowledge
                    WHERE embedding IS NOT NULL AND (group_id IN ({placeholders}) OR is_shared = 1)""",
                tuple(group_ids)
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT id, title, content, embedding FROM knowledge
                   WHERE embedding IS NOT NULL AND is_shared = 1"""
            ).fetchall()
        results = []
        for r in rows:
            emb = None
            if r["embedding"] is not None:
                try:
                    emb = pickle.loads(r["embedding"])
                except Exception:
                    emb = None
            results.append({
                "id": r["id"],
                "title": r["title"],
                "content": r["content"],
                "embedding": emb
            })
        return results


class HistoryModel:
    """问答历史记录表操作"""

    @staticmethod
    def insert(session_id, question, answer, reasoning=None,
               retrieved_chunks=None, model_name=None, tokens_used=0, user_id=None):
        db = get_db()
        chunks_str = json.dumps(retrieved_chunks, ensure_ascii=False) if retrieved_chunks else None
        cursor = db.execute(
            """INSERT INTO chat_history
               (session_id, question, answer, reasoning, retrieved_chunks, model_name, tokens_used, user_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (session_id, question, answer, reasoning, chunks_str, model_name, tokens_used, user_id)
        )
        db.commit()
        return cursor.lastrowid

    @staticmethod
    def get_all(limit=100, offset=0, user_id=None):
        db = get_db()
        if user_id is not None:
            rows = db.execute(
                "SELECT * FROM chat_history WHERE user_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (user_id, limit, offset)
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT * FROM chat_history ORDER BY created_at DESC LIMIT ? OFFSET ?",
                (limit, offset)
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_by_session(session_id, limit=100):
        db = get_db()
        rows = db.execute(
            "SELECT * FROM chat_history WHERE session_id = ? ORDER BY created_at ASC LIMIT ?",
            (session_id, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_sessions(user_id=None):
        """获取所有会话列表（去重），支持按用户过滤"""
        db = get_db()
        if user_id is not None:
            rows = db.execute(
                """SELECT session_id, MAX(created_at) as last_time,
                          (SELECT question FROM chat_history h2 WHERE h2.session_id = h1.session_id ORDER BY id DESC LIMIT 1) as last_question
                   FROM chat_history h1
                   WHERE user_id = ?
                   GROUP BY session_id
                   ORDER BY last_time DESC""",
                (user_id,)
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT session_id, MAX(created_at) as last_time,
                          (SELECT question FROM chat_history h2 WHERE h2.session_id = h1.session_id ORDER BY id DESC LIMIT 1) as last_question
                   FROM chat_history h1
                   GROUP BY session_id
                   ORDER BY last_time DESC"""
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def delete_by_id(hid):
        db = get_db()
        db.execute("DELETE FROM chat_history WHERE id = ?", (hid,))
        db.commit()

    @staticmethod
    def delete_all(user_id=None):
        db = get_db()
        if user_id is not None:
            db.execute("DELETE FROM chat_history WHERE user_id = ?", (user_id,))
        else:
            db.execute("DELETE FROM chat_history")
        db.commit()


class ArticleModel:
    """文章表操作"""

    @staticmethod
    def insert(title, topic, outline, content, retrieved_chunks=None, model_name=None, status="draft", user_id=None, group_id=None):
        db = get_db()
        chunks_str = json.dumps(retrieved_chunks, ensure_ascii=False) if retrieved_chunks else None
        cursor = db.execute(
            """INSERT INTO articles (title, topic, outline, content, retrieved_chunks, model_name, status, user_id, group_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, topic, outline, content, chunks_str, model_name, status, user_id, group_id)
        )
        db.commit()
        return cursor.lastrowid

    @staticmethod
    def get_all(limit=100, offset=0, user_id=None, group_ids=None, is_admin=False):
        db = get_db()
        if is_admin:
            rows = db.execute(
                "SELECT id, title, topic, status, user_id, group_id, created_at FROM articles ORDER BY id DESC LIMIT ? OFFSET ?",
                (limit, offset)
            ).fetchall()
        elif group_ids:
            placeholders = ",".join(["?"] * len(group_ids))
            rows = db.execute(
                f"""SELECT id, title, topic, status, user_id, group_id, created_at FROM articles
                    WHERE user_id = ? OR group_id IN ({placeholders})
                    ORDER BY id DESC LIMIT ? OFFSET ?""",
                (user_id, *group_ids, limit, offset)
            ).fetchall()
        elif user_id is not None:
            rows = db.execute(
                "SELECT id, title, topic, status, user_id, group_id, created_at FROM articles WHERE user_id = ? ORDER BY id DESC LIMIT ? OFFSET ?",
                (user_id, limit, offset)
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT id, title, topic, status, user_id, group_id, created_at FROM articles ORDER BY id DESC LIMIT ? OFFSET ?",
                (limit, offset)
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_by_id(aid):
        db = get_db()
        row = db.execute(
            "SELECT * FROM articles WHERE id = ?",
            (aid,)
        ).fetchone()
        if row is None:
            return None
        item = dict(row)
        if item.get("retrieved_chunks"):
            try:
                item["retrieved_chunks"] = json.loads(item["retrieved_chunks"])
            except Exception:
                item["retrieved_chunks"] = []
        return item

    @staticmethod
    def update_content(aid, content, status="completed"):
        db = get_db()
        db.execute(
            "UPDATE articles SET content = ?, status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (content, status, aid)
        )
        db.commit()

    @staticmethod
    def delete_by_id(aid):
        db = get_db()
        db.execute("DELETE FROM articles WHERE id = ?", (aid,))
        db.commit()


class UserModel:
    """用户表操作"""

    @staticmethod
    def insert(username, password_hash, role="user"):
        db = get_db()
        cursor = db.execute(
            "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
            (username, password_hash, role)
        )
        db.commit()
        return cursor.lastrowid

    @staticmethod
    def get_by_id(uid):
        db = get_db()
        row = db.execute(
            "SELECT id, username, role, created_at FROM users WHERE id = ?",
            (uid,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_by_username(username):
        db = get_db()
        row = db.execute(
            "SELECT id, username, password_hash, role, created_at FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        return dict(row) if row else None

    @staticmethod
    def get_all(limit=100, offset=0):
        db = get_db()
        rows = db.execute(
            "SELECT id, username, role, created_at FROM users ORDER BY id DESC LIMIT ? OFFSET ?",
            (limit, offset)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def delete_by_id(uid):
        db = get_db()
        db.execute("DELETE FROM users WHERE id = ?", (uid,))
        db.commit()

    @staticmethod
    def update_password(uid, password_hash):
        db = get_db()
        db.execute("UPDATE users SET password_hash = ? WHERE id = ?", (password_hash, uid))
        db.commit()

    @staticmethod
    def update_role(uid, role):
        db = get_db()
        db.execute("UPDATE users SET role = ? WHERE id = ?", (role, uid))
        db.commit()


class GroupModel:
    """分组表操作"""

    @staticmethod
    def insert(name, description=None):
        db = get_db()
        cursor = db.execute(
            "INSERT INTO groups (name, description) VALUES (?, ?)",
            (name, description)
        )
        db.commit()
        return cursor.lastrowid

    @staticmethod
    def get_all():
        db = get_db()
        rows = db.execute("SELECT * FROM groups ORDER BY id").fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def get_by_id(gid):
        db = get_db()
        row = db.execute("SELECT * FROM groups WHERE id = ?", (gid,)).fetchone()
        return dict(row) if row else None

    @staticmethod
    def delete_by_id(gid):
        db = get_db()
        db.execute("DELETE FROM groups WHERE id = ?", (gid,))
        db.commit()

    @staticmethod
    def get_user_groups(uid):
        """获取用户所属的所有分组"""
        db = get_db()
        rows = db.execute(
            """SELECT g.* FROM groups g
               INNER JOIN user_groups ug ON g.id = ug.group_id
               WHERE ug.user_id = ? ORDER BY g.id""",
            (uid,)
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def add_user_to_group(uid, gid):
        db = get_db()
        db.execute(
            "INSERT OR IGNORE INTO user_groups (user_id, group_id) VALUES (?, ?)",
            (uid, gid)
        )
        db.commit()

    @staticmethod
    def remove_user_from_group(uid, gid):
        db = get_db()
        db.execute(
            "DELETE FROM user_groups WHERE user_id = ? AND group_id = ?",
            (uid, gid)
        )
        db.commit()

    @staticmethod
    def get_group_users(gid):
        """获取分组下的所有用户"""
        db = get_db()
        rows = db.execute(
            """SELECT u.id, u.username, u.role FROM users u
               INNER JOIN user_groups ug ON u.id = ug.user_id
               WHERE ug.group_id = ? ORDER BY u.id""",
            (gid,)
        ).fetchall()
        return [dict(r) for r in rows]


class ConfigModel:
    """系统配置表操作（单例模式，仅 id=1）"""

    @staticmethod
    def get():
        db = get_db()
        row = db.execute("SELECT * FROM sys_config WHERE id = 1").fetchone()
        if row is None:
            return None
        cfg = dict(row)
        return cfg

    @staticmethod
    def update(data: dict):
        """更新配置，data 为字段名->值的字典"""
        db = get_db()
        allowed = [
            "llm_base_url", "llm_api_key", "llm_model",
            "emb_base_url", "emb_api_key", "emb_model",
            "chunk_size", "chunk_overlap", "top_k",
            "similarity_threshold", "system_prompt"
        ]
        fields = []
        values = []
        for k, v in data.items():
            if k in allowed:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return False
        values.append(1)  # id = 1
        sql = f"UPDATE sys_config SET {', '.join(fields)}, updated_at = CURRENT_TIMESTAMP WHERE id = ?"
        db.execute(sql, values)
        db.commit()
        return True


class LLMModel:
    """大模型配置表操作（支持多模型管理）"""

    @staticmethod
    def insert(name, base_url, api_key, model, extra_params=None, is_active=1, is_default=0):
        db = get_db()
        import json
        extra_str = json.dumps(extra_params, ensure_ascii=False) if extra_params else None
        cursor = db.execute(
            """INSERT INTO llm_models (name, base_url, api_key, model, extra_params, is_active, is_default)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (name, base_url, api_key, model, extra_str, is_active, is_default)
        )
        db.commit()
        if is_default:
            LLMModel._clear_other_default(cursor.lastrowid)
        return cursor.lastrowid

    @staticmethod
    def _parse_row(row):
        import json
        item = dict(row)
        if item.get("extra_params"):
            try:
                item["extra_params"] = json.loads(item["extra_params"])
            except Exception:
                item["extra_params"] = {}
        else:
            item["extra_params"] = {}
        return item

    @staticmethod
    def get_all():
        db = get_db()
        rows = db.execute(
            "SELECT id, name, base_url, api_key, model, extra_params, is_active, is_default, created_at FROM llm_models ORDER BY id"
        ).fetchall()
        return [LLMModel._parse_row(r) for r in rows]

    @staticmethod
    def get_active():
        db = get_db()
        rows = db.execute(
            "SELECT id, name, base_url, api_key, model, extra_params, is_active, is_default, created_at FROM llm_models WHERE is_active = 1 ORDER BY id"
        ).fetchall()
        return [LLMModel._parse_row(r) for r in rows]

    @staticmethod
    def get_by_id(mid):
        db = get_db()
        row = db.execute(
            "SELECT id, name, base_url, api_key, model, extra_params, is_active, is_default, created_at FROM llm_models WHERE id = ?",
            (mid,)
        ).fetchone()
        return LLMModel._parse_row(row) if row else None

    @staticmethod
    def get_default():
        db = get_db()
        row = db.execute(
            "SELECT id, name, base_url, api_key, model, extra_params, is_active, is_default, created_at FROM llm_models WHERE is_default = 1 AND is_active = 1 LIMIT 1"
        ).fetchone()
        if row:
            return LLMModel._parse_row(row)
        # 如果没有默认模型，取第一个活跃模型
        row = db.execute(
            "SELECT id, name, base_url, api_key, model, extra_params, is_active, is_default, created_at FROM llm_models WHERE is_active = 1 ORDER BY id LIMIT 1"
        ).fetchone()
        return LLMModel._parse_row(row) if row else None

    @staticmethod
    def update(mid, data: dict):
        db = get_db()
        import json
        allowed = ["name", "base_url", "api_key", "model", "extra_params", "is_active", "is_default"]
        fields = []
        values = []
        for k, v in data.items():
            if k in allowed:
                if k == "extra_params" and isinstance(v, dict):
                    fields.append(f"{k} = ?")
                    values.append(json.dumps(v, ensure_ascii=False))
                else:
                    fields.append(f"{k} = ?")
                    values.append(v)
        if not fields:
            return False
        values.append(mid)
        sql = f"UPDATE llm_models SET {', '.join(fields)} WHERE id = ?"
        db.execute(sql, values)
        db.commit()
        if data.get("is_default"):
            LLMModel._clear_other_default(mid)
        return True

    @staticmethod
    def delete_by_id(mid):
        db = get_db()
        db.execute("DELETE FROM llm_models WHERE id = ?", (mid,))
        db.commit()

    @staticmethod
    def set_default(mid):
        db = get_db()
        db.execute("UPDATE llm_models SET is_default = 1 WHERE id = ?", (mid,))
        db.commit()
        LLMModel._clear_other_default(mid)

    @staticmethod
    def set_active(mid, is_active):
        db = get_db()
        db.execute("UPDATE llm_models SET is_active = ? WHERE id = ?", (1 if is_active else 0, mid))
        db.commit()

    @staticmethod
    def _clear_other_default(mid):
        db = get_db()
        db.execute("UPDATE llm_models SET is_default = 0 WHERE id != ?", (mid,))
        db.commit()
