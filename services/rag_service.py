# -*- coding: utf-8 -*-
"""
RAG（检索增强生成）核心服务
整合 Embedding、相似度检索、Prompt 构造、LLM 调用全流程
"""
from database.models import KnowledgeModel, ConfigModel
from services.embedding_service import EmbeddingService
from services.llm_service import LLMService


class RAGService:
    """RAG 核心服务"""

    def __init__(self):
        self.cfg = ConfigModel.get()
        self.embedding_svc = EmbeddingService(
            base_url=self.cfg["emb_base_url"],
            api_key=self.cfg["emb_api_key"],
            model=self.cfg["emb_model"]
        )
        self.llm_svc = LLMService.from_default()

    def _retrieve(self, question: str, top_k: int = 5, threshold: float = 0.7, group_ids=None, is_admin=False, kb_ids=None) -> list:
        """
        语义检索：将问题转向量，与知识库中所有向量计算余弦相似度，返回最相关的 top_k 条
        支持按分组过滤（管理员可看全部，普通用户只能看自己分组+共享的内容）
        支持按知识库过滤（kb_ids）
        """
        q_emb = self.embedding_svc.embed_text(question)
        all_knowledge = KnowledgeModel.get_all_with_embeddings(
            group_ids=group_ids, is_admin=is_admin, kb_ids=kb_ids
        )
        scored = []
        for item in all_knowledge:
            if item["embedding"] is None:
                continue
            sim = EmbeddingService.cosine_similarity(q_emb, item["embedding"])
            if sim >= threshold:
                scored.append({
                    "id": item["id"],
                    "title": item["title"],
                    "content": item["content"],
                    "score": round(sim, 4)
                })
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def build_prompt(self, question: str, chunks: list) -> str:
        """根据检索到的知识片段构造 Prompt"""
        if not chunks:
            context = "（知识库中无相关内容）"
        else:
            context_parts = []
            for i, c in enumerate(chunks, 1):
                context_parts.append(f"【片段{i}】{c['content']}（相关度: {c['score']}）")
            context = "\n\n".join(context_parts)

        system_prompt = self.cfg.get("system_prompt", "")
        if not system_prompt:
            system_prompt = "你是一个基于私有知识库的专业问答助手。请严格根据提供的知识库内容回答用户问题。"
        # 替换模板变量
        prompt = system_prompt.replace("{context}", context).replace("{question}", question)
        return prompt

    def ask(self, question: str, group_ids=None, is_admin=False, kb_ids=None) -> dict:
        """
        非流式问答入口
        :return: {
            "question": "...",
            "answer": "...",
            "reasoning": "...",
            "chunks": [{"id":..., "title":..., "content":..., "score":...}],
            "has_knowledge": True/False
        }
        """
        top_k = self.cfg.get("top_k", 5)
        threshold = self.cfg.get("similarity_threshold", 0.7)
        chunks = self._retrieve(question, top_k=top_k, threshold=threshold, group_ids=group_ids, is_admin=is_admin, kb_ids=kb_ids)

        has_knowledge = len(chunks) > 0
        prompt = self.build_prompt(question, chunks)

        result = self.llm_svc.chat(
            system_prompt=prompt,
            user_prompt=question,
            temperature=0.3
        )

        return {
            "question": question,
            "answer": result["answer"],
            "reasoning": result["reasoning"],
            "chunks": chunks,
            "has_knowledge": has_knowledge,
            "model": result["model"]
        }

    def ask_stream(self, question: str, group_ids=None, is_admin=False, kb_ids=None):
        """
        流式问答入口
        yield 的数据结构与 LLMService.chat_stream 一致
        开头会额外 yield 检索到的知识片段信息
        """
        top_k = self.cfg.get("top_k", 5)
        threshold = self.cfg.get("similarity_threshold", 0.7)
        chunks = self._retrieve(question, top_k=top_k, threshold=threshold, group_ids=group_ids, is_admin=is_admin, kb_ids=kb_ids)

        yield {"type": "retrieval", "chunks": chunks, "done": False}

        prompt = self.build_prompt(question, chunks)
        for item in self.llm_svc.chat_stream(
            system_prompt=prompt,
            user_prompt=question,
            temperature=0.3
        ):
            yield item
