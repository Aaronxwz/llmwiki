# -*- coding: utf-8 -*-
"""
快速验证脚本 - 检查思考过程功能是否正常
"""
import sys
sys.path.insert(0, '/home/ubuntu/Desktop/llmwiki')

from services.llm_service import LLMService

# 测试配置
BASE_URL = "http://172.16.1.20:8889/v1"
API_KEY = "gpustack_7c2dc2e98fff060b_2a5cd011ce96f602c3d8e997138623bf"
MODEL = "qwen3.6-35b-a3b-fp8"

def quick_test():
    """快速测试思考过程提取"""
    print("=" * 60)
    print("快速验证：思考过程提取测试")
    print("=" * 60)
    print(f"API: {BASE_URL}")
    print(f"模型: {MODEL}")
    print()
    
    try:
        # 创建LLM服务
        llm = LLMService(base_url=BASE_URL, api_key=API_KEY, model=MODEL)
        print("✓ LLM服务创建成功")
        
        # 流式测试
        print("\n开始流式对话测试...\n")
        
        reasoning_buffer = []
        content_buffer = []
        
        for item in llm.chat_stream(
            system_prompt="你是一个专业的AI助手。",
            user_prompt="简单介绍一下Python语言。",
            temperature=0.3
        ):
            if item.get("done"):
                print("\n\n" + "=" * 60)
                print("✓ 测试完成！")
                print("=" * 60)
                print(f"\n回答内容：{item.get('answer', '')[:100]}...")
                print(f"\n思考过程：{item.get('reasoning', '')[:100]}...")
                
                # 判断是否成功提取思考过程
                if reasoning_buffer:
                    print(f"\n✅ 成功提取 {len(reasoning_buffer)} 个思考过程片段")
                    print(f"   思考过程总长度：{sum(len(r) for r in reasoning_buffer)} 字符")
                else:
                    print("\n⚠️ 警告：未能提取到思考过程")
                
                break
            elif item.get("type") == "reasoning":
                reasoning_buffer.append(item.get("delta", ""))
            elif item.get("type") == "content":
                content_buffer.append(item.get("delta", ""))
                
    except Exception as e:
        print(f"\n✗ 测试失败：{e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    quick_test()
