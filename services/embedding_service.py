# -*- coding: utf-8 -*-
"""
Embedding 向量生成服务
优先调用兼容 OpenAI 格式的 Embedding API 生成文本向量
当外部 API 不可用时，自动降级为本地字符级 n-gram 向量（确保系统可运行）
向量以 BLOB 形式存入 SQLite
"""
import openai
import numpy as np
import hashlib


class EmbeddingService:
    """Embedding 服务"""

    DIM = 1024  # 本地 fallback 向量维度

    def __init__(self, base_url: str, api_key: str, model: str = "text-embedding-3-small"):
        self.client = openai.OpenAI(base_url=base_url, api_key=api_key)
        self.model = model
        self._use_local = False  # 当 API 失败时自动置为 True

    def _local_embed(self, text: str) -> list:
        """
        本地字符级 n-gram embedding fallback
        基于字符频率统计生成确定性向量，无需外部依赖
        """
        vec = np.zeros(self.DIM, dtype=np.float32)
        text = text.strip()
        if not text:
            return vec.tolist()
        # 字符 unigram + bigram 频率
        grams = list(text)
        for i in range(len(text) - 1):
            grams.append(text[i:i+2])
        for g in grams:
            idx = int(hashlib.md5(g.encode("utf-8")).hexdigest(), 16) % self.DIM
            vec[idx] += 1.0
        # L2 归一化
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec.tolist()

    def embed_text(self, text: str) -> list:
        """单条文本转向量"""
        if not text or not text.strip():
            return []
        if self._use_local:
            return self._local_embed(text)
        try:
            resp = self.client.embeddings.create(
                model=self.model,
                input=text.strip()
            )
            return resp.data[0].embedding
        except Exception as e:
            print(f"[Embedding API Error] {e}")
            print("[Embedding] 自动降级为本地字符级向量（语义精度有限，建议配置有效 Embedding API）")
            self._use_local = True
            return self._local_embed(text)

    def embed_batch(self, texts: list) -> list:
        """批量文本转向量"""
        if not texts:
            return []
        valid_texts = [t.strip() for t in texts if t and t.strip()]
        if not valid_texts:
            return []
        if self._use_local:
            return [self._local_embed(t) for t in valid_texts]
        try:
            resp = self.client.embeddings.create(
                model=self.model,
                input=valid_texts
            )
            return [d.embedding for d in resp.data]
        except Exception as e:
            print(f"[Embedding API Batch Error] {e}")
            print("[Embedding] 自动降级为本地字符级向量（语义精度有限，建议配置有效 Embedding API）")
            self._use_local = True
            return [self._local_embed(t) for t in valid_texts]

    @staticmethod
    def cosine_similarity(vec_a: list, vec_b: list) -> float:
        """计算两个向量的余弦相似度"""
        a = np.array(vec_a, dtype=np.float32)
        b = np.array(vec_b, dtype=np.float32)
        if a.shape != b.shape or a.size == 0:
            return 0.0
        norm_a = np.linalg.norm(a)
        norm_b = np.linalg.norm(b)
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return float(np.dot(a, b) / (norm_a * norm_b))
