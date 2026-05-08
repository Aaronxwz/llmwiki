# -*- coding: utf-8 -*-
"""
大模型调用服务
兼容 OpenAI 格式，支持 reasoning_content / <think> 标签解析
提供流式与非流式两种调用方式
"""
import openai
import re


class LLMService:
    """大模型服务"""

    def __init__(self, base_url: str, api_key: str, model: str, extra_params: dict = None):
        self.client = openai.OpenAI(base_url=base_url, api_key=api_key)
        self.model = model
        self.extra_params = extra_params or {}

    @classmethod
    def from_default(cls):
        """使用系统默认模型创建LLMService"""
        from database.models import LLMModel, ConfigModel
        default = LLMModel.get_default()
        if default:
            return cls(
                base_url=default["base_url"],
                api_key=default["api_key"],
                model=default["model"],
                extra_params=default.get("extra_params", {})
            )
        # 回退到 sys_config
        cfg = ConfigModel.get()
        if cfg:
            return cls(
                base_url=cfg["llm_base_url"],
                api_key=cfg["llm_api_key"],
                model=cfg["llm_model"]
            )
        raise ValueError("未找到可用的大模型配置")

    @classmethod
    def from_model_id(cls, model_id):
        """根据模型ID创建LLMService（用于测试连通性）"""
        from database.models import LLMModel
        m = LLMModel.get_by_id(model_id)
        if not m:
            raise ValueError(f"模型 ID {model_id} 不存在")
        return cls(
            base_url=m["base_url"],
            api_key=m["api_key"],
            model=m["model"],
            extra_params=m.get("extra_params", {})
        )

    def chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.3) -> dict:
        """
        非流式对话，返回包含 answer / reasoning / raw 的字典
        支持通过 extra_params 传入扩展参数（如 max_tokens、top_p 等）
        """
        try:
            kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": temperature,
                "stream": False
            }
            # 合并扩展参数（extra_params 优先级更高）
            for k, v in self.extra_params.items():
                if k not in ("model", "messages", "stream"):
                    kwargs[k] = v
            resp = self.client.chat.completions.create(**kwargs)
            choice = resp.choices[0]
            message = choice.message

            # 提取 reasoning_content（部分厂商通过额外字段返回）
            reasoning = getattr(message, "reasoning_content", None) or ""
            content = message.content or ""

            # 兼容 <think>...</think> 标签
            if not reasoning and "<think>" in content:
                match = re.search(r"<think>(.*?)</think>", content, re.DOTALL)
                if match:
                    reasoning = match.group(1).strip()
                    content = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()

            return {
                "answer": content,
                "reasoning": reasoning,
                "raw": message,
                "model": self.model,
                "finish_reason": choice.finish_reason
            }
        except Exception as e:
            print(f"[LLM Error] {e}")
            raise

    def chat_stream(self, system_prompt: str, user_prompt: str, temperature: float = 0.3):
        """
        流式对话，yield 每一段文本
        返回格式：{"type": "reasoning"|"content", "delta": "...", "done": False}
        最后一条：{"done": True, "answer": "...", "reasoning": "..."}
        支持通过 extra_params 传入扩展参数
        """
        try:
            kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": temperature,
                "stream": True
            }
            for k, v in self.extra_params.items():
                if k not in ("model", "messages", "stream"):
                    kwargs[k] = v
            stream = self.client.chat.completions.create(**kwargs)
            reasoning_buffer = ""
            content_buffer = ""
            in_think = False
            # 标记模型是否通过 reasoning/reasoning_content 字段返回思考过程
            has_reasoning_field = False

            for chunk in stream:
                delta = chunk.choices[0].delta if chunk.choices else None
                if not delta:
                    continue

                # 优先取 reasoning 字段（部分厂商如qwen返回此字段）
                # 其次取 reasoning_content，再次兼容 <think>...</think> 标签
                r_text = getattr(delta, "reasoning", None) or getattr(delta, "reasoning_content", None) or ""
                c_text = delta.content or ""

                if r_text:
                    has_reasoning_field = True
                    reasoning_buffer += r_text
                    yield {"type": "reasoning", "delta": r_text, "done": False}

                if c_text:
                    if has_reasoning_field:
                        # 模型已通过 reasoning 字段返回思考过程，
                        # content 中的 <think> 标签是重复的，直接过滤掉
                        if "<think>" in c_text:
                            in_think = True
                        if in_think:
                            if "</think>" in c_text:
                                in_think = False
                            # 清理当前 chunk 中的 <think>...</think> 内容
                            c_text = re.sub(r"<think>.*?</think>", "", c_text, flags=re.DOTALL)
                            if not c_text:
                                continue
                        # 再次清理跨 chunk 的残余标签
                        c_text = re.sub(r"<think>.*", "", c_text, flags=re.DOTALL)
                        c_text = re.sub(r".*?</think>", "", c_text, flags=re.DOTALL)
                    else:
                        # 流式解析 <think> 标签（兼容没有 reasoning 字段的模型）
                        if "<think>" in c_text and "</think>" not in c_text:
                            in_think = True
                            reasoning_buffer += c_text.replace("<think>", "")
                            continue
                        if in_think:
                            if "</think>" in c_text:
                                reasoning_buffer += c_text.replace("</think>", "")
                                in_think = False
                                continue
                            else:
                                reasoning_buffer += c_text
                                continue
                        if "<think>" in c_text and "</think>" in c_text:
                            match = re.search(r"<think>(.*?)</think>", c_text, re.DOTALL)
                            if match:
                                reasoning_buffer += match.group(1)
                            c_text = re.sub(r"<think>.*?</think>", "", c_text, flags=re.DOTALL)

                    if c_text:
                        content_buffer += c_text
                        yield {"type": "content", "delta": c_text, "done": False}

            # 最终清理：移除 content_buffer 中残留的 <think> 标签及未闭合标签
            content_buffer = re.sub(r"<think>.*?</think>", "", content_buffer, flags=re.DOTALL)
            content_buffer = re.sub(r"<think>.*", "", content_buffer, flags=re.DOTALL)

            yield {"done": True, "answer": content_buffer.strip(), "reasoning": reasoning_buffer.strip()}
        except Exception as e:
            print(f"[LLM Stream Error] {e}")
            yield {"done": True, "answer": f"调用大模型出错: {str(e)}", "reasoning": ""}
