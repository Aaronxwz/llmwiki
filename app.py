# -*- coding: utf-8 -*-
"""
LLM Wiki - Flask 主程序入口
注册蓝图、初始化数据库、配置全局参数
"""
import os
from flask import Flask
from config import (
    DATABASE_PATH, SECRET_KEY, UPLOAD_FOLDER, MAX_CONTENT_LENGTH,
    ALLOWED_EXTENSIONS, FLASK_DEBUG
)
from database.db import init_db, close_db
from routes import chat_bp, knowledge_bp, history_bp, config_bp, article_bp, auth_bp, admin_bp, ppt_bp


def create_app():
    """应用工厂函数"""
    app = Flask(
        __name__,
        template_folder="templates",
        static_folder="static"
    )

    # 加载配置
    app.config["SECRET_KEY"] = SECRET_KEY
    app.config["DATABASE_PATH"] = DATABASE_PATH
    app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
    app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
    app.config["ALLOWED_EXTENSIONS"] = ALLOWED_EXTENSIONS

    # Session 配置（持久化登录）
    app.config["SESSION_TYPE"] = "filesystem"
    app.config["PERMANENT_SESSION_LIFETIME"] = 86400  # 24小时

    # 初始化数据库（在第一次请求前创建表）
    with app.app_context():
        init_db(app)

    # 注册蓝图
    app.register_blueprint(chat_bp)
    app.register_blueprint(knowledge_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(config_bp)
    app.register_blueprint(article_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(ppt_bp)

    # 请求结束后关闭数据库连接
    app.teardown_appcontext(close_db)

    # 全局上下文处理器：注入当前用户信息到所有模板
    @app.context_processor
    def inject_user():
        from services.auth_service import get_current_user
        return dict(current_user=get_current_user())

    # 健康检查
    @app.route("/health")
    def health():
        return {"status": "ok", "service": "llmwiki"}

    return app


# 创建全局应用实例
app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5002, debug=FLASK_DEBUG)
