# -*- coding: utf-8 -*-
"""
管理员路由
提供用户管理、分组管理功能（仅 admin 可访问）
"""
from flask import Blueprint, render_template, request, jsonify
from services.auth_service import admin_required, hash_password
from database.models import UserModel, GroupModel

admin_bp = Blueprint("admin", __name__)


# ========== 页面路由 ==========

@admin_bp.route("/admin/users")
@admin_required
def admin_users_page():
    """用户管理页面"""
    return render_template("admin_users.html")


@admin_bp.route("/admin/groups")
@admin_required
def admin_groups_page():
    """分组管理页面"""
    return render_template("admin_groups.html")


# ========== 用户管理 API ==========

@admin_bp.route("/api/admin/users", methods=["GET"])
@admin_required
def api_user_list():
    """获取用户列表"""
    try:
        users = UserModel.get_all(limit=1000)
        # 补充每个用户的分组信息
        for u in users:
            u["groups"] = GroupModel.get_user_groups(u["id"])
        return jsonify({"code": 200, "data": users})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@admin_bp.route("/api/admin/users", methods=["POST"])
@admin_required
def api_user_create():
    """创建用户（指定分组）"""
    data = request.get_json(force=True)
    username = data.get("username", "").strip()
    password = data.get("password", "").strip()
    role = data.get("role", "user").strip()
    group_ids = data.get("group_ids", [])

    if not username or not password:
        return jsonify({"code": 400, "msg": "用户名和密码不能为空"})
    if role not in ("admin", "user"):
        return jsonify({"code": 400, "msg": "角色必须是 admin 或 user"})

    # 检查用户名是否已存在
    existing = UserModel.get_by_username(username)
    if existing:
        return jsonify({"code": 400, "msg": "用户名已存在"})

    try:
        uid = UserModel.insert(username, hash_password(password), role)
        # 关联分组
        for gid in group_ids:
            GroupModel.add_user_to_group(uid, gid)
        return jsonify({"code": 200, "msg": "用户创建成功", "data": {"id": uid}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@admin_bp.route("/api/admin/users/<int:uid>", methods=["DELETE"])
@admin_required
def api_user_delete(uid):
    """删除用户"""
    try:
        # 不能删除自己
        from flask import session
        if uid == session.get("user_id"):
            return jsonify({"code": 400, "msg": "不能删除当前登录用户"})
        UserModel.delete_by_id(uid)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@admin_bp.route("/api/admin/users/<int:uid>/password", methods=["POST"])
@admin_required
def api_user_reset_password(uid):
    """重置用户密码"""
    data = request.get_json(force=True)
    new_password = data.get("password", "").strip()
    if not new_password:
        return jsonify({"code": 400, "msg": "新密码不能为空"})
    try:
        UserModel.update_password(uid, hash_password(new_password))
        return jsonify({"code": 200, "msg": "密码重置成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@admin_bp.route("/api/admin/users/<int:uid>/groups", methods=["POST"])
@admin_required
def api_user_set_groups(uid):
    """设置用户所属分组"""
    data = request.get_json(force=True)
    group_ids = data.get("group_ids", [])
    try:
        # 先清除旧关联
        current_groups = GroupModel.get_user_groups(uid)
        for g in current_groups:
            GroupModel.remove_user_from_group(uid, g["id"])
        # 添加新关联
        for gid in group_ids:
            GroupModel.add_user_to_group(uid, gid)
        return jsonify({"code": 200, "msg": "分组设置成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


# ========== 分组管理 API ==========

@admin_bp.route("/api/admin/groups", methods=["GET"])
@admin_required
def api_group_list():
    """获取分组列表"""
    try:
        groups = GroupModel.get_all()
        # 补充每个分组的用户数
        for g in groups:
            g["user_count"] = len(GroupModel.get_group_users(g["id"]))
        return jsonify({"code": 200, "data": groups})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@admin_bp.route("/api/admin/groups", methods=["POST"])
@admin_required
def api_group_create():
    """创建分组"""
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    description = data.get("description", "").strip()
    if not name:
        return jsonify({"code": 400, "msg": "分组名称不能为空"})
    try:
        gid = GroupModel.insert(name, description)
        return jsonify({"code": 200, "msg": "分组创建成功", "data": {"id": gid}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@admin_bp.route("/api/admin/groups/<int:gid>", methods=["DELETE"])
@admin_required
def api_group_delete(gid):
    """删除分组"""
    try:
        GroupModel.delete_by_id(gid)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})
