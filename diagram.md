# Atlas data flow

How public regulatory data becomes Atlas's map, pages, report and exports: what each update does, where it is stored,
and what reads it. (Rendered as a diagram on GitHub and in VS Code's Markdown preview with Mermaid support.)

```mermaid
flowchart LR
    subgraph SRC["Public sources"]
        P["Petrinex<br/><small>AB & SK volumes, wells, facilities</small>"]
        AER["Alberta Energy Regulator<br/><small>licences, releases, maps, decks</small>"]
        BC["BC Energy Regulator<br/><small>production, wells, incidents, land</small>"]
        SK["Saskatchewan registry<br/><small>well, incident, pipeline maps</small>"]
        GHG["ECCC GHGRP<br/><small>reported greenhouse gases</small>"]
        GR["Federal grants<br/><small>funded projects</small>"]
    end

    subgraph UPD["Update data: menu 3 or the Sources page (no LLM requests, one action at a time)"]
        direction TB
        S1["1 Sources: download, clean, check"] --> S2["2 Company groups"] --> S3["3 Conformed tables"]
        S3 --> S4["4 Summaries"] --> S5["5 Monthly series"] --> S6["6 Exports"]
        S6 --> S7["7 Map cache"] --> S8["8 Link suggestions"] --> S9["9 Statistics"]
    end

    subgraph DISK["Stored on disk"]
        BR[("Raw downloads<br/><small>data/bronze</small>")]
        DB[("SQLite database<br/><small>data/metafor.db</small><br/><small>cleaned sources, companies, conformed tables, summaries, update log</small>")]
        LAKE[("Parquet files<br/><small>data/lake</small><br/><small>per-well & per-facility volumes</small>")]
        VEC[("Document passages<br/><small>data/vector_db (FAISS)</small>")]
        MC[("Map cache<br/><small>data/cache</small>")]
        EX[("Export files<br/><small>data/exports</small>")]
    end

    subgraph API["Atlas backend (FastAPI, port 8000)"]
        BE["Map and pages · Report evidence in Python · Jobs · Exports"]
    end

    subgraph OUT["What you get"]
        WEB["Atlas in the browser<br/><small>Home map, Operator Data, Acquisitions, Incidents, Report, Exports, Sources</small>"]
        LLM["OpenRouter LLM<br/><small>1 request per report</small>"]
        MAIL["Report email"]
        XDB[("Export database<br/><small>monthly series (menu 8)</small>")]
    end

    P & AER & BC & SK & GHG & GR -- "downloaded; unchanged files skipped" --> S1

    S1 -- "raw files" --> BR
    S1 -- "tables" --> DB
    S1 -- "volumes" --> LAKE
    S1 -- "passages" --> VEC
    S2 & S3 & S4 & S5 -- "tables" --> DB
    S6 -- "CSV" --> EX
    S7 -- "cache" --> MC

    DB -- "SQL" --> BE
    LAKE -- "DuckDB" --> BE
    VEC -- "search" --> BE
    MC -- "loaded" --> BE
    EX -- "files" --> BE

    BE -- "pages" --> WEB
    BE -- "evidence" --> LLM
    LLM -- "answer" --> BE
    BE -- "sends" --> MAIL
    BE -- "copies" --> XDB

    classDef accent fill:#fff3cc,stroke:#a87700,stroke-width:2px,color:#17202b
    class LAKE accent
```

In gold: the per-well and per-facility volumes, kept as Parquet files and read with DuckDB (since 2026-11-05).

## Each stage

- **Public sources:** Petrinex, the Alberta and BC regulators, Saskatchewan's registry, ECCC and the federal grants
  database. Raw files are kept in `data/bronze`, and a file that hasn't changed isn't downloaded again.
- **Update data:** cleans each source and checks its quality; a source that fails keeps its previous data. Then it
  rebuilds company groups, the conformed tables, the summaries, the monthly series, the exports and the map cache.
- **Stored on disk:** SQLite holds almost everything. The two largest tables, monthly volumes per well and per
  facility, are Parquet files: one per province and month.
- **Atlas backend:** reads SQLite with SQL and the Parquet files with DuckDB. Every number in a report is computed in
  Python before the LLM sees it.
- **What you get:** the pages in the browser, a source-cited report (one LLM request, optionally emailed), CSV
  exports, and the monthly series in an export database.

## With a company database

- Setting `DB_TYPE` to SQL Server or Azure SQL moves the SQLite tables to the server, including the two volume tables;
  the Parquet files and DuckDB aren't used.
- The raw downloads, document passages, map cache and exports stay as files on the machine running Atlas.
- Menu 13 copies existing Parquet files into the server's database.
