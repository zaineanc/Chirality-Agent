import math
from openai import RateLimitError
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from ..core.alerts import AtlasError
from ..core.network import http_client
from ..core.config import OPENROUTER_KEY, OPENROUTER_BASE_URL, LLM_MODEL
from ..documents.registry import describe_sources
from .prompt import system_prompt
from .output import cited_sources

if not OPENROUTER_KEY:
    raise AtlasError("E401", "Missing OPENROUTER_KEY in .env")

# Low temperature: this is fact extraction, not brainstorming.
# No client-side retries: they also fire on rate-limit errors and use up requests; _write_answer retries instead.
# The timeout allows for the longer reasoning below (a time-out is retried and costs a request).
# Over IPv4 (backend/core/network.py: OpenRouter's IPv6 addresses didn't answer on the office network, 2026-11-05).
llm = ChatOpenAI(
    model=LLM_MODEL, temperature=0.2, api_key=OPENROUTER_KEY, base_url=OPENROUTER_BASE_URL,
    timeout=420, max_retries=0, http_client=http_client(timeout=420),
)

# Token budget for the whole request (prompt + reasoning + answer): what a 5-operator report used before reports
# went to 2 operators (2026-09-30), estimated as ~17.5k prompt + ~7k answer + ~6k default reasoning. Each request's
# output is capped at the budget minus its prompt, and all of that except ANSWER_TOKENS goes to reasoning, so fewer
# operators = more reasoning and the total never exceeds the budget. The prompt is estimated from its length
# (CHARS_PER_TOKEN); the actual usage is printed after each request. Measured 2026-10-02 on a real 2-operator report:
# 42,674 chars = 15,203 prompt tokens (2.81 chars per token; 2.5 before, which overestimated the prompt by ~1.9k
# tokens and took them from reasoning). 2.75 keeps a small margin; check it again against later "LLM usage:" lines.
TOKEN_BUDGET = 30_000
ANSWER_TOKENS = 7_000
CHARS_PER_TOKEN = 2.75

FINAL_ANSWER_RETRIES = 2


def output_limits(prompt_chars):
    """(max output tokens, reasoning tokens) for a prompt of this many characters, within TOKEN_BUDGET."""
    prompt = math.ceil(prompt_chars / CHARS_PER_TOKEN)  # rounded up, so the total never exceeds the budget
    output = TOKEN_BUDGET - prompt
    if output < ANSWER_TOKENS + 1_000:
        raise AtlasError("E505", f"The prompt (~{prompt:,} tokens) leaves too little of the "
                           f"{TOKEN_BUDGET:,}-token budget for the answer: report on fewer operators.")
    return output, output - ANSWER_TOKENS


def _usage(reply):
    """'prompt 10,512 + reasoning 11,040 + answer 5,873 = 27,425 tokens' from the reply's usage, if reported."""
    usage = (reply.response_metadata or {}).get("token_usage") or {}
    if not usage:
        return "token usage not reported"
    reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
    answer = (usage.get("completion_tokens") or 0) - reasoning
    return (f"prompt {usage.get('prompt_tokens', 0):,} + reasoning {reasoning:,} + answer {answer:,} = "
            f"{usage.get('total_tokens', 0):,} tokens (budget {TOKEN_BUDGET:,})")


def _write_answer(model, system_message, messages, attempts):
    """The write-up is long and the step free models most often fail on, so it gets several attempts.
    Returns the reply, or None if every attempt came back empty."""
    max_tokens, reasoning_tokens = output_limits(len(system_message) + sum(len(m.content) for m in messages))
    for attempt in range(1, attempts + 1):
        try:
            # Sent in the body as OpenRouter names them (LangChain would rename max_tokens to max_completion_tokens)
            reply = model.invoke([SystemMessage(content=system_message)] + messages, extra_body={
                "max_tokens": max_tokens, "reasoning": {"max_tokens": reasoning_tokens}})
            print(f"LLM usage: {_usage(reply)}")
        except RateLimitError as e:
            raise AtlasError("E501", f"OpenRouter rate limit reached for {LLM_MODEL}, so no retries were made "
                               f"(they would only use up more requests). {e}") from e
        except Exception as e:
            print(f"Write-up attempt {attempt}/{attempts} failed: {e}")
            continue
        if reply.text.strip():
            return reply
        print(f"Empty answer from {LLM_MODEL} (attempt {attempt}/{attempts}).")
    return None


def answer_from_evidence(query, evidence, sources, business_context):
    """The report's single LLM request: the evidence was already gathered in Python.
    Returns (answer, cited sources)."""
    system_message = system_prompt(business_context, describe_sources())
    message = HumanMessage(content=f"{query}\n\nRETRIEVED DATA (already searched; do not search again):\n\n{evidence}")
    reply = _write_answer(llm, system_message, [message], attempts=1 + FINAL_ANSWER_RETRIES)
    if reply is None:
        raise AtlasError("E502", f"{LLM_MODEL} returned an empty answer {1 + FINAL_ANSWER_RETRIES} times. "
                           "Try again later, or set LLM_MODEL in .env to another model.")
    return reply.text, cited_sources(reply.text, sources)
