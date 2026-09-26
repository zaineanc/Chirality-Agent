import hashlib
from langchain_core.documents import Document

# Chunking for tabular sources (e.g. Petrinex code lists).
#
# Rows are grouped into chunks at boundaries chosen by the rows' own content, not by position.
# Adding or removing a row then only changes the chunk(s) around it, so on the next update every
# other chunk has identical text and its embedding can be reused instead of recomputed.


def _stable_hash(text):
    return int(hashlib.md5(text.encode("utf-8")).hexdigest(), 16)


def split_records(lines, is_record_start):
    """[(line, page)] for a whole document → [(record_text, page)].
    A record is a record-start line plus the wrapped lines after it, including lines carried over
    onto the next page. Nothing is dropped: lines before the very first record start join that record."""
    records, leading = [], []
    for line, page in lines:
        if not line.strip():
            continue
        if is_record_start(line):
            records.append(["\n".join(leading + [line]), page])
            leading = []
        elif records:
            records[-1][0] += "\n" + line
        else:
            leading.append(line)
    if leading:
        records.append(["\n".join(leading), lines[0][1]])
    return [tuple(r) for r in records]


def pack_records(records, min_chars=250, max_chars=500, divisor=4):
    """records: [(text, page)] → [[(text, page), ...], ...] chunks of whole records.
    A chunk ends after a record whose hash is divisible by `divisor` once it has `min_chars`,
    or before a record that would push it past `max_chars`."""
    chunks, current, size = [], [], 0
    for text, page in records:
        if current and size + len(text) + 1 > max_chars:
            chunks.append(current)
            current, size = [], 0
        current.append((text, page))
        size += len(text) + 1
        if size >= min_chars and _stable_hash(text) % divisor == 0:
            chunks.append(current)
            current, size = [], 0
    if current:
        chunks.append(current)
    return chunks


def chunk_records_to_documents(records, metadata, **pack_kwargs):
    """Pack [(text, page)] records into Documents; each chunk is cited by the page of its first record."""
    return [
        Document(page_content="\n".join(text for text, _ in chunk), metadata={**metadata, "page": chunk[0][1]})
        for chunk in pack_records(records, **pack_kwargs)
    ]
