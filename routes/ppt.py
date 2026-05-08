# -*- coding: utf-8 -*-
"""
PPT 生成路由
提供 PPT 大纲生成、PPT 生成、预览、下载等功能
"""
import json
from flask import Blueprint, render_template, request, jsonify, send_file
from io import BytesIO
from database.models import ArticleModel
from services.ppt_service import PPTService
from services.auth_service import login_required, get_current_user, is_admin

ppt_bp = Blueprint("ppt", __name__)


@ppt_bp.route("/ppt")
@login_required
def ppt_page():
    """PPT 生成页"""
    return render_template("ppt.html")


@ppt_bp.route("/api/ppt/templates", methods=["GET"])
@login_required
def api_ppt_templates():
    """获取预置 PPT 模板列表"""
    return jsonify({"code": 200, "data": PPTService.get_templates()})


@ppt_bp.route("/api/ppt/outline", methods=["POST"])
@login_required
def api_ppt_outline():
    """基于主题生成 PPT 大纲"""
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
        svc = PPTService()
        chunks = svc.retrieve_context(topic, top_k=top_k, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)

        if not chunks:
            return jsonify({"code": 400, "msg": "知识库中未找到相关内容，请先录入知识"})

        result = svc.generate_outline(topic, chunks)

        return jsonify({
            "code": 200,
            "data": {
                "topic": topic,
                "outline_json": result["outline_json"],
                "outline_text": json.dumps(result["outline_json"], ensure_ascii=False, indent=2),
                "reasoning": result["reasoning"],
                "chunks": chunks
            }
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@ppt_bp.route("/api/ppt/generate", methods=["POST"])
@login_required
def api_ppt_generate():
    """基于大纲生成 PPT 文件"""
    data = request.get_json(force=True)
    topic = data.get("topic", "").strip()
    outline_json = data.get("outline_json")
    template = data.get("template", "business_blue")
    top_k = int(data.get("top_k", 8))
    title = data.get("title", "").strip() or topic
    group_id = data.get("group_id")
    kb_ids = data.get("kb_ids")
    if kb_ids is not None:
        kb_ids = [int(x) for x in kb_ids if x] if isinstance(kb_ids, list) else [int(kb_ids)] if kb_ids else None

    if not topic or not outline_json:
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
        svc = PPTService()
        # 重新检索素材用于保存
        chunks = svc.retrieve_context(topic, top_k=top_k, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)

        # 生成 PPT 文件
        ppt_bytes = svc.generate_ppt(topic, outline_json, template)

        # 保存到数据库（复用 articles 表，标记类型为 ppt）
        aid = ArticleModel.insert(
            title=title,
            topic=topic,
            outline=json.dumps(outline_json, ensure_ascii=False),
            content="[PPT] 已生成演示文稿",
            retrieved_chunks=chunks,
            model_name=svc.llm_svc.model,
            status="ppt",
            user_id=user_id,
            group_id=group_id
        )

        return jsonify({
            "code": 200,
            "data": {
                "id": aid,
                "title": title,
                "topic": topic,
                "template": template,
                "slide_count": len(outline_json.get("slides", []))
            }
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@ppt_bp.route("/api/ppt/preview/<int:aid>", methods=["GET"])
@login_required
def api_ppt_preview(aid):
    """获取 PPT 预览数据"""
    try:
        item = ArticleModel.get_by_id(aid)
        if item is None:
            return jsonify({"code": 404, "msg": "PPT 不存在"})
        # 普通用户只能预览自己的
        user = get_current_user()
        if not is_admin() and item.get("user_id") != user["id"]:
            return jsonify({"code": 403, "msg": "无权查看此 PPT"})

        outline = item.get("outline", "{}")
        try:
            outline_json = json.loads(outline)
        except Exception:
            outline_json = {}

        return jsonify({
            "code": 200,
            "data": {
                "id": item["id"],
                "title": item["title"],
                "topic": item["topic"],
                "slides": outline_json.get("slides", []),
                "created_at": item["created_at"]
            }
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@ppt_bp.route("/api/ppt/download/<int:aid>", methods=["GET"])
@login_required
def api_ppt_download(aid):
    """下载 PPT 文件"""
    try:
        item = ArticleModel.get_by_id(aid)
        if item is None:
            return jsonify({"code": 404, "msg": "PPT 不存在"})

        user = get_current_user()
        if not is_admin() and item.get("user_id") != user["id"]:
            return jsonify({"code": 403, "msg": "无权下载此 PPT"})

        outline = item.get("outline", "{}")
        try:
            outline_json = json.loads(outline)
        except Exception:
            outline_json = {}

        # 重新生成 PPT 文件（使用保存的大纲）
        svc = PPTService()
        ppt_bytes = svc.generate_ppt(item["topic"], outline_json, "business_blue")

        return send_file(
            BytesIO(ppt_bytes),
            mimetype="application/vnd.openxmlformats-officedocument.presentationml.presentation",
            as_attachment=True,
            download_name=f"{item['title']}.pptx"
        )
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})
