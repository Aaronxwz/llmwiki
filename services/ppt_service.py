# -*- coding: utf-8 -*-
"""
PPT 生成服务
基于知识库检索内容，调用大模型生成 PPT 大纲与完整 PPT
支持多种预设模板风格，可导出为 .pptx 文件
"""
import json
from io import BytesIO
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from services.llm_service import LLMService
from services.rag_service import RAGService
from services.embedding_service import EmbeddingService
from database.models import ConfigModel, KnowledgeModel


# ========== 预置模板风格配置 ==========
PPT_TEMPLATES = {
    "business_blue": {
        "name": "商务蓝",
        "desc": "经典蓝色商务风格，适合汇报演示",
        "primary": (0x1E, 0x3A, 0x5F),      # 深蓝
        "secondary": (0x2E, 0x5E, 0xAA),    # 中蓝
        "accent": (0x4A, 0x90, 0xE2),       # 亮蓝
        "bg": (0xF5, 0xF7, 0xFA),           # 浅灰蓝背景
        "text": (0x1F, 0x29, 0x37),         # 深灰文字
        "light_text": (0xFF, 0xFF, 0xFF),   # 白色文字
        "sub_text": (0x6B, 0x72, 0x80),     # 次要文字
    },
    "tech_dark": {
        "name": "科技黑",
        "desc": "深色科技风格，适合技术分享",
        "primary": (0x0D, 0x11, 0x17),      # 深黑
        "secondary": (0x1A, 0x1F, 0x2E),    # 次黑
        "accent": (0x00, 0xD4, 0xAA),       # 青色强调
        "bg": (0x11, 0x18, 0x27),           # 深蓝黑背景
        "text": (0xE2, 0xE8, 0xF0),         # 浅灰文字
        "light_text": (0xFF, 0xFF, 0xFF),   # 白色
        "sub_text": (0x94, 0xA3, 0xB8),     # 次要文字
    },
    "fresh_green": {
        "name": "清新绿",
        "desc": "清新绿色风格，适合教育培训",
        "primary": (0x06, 0x5F, 0x46),      # 深绿
        "secondary": (0x10, 0xB9, 0x81),    # 中绿
        "accent": (0x34, 0xD3, 0x99),       # 亮绿
        "bg": (0xF0, 0xFD, 0xF4),           # 浅绿背景
        "text": (0x1F, 0x29, 0x37),         # 深灰文字
        "light_text": (0xFF, 0xFF, 0xFF),   # 白色
        "sub_text": (0x6B, 0x72, 0x80),     # 次要文字
    },
    "simple_white": {
        "name": "简约白",
        "desc": "极简白色风格，适合通用场景",
        "primary": (0x37, 0x41, 0x51),      # 深灰
        "secondary": (0x4A, 0x55, 0x65),    # 中灰
        "accent": (0x4F, 0x46, 0xE5),       # 紫蓝强调
        "bg": (0xFF, 0xFF, 0xFF),           # 纯白背景
        "text": (0x1F, 0x29, 0x37),         # 深灰文字
        "light_text": (0xFF, 0xFF, 0xFF),   # 白色
        "sub_text": (0x9C, 0xA3, 0xAF),     # 次要文字
    }
}


class PPTService:
    """PPT 生成服务"""

    def __init__(self):
        self.cfg = ConfigModel.get()
        self.llm_svc = LLMService.from_default()

    def retrieve_context(self, topic: str, top_k: int = 8, group_ids=None, is_admin=False, kb_ids=None) -> list:
        """基于主题检索知识库相关内容，支持按分组和知识库过滤"""
        rag = RAGService()
        q_emb = rag.embedding_svc.embed_text(topic)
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

    def generate_outline(self, topic: str, context_chunks: list) -> dict:
        """
        基于主题和知识库内容生成 PPT 大纲（JSON 格式）
        返回: {"outline_json": {...}, "reasoning": "..."}
        """
        context_parts = []
        for i, c in enumerate(context_chunks, 1):
            context_parts.append(f"【素材{i}】{c['content']}")
        context = "\n\n".join(context_parts)

        system_prompt = f"""你是一位专业的 PPT 设计专家。请严格根据以下提供的知识库素材，为主题「{topic}」生成一份 PPT 大纲。

【要求】
1. 只能基于提供的素材设计 PPT 内容，禁止编造素材中没有的内容
2. 输出必须是合法的 JSON 格式，不要包含任何 Markdown 代码块标记
3. JSON 结构如下：
{{
  "title": "PPT主标题",
  "slides": [
    {{"type": "cover", "title": "封面标题", "subtitle": "副标题/演讲者"}},
    {{"type": "toc", "title": "目录", "items": ["章节1", "章节2", "章节3"]}},
    {{"type": "content", "title": "页面标题", "bullets": ["要点1", "要点2", "要点3"], "content": "该页面的详细说明文字"}},
    {{"type": "content", "title": "页面标题", "bullets": ["要点1", "要点2"], "content": "详细说明"}},
    {{"type": "end", "title": "谢谢观看", "subtitle": "Q&A"}}
  ]
}}
4. 内容页（content 类型）建议 4-8 页，每页包含 3-5 个要点
5. 如果素材不足以支撑，请在大纲中标注"【素材不足提示】"，但不要编造内容

【知识库素材】
{context}

请直接输出 JSON 格式的大纲（不要包含 ```json 标记）："""

        result = self.llm_svc.chat(
            system_prompt=system_prompt,
            user_prompt=f"请为主题「{topic}」生成 PPT 大纲",
            temperature=0.35
        )

        # 解析 JSON
        answer = result["answer"].strip()
        # 去除可能的代码块标记
        if answer.startswith("```"):
            answer = answer[answer.find("\n") + 1:]
            if answer.endswith("```"):
                answer = answer[:-3].strip()

        try:
            outline_json = json.loads(answer)
        except json.JSONDecodeError:
            # 如果解析失败，尝试提取 JSON 部分
            import re
            match = re.search(r'\{.*\}', answer, re.DOTALL)
            if match:
                outline_json = json.loads(match.group())
            else:
                outline_json = {
                    "title": topic,
                    "slides": [{"type": "cover", "title": topic, "subtitle": ""}]
                }

        return {
            "outline_json": outline_json,
            "reasoning": result["reasoning"]
        }

    def generate_ppt(self, topic: str, outline_json: dict, template_name: str = "business_blue") -> bytes:
        """
        基于大纲 JSON 生成 PPT 文件
        返回 .pptx 文件的字节流
        """
        if template_name not in PPT_TEMPLATES:
            template_name = "business_blue"
        theme = PPT_TEMPLATES[template_name]

        prs = Presentation()
        prs.slide_width = Inches(13.333)
        prs.slide_height = Inches(7.5)

        slides_data = outline_json.get("slides", [])
        if not slides_data:
            slides_data = [
                {"type": "cover", "title": topic, "subtitle": ""},
                {"type": "end", "title": "谢谢观看"}
            ]

        for slide_data in slides_data:
            slide_type = slide_data.get("type", "content")
            if slide_type == "cover":
                self._add_cover_slide(prs, slide_data, theme)
            elif slide_type == "toc":
                self._add_toc_slide(prs, slide_data, theme)
            elif slide_type == "end":
                self._add_end_slide(prs, slide_data, theme)
            else:
                self._add_content_slide(prs, slide_data, theme)

        buf = BytesIO()
        prs.save(buf)
        buf.seek(0)
        return buf.read()

    # ========== 各类型幻灯片构建 ==========

    def _add_cover_slide(self, prs, data, theme):
        """封面页"""
        blank_layout = prs.slide_layouts[6]  # 空白布局
        slide = prs.slides.add_slide(blank_layout)

        # 背景色
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(*theme["bg"])

        # 左侧装饰条
        left_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.15), Inches(7.5)
        )
        left_bar.fill.solid()
        left_bar.fill.fore_color.rgb = RGBColor(*theme["accent"])
        left_bar.line.fill.background()

        # 标题
        title_box = slide.shapes.add_textbox(Inches(1), Inches(2.5), Inches(11), Inches(1.5))
        tf = title_box.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = data.get("title", "")
        p.font.size = Pt(48)
        p.font.bold = True
        p.font.color.rgb = RGBColor(*theme["primary"])
        p.font.name = "Microsoft YaHei"
        p.alignment = PP_ALIGN.LEFT

        # 副标题
        if data.get("subtitle"):
            sub_box = slide.shapes.add_textbox(Inches(1), Inches(4.2), Inches(11), Inches(0.8))
            tf = sub_box.text_frame
            p = tf.paragraphs[0]
            p.text = data["subtitle"]
            p.font.size = Pt(20)
            p.font.color.rgb = RGBColor(*theme["sub_text"])
            p.font.name = "Microsoft YaHei"
            p.alignment = PP_ALIGN.LEFT

        # 底部装饰线
        line = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(1), Inches(5.2), Inches(3), Inches(0.03)
        )
        line.fill.solid()
        line.fill.fore_color.rgb = RGBColor(*theme["accent"])
        line.line.fill.background()

    def _add_toc_slide(self, prs, data, theme):
        """目录页"""
        blank_layout = prs.slide_layouts[6]
        slide = prs.slides.add_slide(blank_layout)

        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(*theme["bg"])

        # 标题
        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.6), Inches(11.5), Inches(0.8))
        tf = title_box.text_frame
        p = tf.paragraphs[0]
        p.text = data.get("title", "目录")
        p.font.size = Pt(36)
        p.font.bold = True
        p.font.color.rgb = RGBColor(*theme["primary"])
        p.font.name = "Microsoft YaHei"

        # 装饰线
        line = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.4), Inches(2), Inches(0.04)
        )
        line.fill.solid()
        line.fill.fore_color.rgb = RGBColor(*theme["accent"])
        line.line.fill.background()

        # 目录项
        items = data.get("items", [])
        start_y = 2.0
        for i, item in enumerate(items, 1):
            # 序号圆圈
            circle = slide.shapes.add_shape(
                MSO_SHAPE.OVAL, Inches(1), Inches(start_y + i * 0.9 - 0.15), Inches(0.5), Inches(0.5)
            )
            circle.fill.solid()
            circle.fill.fore_color.rgb = RGBColor(*theme["accent"])
            circle.line.fill.background()

            # 序号文字
            num_tf = circle.text_frame
            num_tf.paragraphs[0].text = str(i)
            num_tf.paragraphs[0].font.size = Pt(16)
            num_tf.paragraphs[0].font.bold = True
            num_tf.paragraphs[0].font.color.rgb = RGBColor(*theme["light_text"])
            num_tf.paragraphs[0].alignment = PP_ALIGN.CENTER

            # 章节标题
            item_box = slide.shapes.add_textbox(Inches(1.8), Inches(start_y + i * 0.9 - 0.1), Inches(10), Inches(0.6))
            tf = item_box.text_frame
            p = tf.paragraphs[0]
            p.text = item
            p.font.size = Pt(22)
            p.font.color.rgb = RGBColor(*theme["text"])
            p.font.name = "Microsoft YaHei"

    def _add_content_slide(self, prs, data, theme):
        """内容页"""
        blank_layout = prs.slide_layouts[6]
        slide = prs.slides.add_slide(blank_layout)

        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(*theme["bg"])

        # 顶部装饰条
        top_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.1)
        )
        top_bar.fill.solid()
        top_bar.fill.fore_color.rgb = RGBColor(*theme["accent"])
        top_bar.line.fill.background()

        # 页面标题
        title_box = slide.shapes.add_textbox(Inches(0.8), Inches(0.5), Inches(11.5), Inches(0.8))
        tf = title_box.text_frame
        p = tf.paragraphs[0]
        p.text = data.get("title", "")
        p.font.size = Pt(32)
        p.font.bold = True
        p.font.color.rgb = RGBColor(*theme["primary"])
        p.font.name = "Microsoft YaHei"

        # 标题下划线
        line = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.25), Inches(1.5), Inches(0.03)
        )
        line.fill.solid()
        line.fill.fore_color.rgb = RGBColor(*theme["accent"])
        line.line.fill.background()

        # 要点列表
        bullets = data.get("bullets", [])
        if bullets:
            bullet_box = slide.shapes.add_textbox(Inches(0.8), Inches(1.6), Inches(11.5), Inches(3.5))
            tf = bullet_box.text_frame
            tf.word_wrap = True
            for i, bullet in enumerate(bullets):
                if i == 0:
                    p = tf.paragraphs[0]
                else:
                    p = tf.add_paragraph()
                p.text = f"●  {bullet}"
                p.font.size = Pt(18)
                p.font.color.rgb = RGBColor(*theme["text"])
                p.font.name = "Microsoft YaHei"
                p.space_before = Pt(12)
                p.space_after = Pt(6)

        # 详细说明文字
        content_text = data.get("content", "")
        if content_text:
            y_start = 1.6 + len(bullets) * 0.45 + 0.3
            content_box = slide.shapes.add_textbox(Inches(0.8), Inches(y_start), Inches(11.5), Inches(2.5))
            tf = content_box.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = content_text
            p.font.size = Pt(14)
            p.font.color.rgb = RGBColor(*theme["sub_text"])
            p.font.name = "Microsoft YaHei"

    def _add_end_slide(self, prs, data, theme):
        """结束页"""
        blank_layout = prs.slide_layouts[6]
        slide = prs.slides.add_slide(blank_layout)

        # 深色背景
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(*theme["primary"])

        # 中央文字
        title_box = slide.shapes.add_textbox(Inches(2), Inches(2.8), Inches(9.333), Inches(1.2))
        tf = title_box.text_frame
        p = tf.paragraphs[0]
        p.text = data.get("title", "谢谢观看")
        p.font.size = Pt(48)
        p.font.bold = True
        p.font.color.rgb = RGBColor(*theme["light_text"])
        p.font.name = "Microsoft YaHei"
        p.alignment = PP_ALIGN.CENTER

        if data.get("subtitle"):
            sub_box = slide.shapes.add_textbox(Inches(2), Inches(4.2), Inches(9.333), Inches(0.8))
            tf = sub_box.text_frame
            p = tf.paragraphs[0]
            p.text = data["subtitle"]
            p.font.size = Pt(20)
            p.font.color.rgb = RGBColor(*theme["sub_text"])
            p.font.name = "Microsoft YaHei"
            p.alignment = PP_ALIGN.CENTER

        # 底部装饰线
        line = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(5.5), Inches(5.2), Inches(2.333), Inches(0.03)
        )
        line.fill.solid()
        line.fill.fore_color.rgb = RGBColor(*theme["accent"])
        line.line.fill.background()

    @staticmethod
    def get_templates():
        """获取所有预置模板列表"""
        return [
            {"id": k, "name": v["name"], "desc": v["desc"]}
            for k, v in PPT_TEMPLATES.items()
        ]
