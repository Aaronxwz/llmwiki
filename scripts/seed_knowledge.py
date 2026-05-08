# -*- coding: utf-8 -*-
"""批量创建测试知识库数据"""
import requests, json, sys

BASE = "http://127.0.0.1:5000"
SESSION = requests.Session()

# 登录
r = SESSION.post(f"{BASE}/api/login", json={"username": "admin", "password": "admin123"})
assert r.json()["code"] == 200, "登录失败"

KNOWLEDGE_DATA = {
    9: [  # 产品文档
        {"title": "系统概述", "content": "LLMWiki 是一个基于 Flask 框架构建的私有知识库问答系统。系统支持多用户权限管理、知识库分组隔离、RAG 检索增强生成、文章与 PPT 智能生成等功能。核心技术栈包括 Flask、SQLite、OpenAI 兼容 API、python-docx 和 python-pptx。"},
        {"title": "多知识库管理", "content": "系统支持创建多个知识库，每个知识库可设置不同的分享权限：私有（仅创建者可见）、全员共享（所有用户可见）、指定共享（仅特定用户可见）。知识库之间数据完全隔离，支持 ZIP 批量导入和导出。"},
        {"title": "RAG 检索流程", "content": "用户提问时，系统首先将问题通过 Embedding 模型转换为向量，然后与知识库中所有知识片段的向量计算余弦相似度，召回 top_k 个最相关的片段。检索到的片段作为上下文拼接到系统提示词中，再调用大模型生成回答。"},
        {"title": "文章生成功能", "content": "文章生成采用三步向导：第一步输入主题并检索知识库素材；第二步 AI 生成并展示文章大纲，用户可手动编辑；第三步基于大纲和素材生成完整文章，支持 Markdown 格式预览和 Word 文档下载。"},
        {"title": "PPT 生成功能", "content": "PPT 生成支持多种预设模板风格（商务蓝、科技黑、清新绿、简约白）。系统根据主题检索知识库素材，生成 JSON 格式的大纲，用户确认后生成 .pptx 文件。每页幻灯片包含标题、要点列表和详细说明。"},
    ],
    10: [  # 技术规范
        {"title": "数据库设计", "content": "系统使用 SQLite 作为数据存储，核心表包括：users（用户表）、groups（分组表）、user_groups（用户分组关联表）、knowledge_bases（知识库表）、knowledge_base_shares（知识库分享关联表）、knowledge（知识片段表）、articles（文章表）、chat_history（聊天历史表）、sys_config（系统配置表）、llm_models（大模型配置表）。所有表在应用启动时自动初始化。"},
        {"title": "Embedding 服务接口", "content": "系统通过 OpenAI 兼容的 Embedding API 将文本转换为向量。调用接口为 POST /v1/embeddings，请求体包含 model 和 input 字段。返回的 embedding 数组使用 pickle 序列化后存入 SQLite BLOB 字段。余弦相似度计算公式为：dot(a,b) / (norm(a) * norm(b))。"},
        {"title": "权限模型设计", "content": "系统采用 RBAC 权限模型：admin 角色拥有所有权限；普通用户只能访问自己的知识库、全员共享的知识库以及被指定共享给自己的知识库。每个路由通过 @login_required 和 @admin_required 装饰器控制访问权限。"},
        {"title": "API 响应规范", "content": "所有 API 统一返回 JSON 格式：{code: 200/400/403/404/500, msg: '描述信息', data: {...}}。成功时 code 为 200，失败时返回对应错误码和错误信息。流式聊天接口使用 SSE 格式，每条消息前缀 data: 。"},
        {"title": "LLM 服务封装", "content": "LLMService 类封装了 OpenAI 兼容 API 的调用，支持非流式和流式两种模式。支持通过 extra_params 字段传递任意额外参数（如 temperature、max_tokens、top_p 等）。系统支持配置多个大模型，通过 llm_models 表管理，统一使用默认模型进行所有 LLM 操作。"},
    ],
    11: [  # 销售话术
        {"title": "产品价值主张", "content": "LLMWiki 帮助企业构建私有知识库，实现基于内部文档的智能问答。核心价值包括：1）知识沉淀：将分散的文档集中管理；2）效率提升：员工可快速获取准确答案；3）安全可控：数据完全私有化部署，权限精细管理；4）成本节约：减少重复培训和人工客服成本。"},
        {"title": "客户常见异议处理", "content": "异议一：部署成本高。回应：LLMWiki 是轻量级 Flask 应用，单服务器即可运行，无需额外购买昂贵的向量数据库。异议二：需要标注数据。回应：系统支持直接上传文档自动切分和向量化，无需人工标注。异议三：数据安全。回应：所有数据存储在本地 SQLite，支持私有网络部署，完全隔离公网。"},
        {"title": "竞品对比话术", "content": "与通用 ChatGPT 相比：LLMWiki 基于企业私有知识回答，不会编造信息；支持多用户权限隔离；可溯源到具体知识片段。与其他知识库产品相比：开源可定制；支持多模型管理；一键生成文章和 PPT；支持 ZIP 批量导入导出。"},
        {"title": "定价策略", "content": "基础版：免费开源，支持单机部署，适合小型团队。企业版：提供多节点部署、SSO 集成、审计日志、专属技术支持。定制开发：根据企业需求定制功能模块和 UI 风格。建议从基础版试用开始，验证效果后再升级到企业版。"},
    ],
    12: [  # HR制度
        {"title": "请假制度", "content": "员工请假需提前在 OA 系统提交申请。病假需提供医院证明。年假：入职满 1 年享 5 天，满 3 年享 10 天，满 5 年享 15 天。事假原则上每年不超过 10 天。婚假 10 天，产假 158 天，陪产假 15 天。所有请假需直属领导审批，超过 3 天需部门总监审批。"},
        {"title": "绩效考核", "content": "公司实行季度绩效考核制度。考核维度包括：工作成果（40%）、工作态度（20%）、团队协作（20%）、创新能力（20%）。考核等级分为 S/A/B/C/D 五档，S 级绩效奖金系数 1.5，A 级 1.2，B 级 1.0，C 级 0.8，D 级 0.5。连续两次 D 级启动绩效改进计划。"},
        {"title": "薪酬福利", "content": "公司薪酬结构：基本工资 + 绩效奖金 + 项目奖金 + 年终奖。五险一金按当地最高比例缴纳。补充福利：商业医疗保险、年度体检、节日礼金、生日礼金、下午茶、团建经费。技术岗位额外享有学习基金，每年 3000 元用于购买技术书籍或参加培训。"},
        {"title": "入职流程", "content": "新员工入职流程：1）HR 发送 offer 并确认入职时间；2）入职前一天准备工位和设备；3）入职当天签署劳动合同和保密协议；4）IT 配置邮箱、OA、开发环境账号；5）部门负责人进行业务介绍和导师分配；6）HR 进行公司制度和福利讲解；7）试用期满前 1 周进行转正评估。"},
    ],
    6: [  # 向原有测试知识库补充内容
        {"title": "系统架构图说明", "content": "LLMWiki 采用前后端分离架构。后端使用 Flask Blueprint 组织路由模块：auth（认证）、chat（聊天）、knowledge（知识库）、article（文章）、ppt（PPT）、config（配置）、admin（管理）。前端使用 Jinja2 模板引擎渲染 HTML，配合原生 JavaScript 交互。数据层使用 SQLite，通过自定义 Model 类封装 CRUD 操作。"},
    ],
    7: [  # 向原有共享知识库补充内容
        {"title": "系统使用指南", "content": "欢迎使用 LLMWiki！使用步骤：1）登录系统；2）在知识库页面创建知识库并上传文档；3）在问答页面输入问题，系统会自动检索相关知识并生成回答；4）使用文章/PPT 生成功能基于知识库内容快速产出文档。管理员可在配置页面设置大模型参数和系统提示词模板。"},
    ],
}

for kb_id, items in KNOWLEDGE_DATA.items():
    for item in items:
        r = SESSION.post(
            f"{BASE}/api/knowledge",
            json={"title": item["title"], "content": item["content"], "kb_id": kb_id, "source_type": "manual"}
        )
        resp = r.json()
        if resp["code"] != 200:
            print(f"[FAIL] KB:{kb_id} {item['title']} - {resp.get('msg')}")
        else:
            print(f"[OK] KB:{kb_id} {item['title']} -> ID:{resp.get('data',{}).get('id')}")

print("\n完成！")
