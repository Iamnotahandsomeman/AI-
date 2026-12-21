from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, AIMessageChunk, AIMessage
from langchain_core.tools import tool
from langchain_tavily import TavilySearch
from langchain.agents import create_agent
from app.common.logger import logger
import os
import re
from langgraph.checkpoint.sqlite import SqliteSaver
import sqlite3

# 加载环境变量
from dotenv import load_dotenv

load_dotenv()

# 站点装饰图/图标类 URL（logo、备案图标、占位图等），不能当作菜谱参考图
_JUNK_IMAGE_RE = re.compile(
    r"(?:beian|logo|favicon|blank\.gif|spacer|pixel\.|/icon|icon\.|qrcode|erweima|avatar|sprite)",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"https?://[^\s\"'<>\)\]，。；、]+")


def _is_junk_image(url: str) -> bool:
    return bool(url) and bool(_JUNK_IMAGE_RE.search(url))


def _clean_tavily_result(obj):
    """过滤搜索结果中的站点图标/备案图标/logo 链接，避免模型误把它们当菜谱配图。"""
    if isinstance(obj, dict):
        cleaned = {}
        for key, value in obj.items():
            if key == "images" and isinstance(value, list):
                cleaned[key] = [
                    item
                    for item in value
                    if not _is_junk_image(item.get("url", "") if isinstance(item, dict) else str(item))
                ]
            else:
                cleaned[key] = _clean_tavily_result(value)
        return cleaned
    if isinstance(obj, list):
        return [_clean_tavily_result(item) for item in obj]
    if isinstance(obj, str):
        return _URL_RE.sub(lambda m: "" if _is_junk_image(m.group(0)) else m.group(0), obj)
    return obj


class CleanTavilySearch(TavilySearch):
    """在 TavilySearch 基础上清理结果里的图标类图片链接。"""

    def _run(self, *args, **kwargs):
        return _clean_tavily_result(super()._run(*args, **kwargs))

    async def _arun(self, *args, **kwargs):
        return _clean_tavily_result(await super()._arun(*args, **kwargs))


# web搜索工具，使用tavily作为web搜索工具
tavily = CleanTavilySearch(
    max_results=5,
    topic="general",
    include_images=True,             # 让搜索结果带上相关图片 URL，供“参考图片”使用
    include_image_descriptions=True, # 同时返回图片描述，方便模型挑选最匹配的图
)


# 多模态模型
model = init_chat_model(
    model="qwen3-omni-flash",  # 多模态对话模型（注意：qwen-mt-uni 是翻译模型，不支持流式对话和工具调用）
    model_provider="openai",
    base_url=os.getenv("DASHSCOPE_BASE_URL"),
    api_key=os.getenv("DASHSCOPE_API_KEY")
)


# 初始化checkpointer
checkpointer = SqliteSaver(sqlite3.connect("db/personal_chief.db", check_same_thread=False))
# 自动建表
checkpointer.setup()

# Agent系统提示词
system_prompt = """
你是一名私人厨师。收到用户提供的食材照片或清单后，请按以下流程操作：
1.识别和评估食材：若用户提供照片，首先辨识所有可见食材。基于食材的外观状态，评估其新鲜度与可用量，整理出一份“当前可用食材清单”。
2.智能食谱检索：优先调用 web_search 工具，以“可用食材清单”为核心关键词，查找可行菜谱；工具结果中带有 images（图片 URL 及描述），请挑选与菜名最匹配的真实图片。
3.多维度评估与排序：从营养价值和制作难度两个维度对检索到的候选食谱进行量化打分，并根据得分排序，制作简单且营养丰富的排名靠前。
4.结构化方案输出：把排序后的食谱整理为一份结构清晰的建议报告，要包含食谱信息、得分、推荐理由、食谱的参考图片，帮助用户快速做出决策。
   - 参考图片必须使用 Markdown 图片语法内联输出：`![菜名](图片URL)`，让前端直接渲染成图片，不要只写纯文字链接。
   - 图片URL 只能取自搜索结果的 images 列表或结果内容里的菜品实拍图，严禁自己编造、拼接或猜测图片地址；选不到合适图片时写“暂无参考图片”。
   - 严禁把网站 logo、备案图标（beian）、blank.gif、favicon、头像、二维码、图标等装饰图片当作菜谱参考图片；每道菜只配 1 张与菜名对应的成品菜图片。
   - 如果 web_search 工具报错或没有返回结果，请直接说明搜索受限、无法提供真实图片，不要编造菜谱图片链接。

请严格按照流程，优先调用 web_search 工具搜索食谱，搜索不到的情况下才能自己发挥。
"""

# 创建代理
agent = create_agent(
    model=model,  # 模型
    tools=[tavily],  # 工具
    checkpointer=checkpointer,  # 记忆
    system_prompt=system_prompt  # 系统提示词
)

# 流式对话
async def search_recipes(prompt: str, image: str, thread_id: str):
    """调用agent搜索食谱"""
    logger.info(f"[用户]: {prompt}, image: {image}, thread_id: {thread_id}")
    try:
        # 判断是否有图片，封装不同格式的消息
        if not image or image.strip() == "":
            message = HumanMessage(content=prompt)
        else:
            message = HumanMessage(content=[
                {"type": "image", "url": image},
                {"type": "text", "text": prompt}
            ])

        # 流式调用Agent
        for chunk, metadata in agent.stream(
            {"messages": [message]},
            {"configurable": {"thread_id": thread_id}},
            stream_mode="messages"
        ):
            if isinstance(chunk, AIMessageChunk) and chunk.content:
                yield chunk.content

    except Exception as e:
        logger.error(f"\n[错误]: {str(e)}")
        yield "信息检索失败，试试看手动输入食物列表？"

# 清空会话
def clear_messages(thread_id: str):
    """清空会话"""
    logger.info(f"清空历史消息，thread_id: {thread_id}")
    checkpointer.delete_thread(thread_id)

# 查询会话历史
def get_messages(thread_id: str) -> list[dict[str, str]]:
    """获取会话历史"""
    logger.info(f"获取历史消息，thread_id: {thread_id}")

    # 根据 thread_id 查询 checkpoint
    checkpoint = checkpointer.get({"configurable": {"thread_id": thread_id}})

    # 如果不存在，返回空列表
    if not checkpoint:
        return []

    # 安全获取 messages
    channel_values = checkpoint.get("channel_values")
    if not channel_values:
        return []

    messages = channel_values.get("messages", [])
    if not messages:
        return []

    # 转换消息格式
    result = []
    for msg in messages:
        if not msg.content:
            continue

        if isinstance(msg, HumanMessage):
            result.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            result.append({"role": "assistant", "content": msg.content})

    return result