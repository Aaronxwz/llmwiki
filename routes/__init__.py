# -*- coding: utf-8 -*-
"""路由模块"""
from .chat import chat_bp
from .knowledge import knowledge_bp
from .history import history_bp
from .config_routes import config_bp
from .article import article_bp
from .auth import auth_bp
from .admin import admin_bp
from .ppt import ppt_bp

__all__ = ["chat_bp", "knowledge_bp", "history_bp", "config_bp", "article_bp", "auth_bp", "admin_bp", "ppt_bp"]
