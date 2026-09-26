import re
import json


def split_answer(answer):
    """Split an LLM answer into (table, report). The prompt asks for JSON first, then Markdown.
    Conversational answers have no JSON and come back as ({"operators": []}, answer)."""
    text = answer.strip()
    fenced = re.match(r"^```(?:json)?\s*", text)
    if fenced:
        text = text[fenced.end():]

    if text.startswith("{"):
        try:
            table, end = json.JSONDecoder().raw_decode(text)
            if isinstance(table, dict) and isinstance(table.get("operators"), list):
                report = text[end:].strip()
                report = re.sub(r"^```\s*", "", report)
                return table, report
        except json.JSONDecodeError as e:
            print("JSON extraction failed:", e)

    return {"operators": []}, answer.strip()


def _id_pattern(source_id):
    # Matches the ID with or without surrounding [ ], but not inside a longer ID (PETRINEX-1 vs PETRINEX-12)
    return re.compile(rf"\[?(?<![\w-]){re.escape(source_id)}(?![\w-])\]?")


def cited_sources(text, source_map):
    """Only the sources the answer actually cites; all of them if it cites none."""
    cited = {sid: info for sid, info in source_map.items() if _id_pattern(sid).search(text)}
    return cited or source_map


def link_sources(text, source_map, fmt="markdown"):
    """Turn citation IDs into links, as Markdown or HTML."""
    for sid, info in source_map.items():
        if fmt == "html":
            link = f'<a href="{info["url"]}" target="_blank">{sid}</a>'
        else:
            link = f"[{sid}]({info['url']})"
        text = _id_pattern(sid).sub(lambda _: link, text)
    return text
