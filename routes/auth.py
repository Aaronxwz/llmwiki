# -*- coding: utf-8 -*-
"""
用户认证路由
提供登录、登出页面及接口
"""
from flask import Blueprint, render_template, request, jsonify, session, redirect, url_for
from services.auth_service import (
    hash_password, verify_password, login_user, logout_user,
    get_current_user, is_admin, login_required
)
from database.models import UserModel, GroupModel

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET"])
def login_page():
    """登录页面"""
    if "user_id" in session:
        return redirect(url_for("chat.index"))
    return render_template("login.html")


@auth_bp.route("/api/login", methods=["POST"])
def api_login():
    """登录接口"""
    data = request.get_json(force=True)
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()

    if not username or not password:
        return jsonify({"code": 400, "msg": "用户名和密码不能为空"})

    user = UserModel.get_by_username(username)
    if not user or not verify_password(password, user["password_hash"]):
        return jsonify({"code": 401, "msg": "用户名或密码错误"})

    login_user(user["id"], user["username"], user["role"])
    return jsonify({
        "code": 200,
        "msg": "登录成功",
        "data": {
            "user_id": user["id"],
            "username": user["username"],
            "role": user["role"]
        }
    })


@auth_bp.route("/api/logout", methods=["POST"])
def api_logout():
    """登出接口"""
    logout_user()
    return jsonify({"code": 200, "msg": "登出成功"})


@auth_bp.route("/api/me", methods=["GET"])
def api_me():
    """获取当前登录用户信息"""
    user = get_current_user()
    if not user:
        return jsonify({"code": 401, "msg": "未登录"})
    return jsonify({
        "code": 200,
        "data": {
            "user_id": user["id"],
            "username": user["username"],
            "role": user["role"],
            "groups": user.get("groups", [])
        }
    })


@auth_bp.route("/profile")
@login_required
def profile_page():
    """个人资料页"""
    return render_template("profile.html")


@auth_bp.route("/api/profile/password", methods=["POST"])
@login_required
def api_change_password():
    """修改当前用户密码"""
    data = request.get_json(force=True)
    old_password = data.get("old_password", "").strip()
    new_password = data.get("new_password", "").strip()

    if not old_password or not new_password:
        return jsonify({"code": 400, "msg": "原密码和新密码不能为空"})

    if len(new_password) < 6:
        return jsonify({"code": 400, "msg": "新密码至少6位"})

    user = get_current_user()
    db_user = UserModel.get_by_username(user["username"])
    if not db_user or not verify_password(old_password, db_user["password_hash"]):
        return jsonify({"code": 401, "msg": "原密码错误"})

    UserModel.update_password(db_user["id"], hash_password(new_password))
    return jsonify({"code": 200, "msg": "密码修改成功，请重新登录"})
