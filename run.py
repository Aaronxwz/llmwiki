#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LLM Wiki 一键启动脚本
"""
from app import app
from config import FLASK_HOST, FLASK_PORT, FLASK_DEBUG

if __name__ == "__main__":
    print("=" * 50)
    print("  LLM Wiki 私有知识库问答系统启动中...")
    print(f"  访问地址: http://{FLASK_HOST}:{FLASK_PORT}")
    print("=" * 50)
    app.run(host=FLASK_HOST, port=FLASK_PORT, debug=FLASK_DEBUG)
