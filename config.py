# -*- coding: utf-8 -*-
"""
系统全局配置文件
所有敏感配置优先从环境变量读取，其次使用默认值
"""
import os

# ==================== Flask 配置 ====================
FLASK_HOST = os.getenv("FLASK_HOST", "0.0.0.0")
FLASK_PORT = int(os.getenv("FLASK_PORT", "5000"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "True").lower() == "true"
SECRET_KEY = os.getenv("SECRET_KEY", "llmwiki-secret-key-change-me")

# ==================== 数据库配置 ====================
DATABASE_PATH = os.getenv("DATABASE_PATH", os.path.join(os.path.dirname(os.path.abspath(__file__)), "llmwiki.db"))

# ==================== 大模型 API 配置 ====================
# 默认使用用户提供的 MiniMax 配置，可在系统参数页修改
DEFAULT_LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://*/v1")
DEFAULT_LLM_API_KEY = os.getenv("LLM_API_KEY", "*")
DEFAULT_LLM_MODEL = os.getenv("LLM_MODEL", "*")

# Embedding 接口配置（兼容 OpenAI 格式）
DEFAULT_EMB_BASE_URL = os.getenv("EMB_BASE_URL", "*")
DEFAULT_EMB_API_KEY = os.getenv("EMB_API_KEY", "*")
DEFAULT_EMB_MODEL = os.getenv("EMB_MODEL", "text-embedding-3-small")

# ==================== 文本分块默认参数 ====================
DEFAULT_CHUNK_SIZE = int(os.getenv("DEFAULT_CHUNK_SIZE", "500"))
DEFAULT_CHUNK_OVERLAP = int(os.getenv("DEFAULT_CHUNK_OVERLAP", "50"))

# ==================== RAG 检索参数 ====================
DEFAULT_TOP_K = int(os.getenv("DEFAULT_TOP_K", "5"))
DEFAULT_SIMILARITY_THRESHOLD = float(os.getenv("DEFAULT_SIMILARITY_THRESHOLD", "0.35"))

# ==================== 上传配置 ====================
UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads"))
MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16MB
ALLOWED_EXTENSIONS = {"txt", "md", "zip"}

# ==================== 系统提示词 ====================
SYSTEM_PROMPT_TEMPLATE = """你是一个基于私有知识库的专业问答助手。请严格根据以下提供的知识库内容回答用户问题。

【重要规则】
1. 你只能基于下面提供的知识库片段进行回答，禁止编造、猜测或引用外部知识。
2. 如果知识库中没有足够的信息回答问题，请明确告知用户："根据当前知识库内容，我无法找到相关信息来回答您的问题。"
3. 回答要专业、准确、条理清晰，必要时可分点说明。
4. 如果知识库片段中有矛盾之处，请指出并选择最可靠的信息回答。

【知识库内容】
{context}

【用户问题】
{question}

请基于以上知识库内容，用中文给出专业回答："""
