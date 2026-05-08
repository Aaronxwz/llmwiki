# -*- coding: utf-8 -*-
"""
文章生成服务
基于知识库检索内容，调用大模型生成大纲与完整文章
支持导出 Word 文档
"""
import json
import re
from io import BytesIO
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
from services.rag_service import RAGService
from services.llm_service import LLMService
from database.models import ConfigModel


class ArticleService:
    """文章生成服务"""

    def __init__(self):
        self.cfg = ConfigModel.get()
        self.llm_svc = LLMService.from_default()

    def retrieve_context(self, topic: str, top_k: int = 8, group_ids=None, is_admin=False, kb_ids=None) -> list:
        """基于主题检索知识库相关内容，支持按分组和知识库过滤"""
        rag = RAGService()
        q_emb = rag.embedding_svc.embed_text(topic)
        from database.models import KnowledgeModel
        from services.embedding_service import EmbeddingService
        all_knowledge = KnowledgeModel.get_all_with_embeddings(group_ids=group_ids, is_admin=is_admin, kb_ids=kb_ids)
        scored = []
        for item in all_knowledge:
            if item["embedding"] is None:
                continue
            sim = EmbeddingService.cosine_similarity(q_emb, item["embedding"])
            scored.append({
                "id": item["id"],
                "title": item["title"],
                "content": item["content"],
                "score": round(sim, 4)
            })
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def _build_outline_prompt(self, topic: str, context_chunks: list) -> tuple:
        """构建大纲生成的 system_prompt 和 user_prompt"""
        context_parts = []
        for i, c in enumerate(context_chunks, 1):
            context_parts.append(f"【素材{i}】{c['content']}")
        context = "\n\n".join(context_parts)
        system_prompt = f"""你是一位专业的技术文档撰写专家。请严格根据以下提供的知识库素材，为主题「{topic}」生成一份详细的文章大纲。

【要求】
1. 只能基于提供的素材设计大纲，禁止编造素材中没有的内容
2. 大纲结构清晰，使用 Markdown 列表格式（# 一级标题、## 二级标题）
3. 每个层级给出简要的内容要点说明
4. 如果素材不足以支撑完整大纲，请在大纲末尾注明"【素材不足提示】"并说明缺失的部分

【知识库素材】
{context}

请直接输出 Markdown 格式的大纲："""
        return system_prompt, f"请为主题「{topic}」生成文章大纲"

    def generate_outline(self, topic: str, context_chunks: list) -> dict:
        """
        基于主题和知识库内容生成文章大纲（非流式）
        返回: {"outline": "markdown大纲", "reasoning": "思考过程"}
        """
        sp, up = self._build_outline_prompt(topic, context_chunks)
        result = self.llm_svc.chat(system_prompt=sp, user_prompt=up, temperature=0.4)
        return {"outline": result["answer"], "reasoning": result["reasoning"]}

    def generate_outline_stream(self, topic: str, context_chunks: list):
        """
        基于主题和知识库内容生成文章大纲（流式）
        yield 格式与 LLMService.chat_stream 一致
        """
        sp, up = self._build_outline_prompt(topic, context_chunks)
        yield from self.llm_svc.chat_stream(system_prompt=sp, user_prompt=up, temperature=0.4)

    def _build_article_prompt(self, topic: str, outline: str, context_chunks: list) -> tuple:
        """构建文章生成的 system_prompt 和 user_prompt"""
        context_parts = []
        for i, c in enumerate(context_chunks, 1):
            context_parts.append(f"【素材{i}】{c['content']}")
        context = "\n\n".join(context_parts)
        system_prompt = f"""你是一位专业的技术文档撰写专家。请严格根据以下提供的知识库素材和指定大纲，撰写一篇关于「{topic}」的完整文章。

【写作要求】
1. 严格基于提供的知识库素材进行撰写，禁止编造、猜测素材中没有的信息
2. 按照大纲结构组织内容，每个章节内容充实、逻辑清晰
3. 使用 Markdown 格式输出，适当使用加粗、列表、表格等排版元素
4. 语言专业、准确、流畅，适合技术文档阅读
5. 如果大纲中某些部分素材不足，请明确标注"【素材不足】"并给出简要说明，不要编造内容

【知识库素材】
{context}

【文章大纲】
{outline}

请基于以上素材和大纲，撰写完整文章（Markdown 格式）："""
        return system_prompt, f"请撰写关于「{topic}」的完整文章"

    def generate_article(self, topic: str, outline: str, context_chunks: list) -> dict:
        """
        基于大纲和知识库素材生成完整文章（非流式）
        返回: {"content": "markdown文章", "reasoning": "思考过程"}
        """
        sp, up = self._build_article_prompt(topic, outline, context_chunks)
        result = self.llm_svc.chat(system_prompt=sp, user_prompt=up, temperature=0.35)
        return {"content": result["answer"], "reasoning": result["reasoning"]}

    def generate_article_stream(self, topic: str, outline: str, context_chunks: list):
        """
        基于大纲和知识库素材生成完整文章（流式）
        yield 格式与 LLMService.chat_stream 一致
        """
        sp, up = self._build_article_prompt(topic, outline, context_chunks)
        yield from self.llm_svc.chat_stream(system_prompt=sp, user_prompt=up, temperature=0.35)

    @staticmethod
    @staticmethod
    def _parse_inline_md(paragraph, text):
        """
        解析行内 Markdown 样式：加粗、斜体、行内代码、链接、删除线
        按优先级顺序处理，避免冲突
        """
        import re

        # 模式列表：(正则, 样式设置函数)
        # 优先级：行内代码 > 加粗+斜体 > 加粗 > 斜体 > 删除线 > 链接
        patterns = [
            (r'`([^`]+)`', lambda r: setattr(r.font, 'name', 'Courier New') or setattr(r.font, 'size', Pt(10)) or setattr(r.font, 'color', type('C', (), {'rgb': RGBColor(0xC7, 0x25, 0x4E)})())),
            (r'\*\*\*([^*]+)\*\*\*', lambda r: setattr(r, 'bold', True) or setattr(r, 'italic', True)),
            (r'\*\*([^*]+)\*\*', lambda r: setattr(r, 'bold', True)),
            (r'(?<!\*)\*([^*]+)\*(?!\*)', lambda r: setattr(r, 'italic', True)),
            (r'(?<!_)_([^_]+)_(?!_)', lambda r: setattr(r, 'italic', True)),
            (r'~~([^~]+)~~', lambda r: setattr(r.font, 'strike', True)),
            (r'\[([^\]]+)\]\(([^)]+)\)', lambda r: setattr(r, 'underline', True) or setattr(r.font, 'color', type('C', (), {'rgb': RGBColor(0x2E, 0x5E, 0xAA)})())),
        ]

        # 使用占位符策略避免正则冲突
        placeholders = {}
        ph_counter = [0]

        def make_ph():
            ph_counter[0] += 1
            return f"\x00{ph_counter[0]}\x00"

        processed = text

        # 第一步：用占位符替换所有匹配项（按优先级）
        for pat, _ in patterns:
            def repl(m):
                ph = make_ph()
                placeholders[ph] = m
                return ph
            processed = re.sub(pat, repl, processed)

        # 第二步：输出纯文本，遇到占位符时添加对应样式的 run
        i = 0
        while i < len(processed):
            if processed[i] == '\x00':
                # 查找完整占位符
                end = processed.find('\x00', i + 1)
                if end == -1:
                    paragraph.add_run(processed[i])
                    i += 1
                    continue
                ph = processed[i:end + 1]
                m = placeholders.get(ph)
                if m is None:
                    paragraph.add_run(ph)
                    i = end + 1
                    continue

                # 确定是哪种模式并应用样式
                full = m.group(0)
                if full.startswith('`') and full.endswith('`'):
                    run = paragraph.add_run(m.group(1))
                    run.font.name = 'Courier New'
                    run.font.size = Pt(10)
                    run.font.color.rgb = RGBColor(0xC7, 0x25, 0x4E)
                elif full.startswith('***') and full.endswith('***'):
                    run = paragraph.add_run(m.group(1))
                    run.bold = True
                    run.italic = True
                elif full.startswith('**') and full.endswith('**'):
                    run = paragraph.add_run(m.group(1))
                    run.bold = True
                elif full.startswith('*') and full.endswith('*') and len(full) >= 3:
                    run = paragraph.add_run(m.group(1))
                    run.italic = True
                elif full.startswith('_') and full.endswith('_') and len(full) >= 3:
                    run = paragraph.add_run(m.group(1))
                    run.italic = True
                elif full.startswith('~~') and full.endswith('~~'):
                    run = paragraph.add_run(m.group(1))
                    run.font.strike = True
                elif full.startswith('[') and ']' in full:
                    run = paragraph.add_run(m.group(1))
                    run.underline = True
                    run.font.color.rgb = RGBColor(0x2E, 0x5E, 0xAA)
                else:
                    paragraph.add_run(full)
                i = end + 1
            else:
                # 普通文本，直到下一个占位符或结束
                next_ph = processed.find('\x00', i)
                if next_ph == -1:
                    paragraph.add_run(processed[i:])
                    break
                else:
                    paragraph.add_run(processed[i:next_ph])
                    i = next_ph

    @staticmethod
    def _parse_table_row(line):
        """解析 Markdown 表格的一行，返回单元格文本列表"""
        parts = line.split('|')
        # 去掉首尾空白元素（由于行首和行尾的 | 会产生空字符串）
        cells = [p.strip() for p in parts[1:-1]] if len(parts) > 2 else [p.strip() for p in parts if p.strip() != '']
        return cells

    @staticmethod
    def _is_table_separator(line):
        """判断是否为表格分隔行 |---|---|"""
        stripped = line.strip()
        if not stripped.startswith('|'):
            return False
        inner = stripped[1:].rstrip()
        if inner.endswith('|'):
            inner = inner[:-1]
        for seg in inner.split('|'):
            s = seg.strip()
            if s and not re.match(r'^:?-+(:?-*)?:?$', s):
                return False
        return True

    @staticmethod
    def _is_table_row(line):
        """判断是否为表格数据行"""
        return line.strip().startswith('|')

    def export_word(title: str, content: str) -> bytes:
        """
        将 Markdown 文章内容导出为 Word 文档
        返回 docx 文件的字节流
        """
        import re

        doc = Document()

        # 设置默认字体
        style = doc.styles['Normal']
        style.font.name = 'Microsoft YaHei'
        style.font.size = Pt(11)
        style._element.rPr.rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')

        # 标题
        heading = doc.add_heading(title, level=0)
        heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
        for run in heading.runs:
            run.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)

        lines = content.split('\n')
        in_code = False
        code_lines = []
        i = 0

        while i < len(lines):
            line = lines[i]
            stripped = line.strip()

            # 代码块
            if stripped.startswith('```'):
                if in_code:
                    if code_lines:
                        p = doc.add_paragraph()
                        p.style = 'Normal'
                        run = p.add_run('\n'.join(code_lines))
                        run.font.name = 'Courier New'
                        run.font.size = Pt(10)
                        run.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
                        p.paragraph_format.left_indent = Inches(0.3)
                        p.paragraph_format.space_before = Pt(6)
                        p.paragraph_format.space_after = Pt(6)
                    code_lines = []
                    in_code = False
                else:
                    in_code = True
                i += 1
                continue

            if in_code:
                code_lines.append(line)
                i += 1
                continue

            # 表格检测
            if ArticleService._is_table_row(stripped):
                table_rows = []
                while i < len(lines) and ArticleService._is_table_row(lines[i].strip()):
                    table_rows.append(lines[i].strip())
                    i += 1

                # 至少需要两行（表头 + 分隔行或数据行）
                if len(table_rows) >= 2:
                    headers = ArticleService._parse_table_row(table_rows[0])
                    # 跳过纯分隔行
                    data_start = 1
                    if ArticleService._is_table_separator(table_rows[1]):
                        data_start = 2

                    data_rows = []
                    for r in table_rows[data_start:]:
                        cells = ArticleService._parse_table_row(r)
                        if cells:  # 忽略空行
                            data_rows.append(cells)

                    if headers:
                        num_cols = len(headers)
                        table = doc.add_table(rows=1 + len(data_rows), cols=num_cols)
                        table.style = 'Table Grid'

                        # 设置表头
                        hdr_cells = table.rows[0].cells
                        for col_idx, hdr in enumerate(headers):
                            if col_idx < num_cols:
                                p = hdr_cells[col_idx].paragraphs[0]
                                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                                run = p.add_run(hdr)
                                run.bold = True
                                run.font.name = 'Microsoft YaHei'
                                run.font.size = Pt(11)
                                # 表头背景色
                                tc = hdr_cells[col_idx]._element
                                tcPr = tc.get_or_add_tcPr()
                                shading = parse_xml(r'<w:shd {} w:fill="E8EDF2"/>'.format(nsdecls('w')))
                                tcPr.append(shading)

                        # 数据行
                        for row_idx, row_data in enumerate(data_rows):
                            row_cells = table.rows[row_idx + 1].cells
                            for col_idx, cell_text in enumerate(row_data):
                                if col_idx < num_cols:
                                    p = row_cells[col_idx].paragraphs[0]
                                    ArticleService._parse_inline_md(p, cell_text)

                        # 表格后加空行
                        doc.add_paragraph()
                        continue

            # 标题
            if stripped.startswith('# '):
                doc.add_heading(stripped[2:], level=1)
            elif stripped.startswith('## '):
                doc.add_heading(stripped[3:], level=2)
            elif stripped.startswith('### '):
                doc.add_heading(stripped[4:], level=3)
            elif stripped.startswith('#### '):
                doc.add_heading(stripped[5:], level=4)
            # 引用块
            elif stripped.startswith('> '):
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Inches(0.3)
                p.paragraph_format.space_before = Pt(3)
                p.paragraph_format.space_after = Pt(3)
                run = p.add_run(stripped[2:])
                run.italic = True
                run.font.color.rgb = RGBColor(0x6B, 0x72, 0x80)
            # 无序列表
            elif re.match(r'^[-*]\s+', stripped):
                text = re.sub(r'^[-*]\s+', '', stripped)
                p = doc.add_paragraph(style='List Bullet')
                p.paragraph_format.left_indent = Inches(0.25)
                ArticleService._parse_inline_md(p, text)
            # 有序列表
            elif re.match(r'^\d+\.\s+', stripped):
                text = re.sub(r'^\d+\.\s+', '', stripped)
                p = doc.add_paragraph(style='List Number')
                p.paragraph_format.left_indent = Inches(0.25)
                ArticleService._parse_inline_md(p, text)
            # 分隔线
            elif stripped == '---' or stripped == '***' or stripped == '___':
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(6)
                run = p.add_run('─' * 40)
                run.font.color.rgb = RGBColor(0xCC, 0xCC, 0xCC)
            # 普通段落
            elif stripped:
                p = doc.add_paragraph()
                ArticleService._parse_inline_md(p, stripped)
            else:
                doc.add_paragraph()

            i += 1

        buf = BytesIO()
        doc.save(buf)
        buf.seek(0)
        return buf.read()
