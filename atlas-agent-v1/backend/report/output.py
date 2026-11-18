import re
import json


# A table line whose value the model left unquoted, e.g.  "sources":[BA-A5T7],[BA-A2J6]  (seen 2026-10-02). Values
# that are already valid JSON (a string, number, true/false/null, an object or a list of strings) don't match.
# (The check skips spaces itself: otherwise backtracking over the space after the colon gets every value past it.)
_UNQUOTED_VALUE = re.compile(
    r'^([ \t]*"[^"\n]+"[ \t]*:[ \t]*)(?![ \t]*(?:["{\d-]|true\b|false\b|null\b|\[\s*["{\d\]]))(\S[^\n]*?)(,?)[ \t]*$',
    re.MULTILINE)
# Citations in CJK lenticular brackets, e.g. 【VOLUMES-1】 (some models' habit) → [VOLUMES-1]
_CJK_CITATION = re.compile(r"【\s*([A-Z][\w-]*)\s*】")


def _repair_unquoted(text):
    """Quote table values the model left unquoted; the text is unchanged if there are none."""
    return _UNQUOTED_VALUE.sub(lambda m: f"{m.group(1)}{json.dumps(m.group(2).strip(), ensure_ascii=False)}{m.group(3)}", text)


def _decode_table(text):
    """(table, end) from the JSON at the start of `text`, or None. Retried once with unquoted values repaired."""
    for attempt in (text, None):
        if attempt is None:
            end = text.find("\n}")  # the table's closing brace: repair only the table, never the report after it
            fixed = text  # no closing brace found: nothing to repair
            if end > 0:
                fixed = _repair_unquoted(text[:end + 2])
            if fixed == text[:end + 2]:
                return None
            attempt = fixed + text[end + 2:]
        try:
            table, end = json.JSONDecoder().raw_decode(attempt)
        except json.JSONDecodeError as e:
            print("JSON extraction failed:", e)
            continue
        if isinstance(table, dict) and isinstance(table.get("operators"), list):
            if attempt is not text:
                print("JSON extraction: repaired unquoted values in the operator table.")
            return table, attempt[end:]
    return None


def split_answer(answer):
    """Split an LLM answer into (table, report). The prompt asks for JSON first, then Markdown.
    Conversational answers have no JSON and come back as ({"operators": []}, answer)."""
    # A space before each, so "pressure【VOLUMES-2】【GHGRP-1】" doesn't run into the word once linked
    def bracketed(m):
        """The citation as [SOURCE], after a space unless it starts the answer or follows one."""
        space = " "
        if m.start() == 0 or answer[m.start() - 1].isspace():
            space = ""
        return f"{space}[{m.group(1)}]"

    answer = _CJK_CITATION.sub(bracketed, answer)
    text = answer.strip()
    fenced = re.match(r"^```(?:json)?\s*", text)
    if fenced:
        text = text[fenced.end():]

    if text.startswith("{"):
        decoded = _decode_table(text)
        if decoded:
            table, rest = decoded
            report = re.sub(r"^```\s*", "", rest.strip())
            return table, report

    return {"operators": []}, answer.strip()


def _id_pattern(source_id):
    # Matches the ID with or without surrounding [ ], but not inside a longer ID (VOLUMES-1 vs VOLUMES-12)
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
