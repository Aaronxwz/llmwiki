# -*- coding: utf-8 -*-
"""
系统参数配置路由
提供配置查看、修改、重置等功能
"""
from flask import Blueprint, render_template, request, jsonify
from database.models import ConfigModel, LLMModel
from services.auth_service import login_required, admin_required, get_current_user

config_bp = Blueprint("config", __name__)


@config_bp.route("/config")
@login_required
def config_page():
    """系统参数配置页"""
    return render_template("config.html")


@config_bp.route("/api/config", methods=["GET"])
@login_required
def api_config_get():
    """获取当前系统配置"""
    try:
        cfg = ConfigModel.get()
        if cfg is None:
            return jsonify({"code": 404, "msg": "配置不存在"})
        # 脱敏：隐藏 API Key 中间部分
        safe_cfg = dict(cfg)
        for key in ["llm_api_key", "emb_api_key"]:
            if safe_cfg.get(key):
                v = safe_cfg[key]
                if len(v) > 12:
                    safe_cfg[key] = v[:6] + "****" + v[-4:]
                else:
                    safe_cfg[key] = "****"
        return jsonify({"code": 200, "data": safe_cfg})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/config", methods=["POST"])
@admin_required
def api_config_update():
    """更新系统配置（仅管理员）"""
    data = request.get_json(force=True)
    # 过滤空值（前端脱敏后的 **** 不更新）
    update_data = {}
    for k, v in data.items():
        if v is not None and v != "" and v != "****":
            update_data[k] = v

    try:
        ConfigModel.update(update_data)
        return jsonify({"code": 200, "msg": "配置已更新"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/config/test_llm", methods=["POST"])
@admin_required
def api_config_test_llm():
    """测试大模型连通性"""
    from services.llm_service import LLMService
    data = request.get_json(force=True)
    try:
        svc = LLMService(
            base_url=data.get("llm_base_url"),
            api_key=data.get("llm_api_key"),
            model=data.get("llm_model")
        )
        result = svc.chat("你是一个测试助手", "请只回复一个字：通", temperature=0.1)
        return jsonify({"code": 200, "msg": "连接成功", "data": {"answer": result["answer"]}})
    except Exception as e:
        return jsonify({"code": 500, "msg": f"连接失败: {str(e)}"})


# ========== 多模型管理接口 ==========

def _mask_key(key):
    if key and len(key) > 12:
        return key[:6] + "****" + key[-4:]
    return "****" if key else ""


@config_bp.route("/api/llm_models", methods=["GET"])
@login_required
def api_llm_models_list():
    """获取大模型列表（普通用户仅能看到活跃模型，且脱敏API Key）"""
    try:
        user = get_current_user()
        is_admin_user = user.get("role") == "admin" if user else False
        if is_admin_user:
            items = LLMModel.get_all()
            for item in items:
                item["api_key_masked"] = _mask_key(item.get("api_key"))
        else:
            items = LLMModel.get_active()
            for item in items:
                item.pop("api_key", None)
        return jsonify({"code": 200, "data": {"items": items}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/llm_models", methods=["POST"])
@admin_required
def api_llm_models_create():
    """创建大模型配置（仅管理员）"""
    data = request.get_json(force=True)
    name = data.get("name", "").strip()
    base_url = data.get("base_url", "").strip()
    api_key = data.get("api_key", "").strip()
    model = data.get("model", "").strip()
    extra_params = data.get("extra_params")
    is_active = 1 if data.get("is_active", True) else 0
    is_default = 1 if data.get("is_default", False) else 0

    if not name or not base_url or not model:
        return jsonify({"code": 400, "msg": "名称、Base URL 和模型名称不能为空"})

    try:
        mid = LLMModel.insert(name, base_url, api_key, model, extra_params, is_active, is_default)
        return jsonify({"code": 200, "msg": "创建成功", "data": {"id": mid}})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/llm_models/<int:mid>", methods=["PUT"])
@admin_required
def api_llm_models_update(mid):
    """更新大模型配置（仅管理员）"""
    data = request.get_json(force=True)
    update_data = {}
    for k in ["name", "base_url", "api_key", "model", "extra_params", "is_active", "is_default"]:
        if k in data:
            if k in ["name", "base_url", "model"]:
                update_data[k] = data[k].strip()
            elif k == "api_key":
                v = data[k].strip()
                if v and v != "****":
                    update_data[k] = v
            elif k == "extra_params":
                update_data[k] = data[k]
            else:
                update_data[k] = data[k]

    if not update_data:
        return jsonify({"code": 400, "msg": "没有要更新的字段"})

    try:
        LLMModel.update(mid, update_data)
        return jsonify({"code": 200, "msg": "更新成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/llm_models/<int:mid>", methods=["DELETE"])
@admin_required
def api_llm_models_delete(mid):
    """删除大模型配置（仅管理员）"""
    try:
        LLMModel.delete_by_id(mid)
        return jsonify({"code": 200, "msg": "删除成功"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/llm_models/<int:mid>/default", methods=["POST"])
@admin_required
def api_llm_models_set_default(mid):
    """设置默认大模型（仅管理员）"""
    try:
        LLMModel.set_default(mid)
        return jsonify({"code": 200, "msg": "已设为默认模型"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/llm_models/<int:mid>/toggle", methods=["POST"])
@admin_required
def api_llm_models_toggle(mid):
    """切换大模型启用状态（仅管理员）"""
    data = request.get_json(force=True)
    is_active = 1 if data.get("is_active", True) else 0
    try:
        LLMModel.set_active(mid, is_active)
        return jsonify({"code": 200, "msg": "状态已更新"})
    except Exception as e:
        return jsonify({"code": 500, "msg": str(e)})


@config_bp.route("/api/llm_models/test", methods=["POST"])
@admin_required
def api_llm_models_test():
    """测试指定大模型连通性"""
    from services.llm_service import LLMService
    data = request.get_json(force=True)
    model_id = data.get("model_id")
    try:
        if model_id:
            svc = LLMService.from_model_id(model_id)
        else:
            extra_params = data.get("extra_params")
            svc = LLMService(
                base_url=data.get("base_url"),
                api_key=data.get("api_key"),
                model=data.get("model"),
                extra_params=extra_params
            )
        result = svc.chat("你是一个测试助手", "请只回复一个字：通", temperature=0.1)
        return jsonify({"code": 200, "msg": "连接成功", "data": {"answer": result["answer"], "model": svc.model}})
    except Exception as e:
        return jsonify({"code": 500, "msg": f"连接失败: {str(e)}"})
