# -*- coding: utf-8 -*-
"""
文章生成路由
提供大纲生成、文章生成、文章列表、预览、Word 下载
支持用户隔离和分组过滤
"""
import json
import json
from flask import Blueprint, render_template, request, jsonify, send_file, Response
from flask import stream_with_context
from io import BytesIO
from database.models import ArticleModel
from services.article_service import ArticleService
from services.auth_service import login_required, get_current_user, is_admin

article_bp = Blueprint("article", __name__)


@article_bp.route("/article")
@login_required
def article_page():
    """文章生成页"""
    return render_template("article.html")


@article_bp.route("/articles")
@login_required
def article_list_page():
    """文章列表页"""
    return render_template("article_list.html")


@article_bp.route("/api/article/outline", methods=["POST"])
@login_required
def api_generate_outline():
    """基于主题生成文章大纲"""
    data = request.get_json(force=True)
    topic = data.get("topic", "").strip()
    top_k = int(data.get("top_k", 8))
    kb_ids = data.get("kb_ids")
    if kb_ids is not None:
        kb_ids = [int(x) for x in kb_ids if x] if isinstance(kb_ids, list) else [int(kb_ids)] if kb_ids else None

    if not topic:
        return jsonify({"code": 400, "msg": "主题不能为空"})

    user = get_current_user()
    group_ids = user.get("group_ids", []) if user else None
    admin = is_admin()

    try:
        svc = ArticleService()
        chunks = svc.retrieve_context(topic, top_k=top_k, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)

        if not chunks:
            return jsonify({"code": 400, "msg": "知识库中未找到相关内容，请先录入知识"})

        result = svc.generate_outline(topic, chunks)

        return jsonify({
            "code": 200,
            "data": {
                "topic": topic,
                "outline": result["outline"],
                "reasoning": result["reasoning"],
                "chunks": chunks
            }
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@article_bp.route("/api/article/outline/stream", methods=["POST"])
@login_required
def api_generate_outline_stream():
    """流式生成文章大纲（SSE）"""
    data = request.get_json(force=True)
    topic = data.get("topic", "").strip()
    top_k = int(data.get("top_k", 8))
    kb_ids = data.get("kb_ids")
    if kb_ids is not None:
        kb_ids = [int(x) for x in kb_ids if x] if isinstance(kb_ids, list) else [int(kb_ids)] if kb_ids else None

    if not topic:
        def err_gen():
            yield "data: " + json.dumps({"type": "error", "msg": "主题不能为空"}, ensure_ascii=False) + "\n\n"
        return Response(err_gen(), mimetype="text/event-stream")

    user = get_current_user()
    group_ids = user.get("group_ids", []) if user else None
    admin = is_admin()

    def generate():
        try:
            svc = ArticleService()
            chunks = svc.retrieve_context(topic, top_k=top_k, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)
            if not chunks:
                yield "data: " + json.dumps({"type": "error", "msg": "知识库中未找到相关内容，请先录入知识"}, ensure_ascii=False) + "\n\n"
                return

            yield "data: " + json.dumps({"type": "retrieval", "chunks": chunks}, ensure_ascii=False) + "\n\n"

            outline_acc = ""
            reasoning_acc = ""
            for item in svc.generate_outline_stream(topic, chunks):
                if item.get("done"):
                    yield "data: " + json.dumps({
                        "type": "done",
                        "outline": item.get("answer", ""),
                        "reasoning": item.get("reasoning", ""),
                        "chunks": chunks
                    }, ensure_ascii=False) + "\n\n"
                elif item.get("type") == "reasoning":
                    reasoning_acc += item.get("delta", "")
                    yield "data: " + json.dumps({"type": "reasoning", "delta": item.get("delta", "")}, ensure_ascii=False) + "\n\n"
                elif item.get("type") == "content":
                    outline_acc += item.get("delta", "")
                    yield "data: " + json.dumps({"type": "content", "delta": item.get("delta", "")}, ensure_ascii=False) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"type": "error", "msg": str(e)}, ensure_ascii=False) + "\n\n"

    return Response(stream_with_context(generate()), mimetype="text/event-stream")


@article_bp.route("/api/article/generate", methods=["POST"])
@login_required
def api_generate_article():
    """基于大纲生成完整文章"""
    data = request.get_json(force=True)
    topic = data.get("topic", "").strip()
    outline = data.get("outline", "").strip()
    top_k = int(data.get("top_k", 8))
    title = data.get("title", "").strip() or topic
    group_id = data.get("group_id")
    kb_ids = data.get("kb_ids")
    if kb_ids is not None:
        kb_ids = [int(x) for x in kb_ids if x] if isinstance(kb_ids, list) else [int(kb_ids)] if kb_ids else None

    if not topic or not outline:
        return jsonify({"code": 400, "msg": "主题和大纲不能为空"})

    user = get_current_user()
    group_ids = user.get("group_ids", []) if user else None
    admin = is_admin()
    user_id = user["id"] if user else None

    # 普通用户只能生成到自己所属分组
    if not admin and group_id is not None:
        if group_id not in user.get("group_ids", []):
            return jsonify({"code": 403, "msg": "无权生成到此分组"})

    try:
        svc = ArticleService()
        chunks = svc.retrieve_context(topic, top_k=top_k, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)

        result = svc.generate_article(topic, outline, chunks)

        # 保存到数据库
        aid = ArticleModel.insert(
            title=title,
            topic=topic,
            outline=outline,
            content=result["content"],
            retrieved_chunks=chunks,
            model_name=svc.llm_svc.model,
            status="completed",
            user_id=user_id,
            group_id=group_id
        )

        return jsonify({
            "code": 200,
            "data": {
                "id": aid,
                "title": title,
                "topic": topic,
                "content": result["content"],
                "reasoning": result["reasoning"]
            }
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@article_bp.route("/api/article/generate/stream", methods=["POST"])
@login_required
def api_generate_article_stream():
    """流式生成完整文章（SSE）"""
    data = request.get_json(force=True)
    topic = data.get("topic", "").strip()
    outline = data.get("outline", "").strip()
    top_k = int(data.get("top_k", 8))
    title = data.get("title", "").strip() or topic
    group_id = data.get("group_id")
    kb_ids = data.get("kb_ids")
    if kb_ids is not None:
        kb_ids = [int(x) for x in kb_ids if x] if isinstance(kb_ids, list) else [int(kb_ids)] if kb_ids else None

    if not topic or not outline:
        def err_gen():
            yield "data: " + json.dumps({"type": "error", "msg": "主题和大纲不能为空"}, ensure_ascii=False) + "\n\n"
        return Response(err_gen(), mimetype="text/event-stream")

    user = get_current_user()
    group_ids = user.get("group_ids", []) if user else None
    admin = is_admin()
    user_id = user["id"] if user else None

    # 普通用户只能生成到自己所属分组
    if not admin and group_id is not None:
        if group_id not in user.get("group_ids", []):
            def err_gen():
                yield "data: " + json.dumps({"type": "error", "msg": "无权生成到此分组"}, ensure_ascii=False) + "\n\n"
            return Response(err_gen(), mimetype="text/event-stream")

    def generate():
        try:
            svc = ArticleService()
            chunks = svc.retrieve_context(topic, top_k=top_k, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)

            content_acc = ""
            reasoning_acc = ""
            for item in svc.generate_article_stream(topic, outline, chunks):
                if item.get("done"):
                    content_acc = item.get("answer", "").strip()
                    reasoning_acc = item.get("reasoning", "").strip()
                    # 保存到数据库
                    try:
                        aid = ArticleModel.insert(
                            title=title,
                            topic=topic,
                            outline=outline,
                            content=content_acc,
                            retrieved_chunks=chunks,
                            model_name=svc.llm_svc.model,
                            status="completed",
                            user_id=user_id,
                            group_id=group_id
                        )
                    except Exception as db_err:
                        aid = None
                    yield "data: " + json.dumps({
                        "type": "done",
                        "content": content_acc,
                        "reasoning": reasoning_acc,
                        "id": aid
                    }, ensure_ascii=False) + "\n\n"
                elif item.get("type") == "reasoning":
                    reasoning_acc += item.get("delta", "")
                    yield "data: " + json.dumps({"type": "reasoning", "delta": item.get("delta", "")}, ensure_ascii=False) + "\n\n"
                elif item.get("type") == "content":
                    content_acc += item.get("delta", "")
                    yield "data: " + json.dumps({"type": "content", "delta": item.get("delta", "")}, ensure_ascii=False) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"type": "error", "msg": str(e)}, ensure_ascii=False) + "\n\n"

    return Response(stream_with_context(generate()), mimetype="text/event-stream")


@article_bp.route("/api/articles", methods=["GET"])
@login_required
def api_article_list():
    """获取文章列表"""
    try:
        page = int(request.args.get("page", 1))
        size = int(request.args.get("size", 20))
        offset = (page - 1) * size

        user = get_current_user()
        group_ids = user.get("group_ids", []) if user else None
        admin = is_admin()
        user_id = user["id"] if user else None

        items = ArticleModel.get_all(limit=size, offset=offset, user_id=user_id, group_ids=group_ids, is_admin=admin)
        return jsonify({"code": 200, "data": {"items": items, "page": page, "size": size}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@article_bp.route("/api/articles/<int:aid>", methods=["GET"])
@login_required
def api_article_detail(aid):
    """获取文章详情"""
    try:
        item = ArticleModel.get_by_id(aid)
        if item is None:
            return jsonify({"code": 404, "msg": "文章不存在"})
        return jsonify({"code": 200, "data": item})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@article_bp.route("/api/articles/<int:aid>", methods=["DELETE"])
@login_required
def api_article_delete(aid):
    """删除文章"""
    try:
        user = get_current_user()
        item = ArticleModel.get_by_id(aid)
        if not item:
            return jsonify({"code": 404, "msg": "文章不存在"})
        # 普通用户只能删除自己的文章
        if not is_admin() and item.get("user_id") != user["id"]:
            return jsonify({"code": 403, "msg": "无权删除此文章"})
        ArticleModel.delete_by_id(aid)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@article_bp.route("/api/articles/<int:aid>/download", methods=["GET"])
@login_required
def api_article_download(aid):
    """下载文章为 Word 文档"""
    try:
        item = ArticleModel.get_by_id(aid)
        if item is None:
            return jsonify({"code": 404, "msg": "文章不存在"})

        doc_bytes = ArticleService.export_word(
            title=item["title"],
            content=item["content"]
        )

        return send_file(
            BytesIO(doc_bytes),
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            as_attachment=True,
            download_name=f"{item['title']}.docx"
        )
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})
