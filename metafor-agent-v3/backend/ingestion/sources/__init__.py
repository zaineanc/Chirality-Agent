from .petrinex import PetrinexSource

# Register new scrapers here — everything else (ingestion, retrieval, prompt) picks them up.
SOURCES = {source.key: source for source in [
    PetrinexSource(),
]}


def describe_sources():
    return "\n\n".join(f"- {s.name} (source key: \"{s.key}\")\n  {s.description}" for s in SOURCES.values())
