from functools import lru_cache
from openai import RateLimitError
from langchain.agents import create_agent
from langchain.agents.middleware import ModelCallLimitMiddleware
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

# Low temperature: this is fact extraction, not brainstorming.
# No client-side retries: they also fire on rate-limit errors and use up requests; _write_answer retries instead.
llm = ChatOpenAI(
    model=LLM_MODEL, temperature=0.2, api_key=OPENROUTER_KEY, base_url=OPENROUTER_BASE_URL,
    timeout=180, max_retries=0,
)


TOOLS = [retrieve, keyword_search]
FINAL_ANSWER_RETRIES = 2
# Every search round is one more request, and free OpenRouter models are rate limited.
# Past this many calls the agent stops searching and writes its answer from what it has.
MAX_AGENT_CALLS = 3
LIMIT_MESSAGE_PREFIX = "Model call limits exceeded"  # what ModelCallLimitMiddleware ends the run with


@lru_cache(maxsize=4)
def _get_agent(system_message):
    return create_agent(llm, tools=TOOLS, system_prompt=system_message,
                        middleware=[ModelCallLimitMiddleware(run_limit=MAX_AGENT_CALLS, exit_behavior="end")])


def _write_answer(model, system_message, messages, attempts):
    """The final write-up is the longest step and the one free models most often fail on,
    so it gets several attempts. Returns the reply, or None if every attempt came back empty."""
    for attempt in range(1, attempts + 1):
        try:
            reply = model.invoke([SystemMessage(content=system_message)] + messages)
        except RateLimitError as e:
            raise RuntimeError(f"OpenRouter rate limit reached for {LLM_MODEL}, so no retries were made "
                               f"(they would only use up more requests). {e}") from e
        except Exception as e:
            print(f"Write-up attempt {attempt}/{attempts} failed: {e}")
            continue
        if reply.text.strip():
            return reply
        print(f"Empty answer from {LLM_MODEL} (attempt {attempt}/{attempts}).")
    return None


def answer_from_evidence(query, evidence, sources, business_context):
    """One request instead of an agent loop: the evidence was already retrieved in Python.
    Returns (answer, cited sources)."""
    system_message = system_prompt(business_context, describe_sources(), report_only=True)
    message = HumanMessage(content=f"{query}\n\nRETRIEVED DATA (already searched; do not search again):\n\n{evidence}")
    reply = _write_answer(llm, system_message, [message], attempts=1 + FINAL_ANSWER_RETRIES)
    if reply is None:
        raise RuntimeError(f"{LLM_MODEL} returned an empty answer {1 + FINAL_ANSWER_RETRIES} times. "
                           "Try again later, or set LLM_MODEL in .env to another model.")
    return reply.text, cited_sources(reply.text, sources)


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

    hit_limit = messages[-1].text.startswith(LIMIT_MESSAGE_PREFIX)
    if hit_limit or not messages[-1].text.strip():
        # Out of calls, or an empty "error" completion (free OpenRouter models are often overloaded):
        # write the answer from the searches already done, with tool calls switched off
        reason = ("call limit reached" if hit_limit
                  else f"empty answer, finish_reason={messages[-1].response_metadata.get('finish_reason')}")
        print(f"{LLM_MODEL}: {reason}; writing the final answer from the searches so far...")
        writer = llm.bind_tools(TOOLS, tool_choice="none")
        reply = _write_answer(writer, system_message, messages[:-1], attempts=FINAL_ANSWER_RETRIES)
        if reply is None:
            raise RuntimeError(f"{LLM_MODEL} returned an empty answer ({reason}), also after retrying. "
                               "Try again later, or set LLM_MODEL in .env to another model.")
        messages = messages[:-1] + [reply]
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
