# -*- coding: utf-8 -*-
"""
用户认证与权限服务
提供登录校验、密码哈希、权限装饰器
"""
import functools
from flask import session, jsonify, redirect, url_for, request
from werkzeug.security import generate_password_hash, check_password_hash
from database.models import UserModel, GroupModel


def hash_password(password):
    """密码哈希"""
    return generate_password_hash(password)


def verify_password(password, password_hash):
    """校验密码"""
    return check_password_hash(password_hash, password)


def login_user(user_id, username, role):
    """将用户信息写入 session"""
    session["user_id"] = user_id
    session["username"] = username
    session["role"] = role


def logout_user():
    """清除 session"""
    session.clear()


def get_current_user():
    """获取当前登录用户信息"""
    uid = session.get("user_id")
    if not uid:
        return None
    user = UserModel.get_by_id(uid)
    if user:
        user["groups"] = GroupModel.get_user_groups(uid)
        user["group_ids"] = [g["id"] for g in user["groups"]]
    return user


def is_admin():
    """判断当前用户是否为管理员"""
    return session.get("role") == "admin"


# ========== 装饰器 ==========

def login_required(f):
    """登录校验装饰器（用于 API 路由）"""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"code": 401, "msg": "请先登录"}), 401
            return redirect(url_for("auth.login_page"))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    """管理员权限装饰器（用于 API 路由）"""
    @functools.wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"code": 401, "msg": "请先登录"}), 401
            return redirect(url_for("auth.login_page"))
        if session.get("role") != "admin":
            if request.is_json or request.path.startswith("/api/"):
                return jsonify({"code": 403, "msg": "权限不足，需要管理员权限"}), 403
            return jsonify({"code": 403, "msg": "权限不足"}), 403
        return f(*args, **kwargs)
    return decorated_function
