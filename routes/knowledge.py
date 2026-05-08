# -*- coding: utf-8 -*-
"""
知识库管理路由（多知识库版本）
提供知识库管理、知识条目管理、ZIP批量导入、批量导出等功能
"""
import os
import io
import json
import zipfile
from datetime import datetime
from flask import Blueprint, render_template, request, jsonify, current_app, send_file
from werkzeug.utils import secure_filename
from database.models import KnowledgeModel, KnowledgeBaseModel, ConfigModel, GroupModel, UserModel
from services.chunk_service import ChunkService
from services.embedding_service import EmbeddingService
from services.auth_service import login_required, get_current_user, is_admin

knowledge_bp = Blueprint("knowledge", __name__)


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in current_app.config["ALLOWED_EXTENSIONS"]


def _get_accessible_kb_ids(user):
    """获取当前用户可访问的知识库ID列表"""
    if not user:
        return []
    return KnowledgeBaseModel.get_accessible_kb_ids(user_id=user["id"], is_admin=is_admin())


def _process_text_to_knowledge(title, content, kb_id, group_id, is_shared, user_id, chunk_size=500, chunk_overlap=50):
    """将文本分块、生成向量并插入知识库"""
    cfg = ConfigModel.get()
    chunk_size = chunk_size or cfg.get("chunk_size", 500)
    chunk_overlap = chunk_overlap or cfg.get("chunk_overlap", 50)

    chunks = ChunkService.split_document(content, title=title, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    emb_svc = EmbeddingService(
        base_url=cfg["emb_base_url"],
        api_key=cfg["emb_api_key"],
        model=cfg["emb_model"]
    )
    texts = [c["content"] for c in chunks]
    embeddings = emb_svc.embed_batch(texts)

    inserted_ids = []
    for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
        kid = KnowledgeModel.insert(
            title=chunk["title"],
            content=chunk["content"],
            source_type="file" if kb_id else "manual",
            file_path=None,
            chunk_index=idx,
            total_chunks=len(chunks),
            embedding=emb,
            group_id=group_id,
            is_shared=is_shared,
            created_by=user_id,
            kb_id=kb_id
        )
        inserted_ids.append(kid)
    return inserted_ids


# ============================================================
# 页面路由
# ============================================================

@knowledge_bp.route("/knowledge")
@login_required
def knowledge_page():
    """知识库管理页"""
    return render_template("knowledge.html")


# ============================================================
# 知识库管理 API
# ============================================================

@knowledge_bp.route("/api/knowledge-bases", methods=["GET"])
@login_required
def api_kb_list():
    """获取当前用户可访问的知识库列表"""
    try:
        user = get_current_user()
        items = KnowledgeBaseModel.get_all(user_id=user["id"], is_admin=is_admin())
        # 补充分片数量
        for item in items:
            item["doc_count"] = KnowledgeModel.get_count_by_kb_id(item["id"])
        return jsonify({"code": 200, "data": items})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge-bases", methods=["POST"])
@login_required
def api_kb_create():
    """创建知识库"""
    try:
        data = request.get_json(force=True)
        name = data.get("name", "").strip()
        description = data.get("description", "").strip()
        share_type = int(data.get("share_type", 0))
        if not name:
            return jsonify({"code": 400, "msg": "知识库名称不能为空"})
        if share_type not in (0, 1, 2):
            return jsonify({"code": 400, "msg": "共享类型无效"})

        user = get_current_user()
        kb_id = KnowledgeBaseModel.insert(
            name=name, description=description,
            owner_id=user["id"], share_type=share_type
        )
        return jsonify({"code": 200, "msg": "创建成功", "data": {"id": kb_id}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>", methods=["GET"])
@login_required
def api_kb_detail(kb_id):
    """获取知识库详情"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.can_access(kb_id, user["id"], is_admin()):
            return jsonify({"code": 403, "msg": "无权访问此知识库"})
        item = KnowledgeBaseModel.get_by_id(kb_id)
        if not item:
            return jsonify({"code": 404, "msg": "知识库不存在"})
        item["doc_count"] = KnowledgeModel.get_count_by_kb_id(kb_id)
        item["is_owner"] = KnowledgeBaseModel.is_owner(kb_id, user["id"])
        return jsonify({"code": 200, "data": item})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>", methods=["PUT"])
@login_required
def api_kb_update(kb_id):
    """更新知识库"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.is_owner(kb_id, user["id"]) and not is_admin():
            return jsonify({"code": 403, "msg": "只有知识库所有者或管理员可以修改"})
        data = request.get_json(force=True)
        update_data = {}
        if "name" in data:
            update_data["name"] = data["name"].strip()
        if "description" in data:
            update_data["description"] = data["description"].strip()
        if "share_type" in data:
            st = int(data["share_type"])
            if st not in (0, 1, 2):
                return jsonify({"code": 400, "msg": "共享类型无效"})
            update_data["share_type"] = st
        if not update_data:
            return jsonify({"code": 400, "msg": "无更新内容"})
        KnowledgeBaseModel.update(kb_id, update_data)
        # 如果改了share_type，处理共享用户
        if "share_type" in update_data and update_data["share_type"] != KnowledgeBaseModel.SHARE_SPECIFIC:
            pass  # set_share_type 内部会清理
        return jsonify({"code": 200, "msg": "更新成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>", methods=["DELETE"])
@login_required
def api_kb_delete(kb_id):
    """删除知识库（连同旗下所有知识）"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.is_owner(kb_id, user["id"]) and not is_admin():
            return jsonify({"code": 403, "msg": "只有知识库所有者或管理员可以删除"})
        KnowledgeModel.delete_by_kb_id(kb_id)
        KnowledgeBaseModel.delete_by_id(kb_id)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>/share", methods=["POST"])
@login_required
def api_kb_share(kb_id):
    """设置知识库共享（指定用户）"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.is_owner(kb_id, user["id"]) and not is_admin():
            return jsonify({"code": 403, "msg": "只有知识库所有者可以设置共享"})
        data = request.get_json(force=True)
        share_type = int(data.get("share_type", 0))
        if share_type not in (0, 1, 2):
            return jsonify({"code": 400, "msg": "共享类型无效"})

        KnowledgeBaseModel.set_share_type(kb_id, share_type)
        # 如果是指定用户共享，处理用户列表
        if share_type == KnowledgeBaseModel.SHARE_SPECIFIC:
            user_ids = data.get("user_ids", [])
            # 先清除再重新添加
            db = __import__("database.db", fromlist=["get_db"]).get_db()
            db.execute("DELETE FROM knowledge_base_shares WHERE kb_id = ?", (kb_id,))
            db.commit()
            for uid in user_ids:
                KnowledgeBaseModel.add_share(kb_id, uid)
        return jsonify({"code": 200, "msg": "共享设置成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>/shared-users", methods=["GET"])
@login_required
def api_kb_shared_users(kb_id):
    """获取知识库已共享的用户列表"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.can_access(kb_id, user["id"], is_admin()):
            return jsonify({"code": 403, "msg": "无权访问"})
        users = KnowledgeBaseModel.get_shared_users(kb_id)
        return jsonify({"code": 200, "data": users})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ============================================================
# 知识条目管理 API（支持知识库）
# ============================================================

@knowledge_bp.route("/api/knowledge", methods=["GET"])
@login_required
def api_knowledge_list():
    """获取知识库列表（按知识库过滤）"""
    try:
        user = get_current_user()
        page = int(request.args.get("page", 1))
        size = int(request.args.get("size", 20))
        offset = (page - 1) * size
        search = request.args.get("q", "").strip() or None
        kb_id = request.args.get("kb_id", type=int)
        filter_group_id = request.args.get("group_id", type=int)

        # 确定可访问的知识库范围
        accessible_kb_ids = _get_accessible_kb_ids(user)

        # 如果指定了 kb_id，检查权限
        if kb_id is not None:
            if kb_id not in accessible_kb_ids:
                return jsonify({"code": 403, "msg": "无权访问此知识库"})
            kb_filter = [kb_id]
        else:
            kb_filter = accessible_kb_ids if accessible_kb_ids else None

        group_ids = user.get("group_ids", []) if user else None
        admin = is_admin()

        items = KnowledgeModel.get_all(
            limit=size, offset=offset, group_ids=group_ids, is_admin=admin,
            search=search, filter_group_id=filter_group_id, kb_ids=kb_filter
        )
        total = KnowledgeModel.get_count(
            group_ids=group_ids, is_admin=admin,
            search=search, filter_group_id=filter_group_id, kb_ids=kb_filter
        )

        # 补充分组名称和知识库名称
        groups = {g["id"]: g["name"] for g in GroupModel.get_all()}
        kb_map = {}
        for kb in KnowledgeBaseModel.get_all(user_id=user["id"], is_admin=admin):
            kb_map[kb["id"]] = kb["name"]
        for item in items:
            item["group_name"] = groups.get(item.get("group_id"), "未分组")
            item["kb_name"] = kb_map.get(item.get("kb_id"), "未归类")

        return jsonify({"code": 200, "data": {"items": items, "total": total, "page": page, "size": size}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge", methods=["POST"])
@login_required
def api_knowledge_add():
    """手动录入知识文本"""
    data = request.get_json(force=True)
    title = data.get("title", "").strip()
    content = data.get("content", "").strip()
    if not title or not content:
        return jsonify({"code": 400, "msg": "标题和内容不能为空"})

    user = get_current_user()
    kb_id = data.get("kb_id")
    group_id = data.get("group_id")
    is_shared_val = 1 if data.get("is_shared") else 0

    # 检查知识库权限
    if kb_id is not None:
        if not KnowledgeBaseModel.can_access(kb_id, user["id"], is_admin()):
            return jsonify({"code": 403, "msg": "无权访问此知识库"})

    # 普通用户只能上传到自己所属分组
    if not is_admin() and group_id is not None:
        if group_id not in user.get("group_ids", []):
            return jsonify({"code": 403, "msg": "无权上传到此分组"})

    cfg = ConfigModel.get()
    chunk_size = data.get("chunk_size") or cfg.get("chunk_size", 500)
    chunk_overlap = data.get("chunk_overlap") or cfg.get("chunk_overlap", 50)

    try:
        chunks = ChunkService.split_document(content, title=title, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        emb_svc = EmbeddingService(
            base_url=cfg["emb_base_url"],
            api_key=cfg["emb_api_key"],
            model=cfg["emb_model"]
        )
        texts = [c["content"] for c in chunks]
        embeddings = emb_svc.embed_batch(texts)

        inserted_ids = []
        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            kid = KnowledgeModel.insert(
                title=chunk["title"],
                content=chunk["content"],
                source_type="manual",
                file_path=None,
                chunk_index=idx,
                total_chunks=len(chunks),
                embedding=emb,
                group_id=group_id,
                is_shared=is_shared_val,
                created_by=user["id"] if user else None,
                kb_id=kb_id
            )
            inserted_ids.append(kid)

        return jsonify({"code": 200, "msg": f"成功录入 {len(inserted_ids)} 条知识片段", "data": {"ids": inserted_ids}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge/upload", methods=["POST"])
@login_required
def api_knowledge_upload():
    """上传 TXT/MD 文件导入知识库"""
    if "file" not in request.files:
        return jsonify({"code": 400, "msg": "未检测到文件"})

    file = request.files["file"]
    if file.filename == "":
        return jsonify({"code": 400, "msg": "文件名为空"})

    if not allowed_file(file.filename):
        return jsonify({"code": 400, "msg": "仅支持 txt/md 格式"})

    filename = secure_filename(file.filename)
    save_path = os.path.join(current_app.config["UPLOAD_FOLDER"], filename)
    os.makedirs(current_app.config["UPLOAD_FOLDER"], exist_ok=True)
    file.save(save_path)

    try:
        with open(save_path, "r", encoding="utf-8") as f:
            content = f.read()
    except UnicodeDecodeError:
        with open(save_path, "r", encoding="gbk") as f:
            content = f.read()

    title = request.form.get("title", "").strip() or filename
    kb_id = request.form.get("kb_id", type=int)
    group_id = request.form.get("group_id", type=int)
    is_shared_val = 1 if request.form.get("is_shared") else 0

    user = get_current_user()
    # 检查知识库权限
    if kb_id is not None:
        if not KnowledgeBaseModel.can_access(kb_id, user["id"], is_admin()):
            os.remove(save_path)
            return jsonify({"code": 403, "msg": "无权访问此知识库"})

    # 普通用户只能上传到自己所属分组
    if not is_admin() and group_id is not None:
        if group_id not in user.get("group_ids", []):
            os.remove(save_path)
            return jsonify({"code": 403, "msg": "无权上传到此分组"})

    cfg = ConfigModel.get()
    chunk_size = request.form.get("chunk_size", type=int) or cfg.get("chunk_size", 500)
    chunk_overlap = request.form.get("chunk_overlap", type=int) or cfg.get("chunk_overlap", 50)

    try:
        chunks = ChunkService.split_document(content, title=title, chunk_size=chunk_size, chunk_overlap=chunk_overlap)
        emb_svc = EmbeddingService(
            base_url=cfg["emb_base_url"],
            api_key=cfg["emb_api_key"],
            model=cfg["emb_model"]
        )
        texts = [c["content"] for c in chunks]
        embeddings = emb_svc.embed_batch(texts)

        inserted_ids = []
        for idx, (chunk, emb) in enumerate(zip(chunks, embeddings)):
            kid = KnowledgeModel.insert(
                title=chunk["title"],
                content=chunk["content"],
                source_type="file",
                file_path=save_path,
                chunk_index=idx,
                total_chunks=len(chunks),
                embedding=emb,
                group_id=group_id,
                is_shared=is_shared_val,
                created_by=user["id"] if user else None,
                kb_id=kb_id
            )
            inserted_ids.append(kid)

        return jsonify({"code": 200, "msg": f"文件导入成功，共 {len(inserted_ids)} 条片段", "data": {"ids": inserted_ids}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge/<int:kid>", methods=["DELETE"])
@login_required
def api_knowledge_delete(kid):
    """删除单条知识"""
    try:
        user = get_current_user()
        item = KnowledgeModel.get_by_id(kid)
        if not item:
            return jsonify({"code": 404, "msg": "知识不存在"})
        # 普通用户只能删除自己创建的内容
        if not is_admin() and item.get("created_by") != user["id"]:
            return jsonify({"code": 403, "msg": "无权删除此知识"})
        KnowledgeModel.delete_by_id(kid)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@knowledge_bp.route("/api/knowledge/clear", methods=["POST"])
@login_required
def api_knowledge_clear():
    """清空知识库（仅管理员）"""
    if not is_admin():
        return jsonify({"code": 403, "msg": "仅管理员可清空知识库"})
    try:
        KnowledgeModel.delete_all()
        return jsonify({"code": 200, "msg": "知识库已清空"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ============================================================
# ZIP 批量导入
# ============================================================

@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>/upload-zip", methods=["POST"])
@login_required
def api_kb_upload_zip(kb_id):
    """上传 ZIP 压缩包批量导入知识"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.can_access(kb_id, user["id"], is_admin()):
            return jsonify({"code": 403, "msg": "无权访问此知识库"})

        if "file" not in request.files:
            return jsonify({"code": 400, "msg": "未检测到文件"})

        file = request.files["file"]
        if file.filename == "" or not file.filename.lower().endswith(".zip"):
            return jsonify({"code": 400, "msg": "请上传 ZIP 格式文件"})

        chunk_size = request.form.get("chunk_size", type=int) or ConfigModel.get().get("chunk_size", 500)
        chunk_overlap = request.form.get("chunk_overlap", type=int) or ConfigModel.get().get("chunk_overlap", 50)

        total_inserted = 0
        processed_files = []
        errors = []

        with zipfile.ZipFile(file.stream, 'r') as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                fname = info.filename
                ext = fname.rsplit(".", 1)[1].lower() if "." in fname else ""
                if ext not in ("txt", "md"):
                    continue
                try:
                    content_bytes = zf.read(info.filename)
                    # 尝试多种编码
                    for enc in ("utf-8", "gbk", "gb2312", "latin-1"):
                        try:
                            content = content_bytes.decode(enc)
                            break
                        except UnicodeDecodeError:
                            continue
                    else:
                        content = content_bytes.decode("utf-8", errors="ignore")

                    title = os.path.basename(fname)
                    ids = _process_text_to_knowledge(
                        title=title, content=content, kb_id=kb_id,
                        group_id=None, is_shared=0, user_id=user["id"],
                        chunk_size=chunk_size, chunk_overlap=chunk_overlap
                    )
                    total_inserted += len(ids)
                    processed_files.append(fname)
                except Exception as e:
                    errors.append(f"{fname}: {str(e)}")

        return jsonify({
            "code": 200,
            "msg": f"ZIP 导入完成，成功处理 {len(processed_files)} 个文件，共 {total_inserted} 条片段",
            "data": {"processed": processed_files, "total": total_inserted, "errors": errors}
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ============================================================
# 批量导出
# ============================================================

@knowledge_bp.route("/api/knowledge-bases/<int:kb_id>/export", methods=["GET"])
@login_required
def api_kb_export(kb_id):
    """导出知识库内容为 ZIP"""
    try:
        user = get_current_user()
        if not KnowledgeBaseModel.can_access(kb_id, user["id"], is_admin()):
            return jsonify({"code": 403, "msg": "无权访问此知识库"})

        kb = KnowledgeBaseModel.get_by_id(kb_id)
        if not kb:
            return jsonify({"code": 404, "msg": "知识库不存在"})

        items = KnowledgeModel.get_by_kb_id(kb_id)
        if not items:
            return jsonify({"code": 404, "msg": "知识库为空，无需导出"})

        # 构建 ZIP 内存文件
        zip_buffer = io.BytesIO()
        with zipfile.ZipFile(zip_buffer, 'w', zipfile.ZIP_DEFLATED) as zf:
            # 1. 导出为单个合并的 JSON 文件
            export_data = {
                "knowledge_base": {
                    "id": kb["id"],
                    "name": kb["name"],
                    "description": kb.get("description", ""),
                    "export_time": datetime.now().isoformat()
                },
                "items": [
                    {
                        "id": item["id"],
                        "title": item["title"],
                        "content": item["content"],
                        "source_type": item["source_type"],
                        "chunk_index": item["chunk_index"],
                        "total_chunks": item["total_chunks"],
                        "created_at": str(item["created_at"]) if item["created_at"] else None
                    }
                    for item in items
                ]
            }
            zf.writestr(f"{kb['name']}_export.json", json.dumps(export_data, ensure_ascii=False, indent=2))

            # 2. 每个条目单独一个 txt 文件
            for item in items:
                filename = f"chunks/{item['id']:04d}_{secure_filename(item['title'])}.txt"
                created_str = str(item['created_at']) if item['created_at'] else '-'
                content = f"标题: {item['title']}\n来源: {item['source_type']}\n分块: {item['chunk_index'] + 1}/{item['total_chunks']}\n时间: {created_str}\n\n{item['content']}"
                zf.writestr(filename, content)

        zip_buffer.seek(0)
        return send_file(
            zip_buffer,
            mimetype='application/zip',
            as_attachment=True,
            download_name=f"{kb['name']}_export.zip"
        )
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ============================================================
# 分组 API（保留兼容）
# ============================================================

@knowledge_bp.route("/api/groups", methods=["GET"])
@login_required
def api_groups():
    """获取当前用户可用的分组列表"""
    try:
        user = get_current_user()
        if is_admin():
            groups = GroupModel.get_all()
        else:
            groups = user.get("groups", []) if user else []
        return jsonify({"code": 200, "data": groups})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ============================================================
# 用户列表 API（用于共享选择）
# ============================================================

@knowledge_bp.route("/api/users/list", methods=["GET"])
@login_required
def api_users_list():
    """获取用户列表（用于共享选择，排除自己）"""
    try:
        user = get_current_user()
        users = UserModel.get_all()
        # 排除当前用户
        users = [u for u in users if u["id"] != user["id"]]
        return jsonify({"code": 200, "data": users})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})
