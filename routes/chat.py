# -*- coding: utf-8 -*-
"""
智能问答路由
提供页面渲染、非流式问答、流式问答 SSE 接口
"""
import uuid
import json
from flask import Blueprint, render_template, request, jsonify, Response, stream_with_context, session as flask_session
from database.models import HistoryModel, KnowledgeBaseModel
from services.rag_service import RAGService
from services.auth_service import login_required, get_current_user, is_admin

chat_bp = Blueprint("chat", __name__)


@chat_bp.route("/")
@login_required
def index():
    """智能问答首页"""
    return render_template("index.html")


@chat_bp.route("/api/chat", methods=["POST"])
@login_required
def api_chat():
    """非流式问答接口"""
    data = request.get_json(force=True)
    question = data.get("question", "").strip()
    session_id = data.get("session_id", "").strip() or str(uuid.uuid4())

    if not question:
        return jsonify({"code": 400, "msg": "问题不能为空"})

    user = get_current_user()
    group_ids = user.get("group_ids", []) if user else None
    admin = is_admin()
    user_id = user["id"] if user else None

    # 知识库过滤
    kb_ids = None
    if data.get("kb_ids"):
        try:
            kb_ids = [int(x) for x in data.get("kb_ids")]
            # 验证权限
            accessible = KnowledgeBaseModel.get_accessible_kb_ids(user_id=user_id, is_admin=admin)
            kb_ids = [k for k in kb_ids if k in accessible]
        except Exception:
            kb_ids = None

    try:
        rag = RAGService()
        result = rag.ask(question, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids)

        # 保存历史记录
        HistoryModel.insert(
            session_id=session_id,
            question=question,
            answer=result["answer"],
            reasoning=result["reasoning"],
            retrieved_chunks=result["chunks"],
            model_name=result.get("model"),
            user_id=user_id
        )

        return jsonify({
            "code": 200,
            "data": {
                "session_id": session_id,
                "answer": result["answer"],
                "reasoning": result["reasoning"],
                "chunks": result["chunks"],
                "has_knowledge": result["has_knowledge"]
            }
        })
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@chat_bp.route("/api/chat/stream", methods=["POST"])
@login_required
def api_chat_stream():
    """流式问答 SSE 接口"""
    data = request.get_json(force=True)
    question = data.get("question", "").strip()
    session_id = data.get("session_id", "").strip() or str(uuid.uuid4())

    if not question:
        def err_gen():
            yield "data: " + json.dumps({"type": "error", "msg": "问题不能为空"}, ensure_ascii=False) + "\n\n"
        return Response(err_gen(), mimetype="text/event-stream")

    user = get_current_user()
    group_ids = user.get("group_ids", []) if user else None
    admin = is_admin()
    user_id = user["id"] if user else None

    # 知识库过滤
    kb_ids = None
    if data.get("kb_ids"):
        try:
            kb_ids = [int(x) for x in data.get("kb_ids")]
            accessible = KnowledgeBaseModel.get_accessible_kb_ids(user_id=user_id, is_admin=admin)
            kb_ids = [k for k in kb_ids if k in accessible]
        except Exception:
            kb_ids = None

    def generate():
        rag = RAGService()
        reasoning_acc = ""
        answer_acc = ""
        chunks_acc = []

        try:
            for item in rag.ask_stream(question, group_ids=group_ids, is_admin=admin, kb_ids=kb_ids):
                if item.get("done"):
                    answer_acc = item.get("answer", "")
                    reasoning_acc = item.get("reasoning", "")
                    yield "data: " + json.dumps({"type": "done", "answer": answer_acc, "reasoning": reasoning_acc}, ensure_ascii=False) + "\n\n"
                    # 保存历史
                    HistoryModel.insert(
                        session_id=session_id,
                        question=question,
                        answer=answer_acc,
                        reasoning=reasoning_acc,
                        retrieved_chunks=chunks_acc,
                        model_name=rag.cfg.get("llm_model"),
                        user_id=user_id
                    )
                elif item.get("type") == "retrieval":
                    chunks_acc = item.get("chunks", [])
                    yield "data: " + json.dumps({"type": "retrieval", "chunks": chunks_acc}, ensure_ascii=False) + "\n\n"
                elif item.get("type") == "reasoning":
                    reasoning_acc += item.get("delta", "")
                    yield "data: " + json.dumps({"type": "reasoning", "delta": item.get("delta", "")}, ensure_ascii=False) + "\n\n"
                elif item.get("type") == "content":
                    answer_acc += item.get("delta", "")
                    yield "data: " + json.dumps({"type": "content", "delta": item.get("delta", "")}, ensure_ascii=False) + "\n\n"
        except Exception as e:
            yield "data: " + json.dumps({"type": "error", "msg": str(e)}, ensure_ascii=False) + "\n\n"

    return Response(stream_with_context(generate()), mimetype="text/event-stream")
