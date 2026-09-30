from openai import RateLimitError
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from ..config import OPENROUTER_KEY, OPENROUTER_BASE_URL, LLM_MODEL
from ..documents.registry import describe_sources
from .prompt import system_prompt
from .output import cited_sources

if not OPENROUTER_KEY:
    raise ValueError("Missing OPENROUTER_KEY in .env")

# Low temperature: this is fact extraction, not brainstorming.
# No client-side retries: they also fire on rate-limit errors and use up requests; _write_answer retries instead.
llm = ChatOpenAI(
    model=LLM_MODEL, temperature=0.2, api_key=OPENROUTER_KEY, base_url=OPENROUTER_BASE_URL,
    timeout=180, max_retries=0,
)

FINAL_ANSWER_RETRIES = 2


def _write_answer(model, system_message, messages, attempts):
    """The write-up is long and the step free models most often fail on, so it gets several attempts.
    Returns the reply, or None if every attempt came back empty."""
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
    """The report's single LLM request: the evidence was already gathered in Python.
    Returns (answer, cited sources)."""
    system_message = system_prompt(business_context, describe_sources())
    message = HumanMessage(content=f"{query}\n\nRETRIEVED DATA (already searched; do not search again):\n\n{evidence}")
    reply = _write_answer(llm, system_message, [message], attempts=1 + FINAL_ANSWER_RETRIES)
    if reply is None:
        raise RuntimeError(f"{LLM_MODEL} returned an empty answer {1 + FINAL_ANSWER_RETRIES} times. "
                           "Try again later, or set LLM_MODEL in .env to another model.")
    return reply.text, cited_sources(reply.text, sources)
