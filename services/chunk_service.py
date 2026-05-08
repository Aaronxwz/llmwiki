# -*- coding: utf-8 -*-
"""
文本分块服务
基于 LangChain 的 RecursiveCharacterTextSplitter 实现智能分块
支持自定义分块大小与重叠值
"""
from langchain.text_splitter import RecursiveCharacterTextSplitter


class ChunkService:
    """文本分块服务"""

    @staticmethod
    def split_text(text: str, chunk_size: int = 500, chunk_overlap: int = 50) -> list:
        """
        将长文本切分为多个语义片段
        :param text: 原始文本
        :param chunk_size: 每块最大字符数
        :param chunk_overlap: 相邻块重叠字符数
        :return: 字符串列表，每个元素为一个文本块
        """
        if not text or not text.strip():
            return []

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            separators=["\n\n", "\n", "。", "；", " ", ""],
            length_function=len,
        )
        chunks = splitter.split_text(text)
        # 过滤空块
        return [c.strip() for c in chunks if c.strip()]

    @staticmethod
    def split_document(content: str, title: str = "",
                       chunk_size: int = 500, chunk_overlap: int = 50) -> list:
        """
        将文档切分为带元数据的块列表
        :return: [{"index": 0, "content": "...", "title": "..."}, ...]
        """
        chunks = ChunkService.split_text(content, chunk_size, chunk_overlap)
        result = []
        for idx, chunk in enumerate(chunks):
            result.append({
                "index": idx,
                "content": chunk,
                "title": f"{title}_part_{idx + 1}" if title else f"chunk_{idx + 1}"
            })
        return result
