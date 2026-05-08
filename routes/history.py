# -*- coding: utf-8 -*-
"""
历史记录路由
提供历史对话列表、会话详情、删除等功能
支持用户隔离
"""
from flask import Blueprint, render_template, request, jsonify
from database.models import HistoryModel
from services.auth_service import login_required, get_current_user, is_admin

history_bp = Blueprint("history", __name__)


@history_bp.route("/history")
@login_required
def history_page():
    """历史记录页"""
    return render_template("history.html")


@history_bp.route("/api/history", methods=["GET"])
@login_required
def api_history_list():
    """获取历史记录列表（按会话聚合）"""
    try:
        user = get_current_user()
        user_id = user["id"] if not is_admin() else None
        sessions = HistoryModel.get_sessions(user_id=user_id)
        return jsonify({"code": 200, "data": sessions})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@history_bp.route("/api/history/<session_id>", methods=["GET"])
@login_required
def api_history_detail(session_id):
    """获取某个会话的详细对话"""
    try:
        items = HistoryModel.get_by_session(session_id, limit=100)
        return jsonify({"code": 200, "data": items})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@history_bp.route("/api/history/<int:hid>", methods=["DELETE"])
@login_required
def api_history_delete(hid):
    """删除单条记录"""
    try:
        HistoryModel.delete_by_id(hid)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@history_bp.route("/api/history/clear", methods=["POST"])
@login_required
def api_history_clear():
    """清空历史（仅清空自己的）"""
    try:
        user = get_current_user()
        user_id = user["id"] if not is_admin() else None
        HistoryModel.delete_all(user_id=user_id)
        return jsonify({"code": 200, "msg": "历史记录已清空"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})
