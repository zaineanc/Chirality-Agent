# Atlas data flow

How public regulator data and operators' shared files become Atlas's map, pages and exports. (Rendered as a diagram on
GitHub and in VS Code's Markdown preview with Mermaid support.)

```mermaid
flowchart LR
    subgraph SRC["Public sources"]
        P["Petrinex<br/><small>AB & SK volumes, wells, facilities</small>"]
        AER["Alberta Energy Regulator<br/><small>licences, releases, locations, frac files</small>"]
        BC["BC Energy Regulator<br/><small>production, wells, completions, frac, tests</small>"]
        SK["Saskatchewan<br/><small>well, incident, pipeline maps</small>"]
        LAND["Crown land sales<br/><small>AB, SK, BC</small>"]
        RIGHTS["Crown mineral rights<br/><small>AB, SK, BC</small>"]
        FED["ECCC GHGRP, federal grants"]
    end

    OPS["Operators<br/><small>shared files (mock)</small>"]

    subgraph UPD["Update: menu 3 (manual, one at a time)"]
        direction TB
        S1["Sources: Petrinex, Alberta, Saskatchewan, BC, federal, land"] --> S2["Company groups, link suggestions"]
        S2 --> S3["Conformed tables"] --> S4["Transfers, summaries"] --> S5["Monthly series"] --> S6["Statistics"]
        S6 --> S7["Exports, map cache"] --> S8["Health check"]
    end

    subgraph DISK["Stored on disk (data/)"]
        BR[("Raw downloads<br/><small>bronze/</small>")]
        DB[("SQLite<br/><small>atlas.db</small>")]
        LAKE[("Parquet<br/><small>lake/: per-well & per-facility volumes</small>")]
        DL[("Dead letters<br/><small>rows dropped or failing a check</small>")]
        SH[("Shared files<br/><small>shared/</small>")]
        MC[("Map cache<br/><small>cache/</small>")]
        EX[("Exports<br/><small>exports/: CSV + Parquet</small>")]
    end

    BE["Atlas backend<br/><small>FastAPI :8000, every number computed in Python</small>"]
    WEB["Atlas in the browser<br/><small>Map, Operators, industry views, Benchmarks, Shared, Transfers, Incidents, Exports</small>"]
    XDB[("Export database<br/><small>monthly series (menu 6)</small>")]

    P & AER & BC & SK & LAND & RIGHTS & FED -- "unchanged files skipped" --> S1
    S1 -- "raw files" --> BR
    S1 -- "tables" --> DB
    S1 -- "volumes" --> LAKE
    S1 -- "dropped rows" --> DL
    S2 & S3 & S4 & S5 -- "tables" --> DB
    S6 -- "files" --> EX
    S7 -- "cache" --> MC

    OPS -- "upload, checked against a data contract" --> BE
    BE -- "files, valid rows" --> SH
    BE -- "bad rows" --> DL

    DB -- "SQL" --> BE
    LAKE -- "DuckDB" --> BE
    MC & EX & SH & DL --> BE
    BE -- "pages" --> WEB
    BE -- "copies" --> XDB
```

## Each stage

- **Sources:** each regulator's published files, downloaded as they are (no scraping, no logins). A file that hasn't
  changed isn't downloaded again; a source that fails keeps its previous data.
- **Update:** cleans and checks each source, then rebuilds company groups, conformed tables (every province in one
  shape), transfers, summaries, monthly series, exports and the map cache. Rows a source drops for a quality reason go
  to the dead-letter queue.
- **Shared files (mock):** an operator's upload is tied to a well, facility or pipeline, marked public or private, and
  reviewed. A table that follows a data contract has its valid rows stored and its bad rows sent to review.
- **Storage:** SQLite holds almost everything; the two largest tables (monthly volumes per well and per facility) are
  Parquet files, one per province and month.

## With a company database

Setting `DB_TYPE` to SQL Server or Azure SQL moves the SQLite tables, the volume tables included, to the server. Raw
downloads, shared files, the map cache and exports stay as files on the machine running Atlas. An update (menu 3)
loads the volumes into the server's database.
