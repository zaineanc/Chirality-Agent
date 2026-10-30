from ..pipeline.step1_sources.petrinex_reference import PetrinexSource
from ..pipeline.step1_sources.aer_insitu import AerInsituSource

# Document sources, downloaded by the update (menu 3). Narrative text (embed = True) goes into the vector DB to be
# searched by meaning; the Petrinex lists are structured rows, stored in SQLite and looked up by exact code, so they
# aren't embedded (embed = False). Register new document sources here.
SOURCES = {source.key: source for source in [
    PetrinexSource(),
    AerInsituSource(),
]}
EMBEDDED = [key for key, source in SOURCES.items() if source.embed]


def describe_sources():
    return "\n\n".join(f"- {s.name} (source key: \"{s.key}\")\n  {s.description}" for s in SOURCES.values())
