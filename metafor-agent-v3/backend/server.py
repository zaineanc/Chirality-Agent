from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from .rag.llm import ask_llm
from .rag.output import split_answer, link_sources

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class QueryRequest(BaseModel):
    query: str
    previous_messages: list | None = None


@app.post("/ask")
def ask_question(req: QueryRequest):
    try:
        answer, updated_messages, sources = ask_llm(query=req.query, previous_messages=req.previous_messages)
    except Exception as e:
        print("LLM request failed:", e)
        raise HTTPException(status_code=502, detail=f"LLM request failed: {e}")

    table, report = split_answer(answer)

    return {
        "table": table,
        "report": link_sources(report, sources),
        "sources": sources,
        "previous_messages": updated_messages,
    }
