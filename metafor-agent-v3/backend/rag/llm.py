from functools import lru_cache
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from ..config import OPENROUTER_KEY, OPENROUTER_BASE_URL, LLM_MODEL
from ..ingestion.sources import describe_sources
from .retrieval import retrieve, keyword_search
from .prompt import system_prompt
from .business_context import load_business_context
from .output import cited_sources

if not OPENROUTER_KEY:
    raise ValueError("Missing OPENROUTER_KEY in .env")

# Low temperature: this is fact extraction, not brainstorming
llm = ChatOpenAI(
    model=LLM_MODEL, temperature=0.2, api_key=OPENROUTER_KEY, base_url=OPENROUTER_BASE_URL,
    timeout=180, max_retries=1,
)


TOOLS = [retrieve, keyword_search]
FINAL_ANSWER_RETRIES = 2


@lru_cache(maxsize=4)
def _get_agent(system_message):
    return create_agent(llm, tools=TOOLS, system_prompt=system_message)


def _retry_final_answer(system_message, messages):
    """The final write-up is the longest step and the one free models most often fail on.
    Retry just that step from the searches already done, with tool calls switched off."""
    writer = llm.bind_tools(TOOLS, tool_choice="none")
    for attempt in range(1, FINAL_ANSWER_RETRIES + 1):
        print(f"Empty answer from {LLM_MODEL}; retrying the final write-up ({attempt}/{FINAL_ANSWER_RETRIES})...")
        try:
            reply = writer.invoke([SystemMessage(content=system_message)] + messages)
        except Exception as e:
            print(f"Retry failed: {e}")
            continue
        if reply.text.strip():
            return reply
    return None


def ask_llm(query, previous_messages=None):
    """Returns (answer, updated_messages, sources). Business context is re-read on every call."""
    system_message = system_prompt(load_business_context(), describe_sources())
    agent = _get_agent(system_message)

    history = [
        HumanMessage(content=m["content"]) if m["role"] == "user" else AIMessage(content=m["content"])
        for m in previous_messages or []
    ]
    result = agent.invoke({"messages": history + [HumanMessage(content=query)]})
    messages = result["messages"]

    if not messages[-1].text.strip():
        # Free OpenRouter models are often overloaded and return an empty "error" completion
        finish_reason = messages[-1].response_metadata.get("finish_reason")
        retry = _retry_final_answer(system_message, messages[:-1])
        if retry is None:
            raise RuntimeError(f"{LLM_MODEL} returned an empty answer (finish_reason={finish_reason}), "
                               "also after retrying. Try again later, or set LLM_MODEL in .env to another model.")
        messages = messages[:-1] + [retry]
    answer = messages[-1].text

    sources = {}
    updated_messages = []
    for m in messages:
        if isinstance(m, ToolMessage) and isinstance(m.artifact, dict):
            sources.update(m.artifact)
        elif isinstance(m, HumanMessage):
            updated_messages.append({"role": "user", "content": m.text})
        elif isinstance(m, AIMessage) and m.text and not m.tool_calls:
            updated_messages.append({"role": "assistant", "content": m.text})

    return answer, updated_messages, cited_sources(answer, sources)
