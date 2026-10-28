// The data sources Atlas downloads (menu 3), as described on the Source info page. The links must include every
// URL the backend cites (a backend test checks this), so update both when a source changes.
// Documents cited on the Data page and the Source info page
const LEARNING_AID = { label: "Petrinex learning aid", url: "https://www.petrinex.ca/media/4gfhoah5/pd_conventional_volumetrics_report.pdf" };
const AER_OIL = { label: "AER ST98 crude oil", url: "https://www.aer.ca/data-and-performance-reports/statistical-reports/alberta-energy-outlook-st98/crude-oil" };
const AER_BITUMEN = { label: "AER ST98 crude bitumen", url: "https://www.aer.ca/data-and-performance-reports/statistical-reports/alberta-energy-outlook-st98/crude-bitumen" };

export const SOURCES = [
  {
    name: "Petrinex public reference lists",
    short: "Reference lists",
    feeds: ["infrastructure", "water"],
    fresh: "Petrinex public reference",
    regions: ["Alberta"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/PD/Pages/default.aspx",
    summary: "Alberta's petroleum registry publishes lists of every registered company and every reporting facility.",
    contains: [
      "Business Associate (BA) Identifiers: every registered company, with its BA code, legal name and status (ACTIVE, AMALGAMATED, STRUCK...)",
      "Facility IDs: every reporting facility, with its code, name, location, licence, operational status and operator",
      "Field Codes and Field and Pool Codes: field and pool names and codes"
    ],
    usedFor: "Operator identity and status, operated infrastructure (facility types, locations, status), water handling facilities",
    updates: "PDF reports (~10,000 pages) that Petrinex regenerates daily",
    citedAs: ["BA-<BA code>", "FAC-<facility code>", "FACILITY-COUNT-n"],
    files: [
      { label: "BA Identifiers (PDF)", url: "https://www.petrinex.gov.ab.ca/bbreports/PRABAIdentifiers.pdf" },
      { label: "Facility IDs (PDF)", url: "https://www.petrinex.gov.ab.ca/bbreports/PRAFacilityIds.pdf" },
      { label: "Field Codes (PDF)", url: "https://www.petrinex.gov.ab.ca/bbreports/PRAFieldCodes.pdf" },
      { label: "Field and Pool Codes (PDF)", url: "https://www.petrinex.gov.ab.ca/bbreports/PRAFieldandPoolCodes.pdf" }
    ]
  },
  {
    name: "Petrinex volumetric data",
    short: "Volumes",
    feeds: ["production", "weighting", "water", "emissions", "areas"],
    fresh: "Petrinex volumetric",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/PD/Pages/default.aspx",
    summary: "Monthly volumes reported by every facility in Alberta and Saskatchewan: produced, injected, flared, vented and used as fuel.",
    contains: [
      "One file per province and production month since January 2022 (Alberta ~8 MB zipped, Saskatchewan ~3 MB)",
      "Saskatchewan gives operators their own 5-digit codes: Atlas links each to the Alberta company with the same name, so a company's totals cover both provinces (split by province in reports and exports)",
      "Atlas totals each month per operator, activity and product, and per reporting facility (with its type and location) for production, injection, flaring, venting and fuel; the files themselves aren't kept"
    ],
    usedFor: "Production (oil, gas, condensate), oil/gas weighting, produced and source water, water and steam injection, flared, vented and fuel gas; the monthly exports' breakdowns by facility type and by area",
    updates: "Published about a month after the production month; each update also re-downloads the last 12 months, because operators amend their volumes",
    citedAs: ["VOLUMES-n", "EMISSIONS-n"],
    notes: "The public file excludes oil sands mining and waste plants, and withholds confidential and experimental volumes and some facility types (see What production numbers cover below). Volumes are gross operated; gas is raw facility gas. Flared and vented gas are indicators of emissions, not emission measurements.",
    files: [{ label: "Learning aid: conventional volumetrics (PDF)", url: LEARNING_AID.url }]
  },
  {
    name: "AER Well Licence List",
    short: "Well licences",
    feeds: ["wells"],
    fresh: "AER data",
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/activity-and-data/licence-reports",
    summary: "Every well licence in Alberta, with its licensee and status.",
    contains: ["Licence number, licensee (BA code), licence status (Issued, Amended, Suspension, Abandoned, RecCertified...) and its date"],
    usedFor: "Well count by licence status, and licences newly issued in the last 12 months",
    updates: "CSV (~60 MB) that AER publishes daily",
    citedAs: ["WELLS-n"],
    notes: "These are licences, not producing wells: a licence can be for a well that was never drilled or no longer produces.",
    files: []
  },
  {
    name: "AER FIS Incident Release Report",
    short: "Releases",
    feeds: ["integrity"],
    fresh: "AER data",
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/activity-and-data/lists-and-activities/field-surveillance-incident-inspection-list",
    summary: "Releases recorded by AER's Field Inspection System.",
    contains: ["Date, source (pipeline, well, facility), cause, failure type, substance and volume released, and the licensee at the time"],
    usedFor: "Integrity events: releases by year, their sources, causes and failure types, and the largest recent release",
    updates: "CSV (~42 MB) that AER publishes monthly",
    citedAs: ["INCIDENTS-n"],
    notes: "Releases stay under the licensee at the time, so assets bought later don't bring their history with them. About 7,000 old releases without a licensee code are left out.",
    files: []
  },
  {
    name: "AER Inactive Well Licence List (Directive 013)",
    short: "Inactive wells",
    feeds: ["wells", "integrity"],
    fresh: "AER data",
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/regulating-development/rules-and-directives/directives/directive-013",
    summary: "Wells that are inactive under Directive 013 (suspension requirements for wells).",
    contains: ["Licence, licensee (BA code), UWI, inactive date, compliance status and AER risk class"],
    usedFor: "Inactive wells per operator and how many are non-compliant",
    updates: "Excel file (~12 MB) that AER publishes daily",
    citedAs: ["INACTIVE-n"],
    files: [{ label: "Inactive Well Licence List (XLSX)", url: "https://static.aer.ca/prd/data/codes/Inactive_Well_Licence_List.xlsx" }]
  },
  {
    name: "AER in-situ performance presentations",
    short: "In-situ decks",
    feeds: ["technology", "emissions", "water", "priorities"],
    fresh: null,
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/activity-and-data/in-situ-performance-presentations",
    summary: "Thermal oil-sands operators' yearly performance presentations to the AER, searched by meaning.",
    contains: [
      "One slide deck per scheme per year since 2021 (about 130), e.g. Firebag, Christina Lake, Foster Creek",
      "Atlas keeps each deck's text (not its charts) in the vector database and links it to the scheme's approval holder"
    ],
    usedFor: "Technology pilots, development plans, water use, emissions and compliance history of thermal operators, as passages in the report",
    updates: "About 25 new decks a year; each update downloads only new ones",
    citedAs: ["INSITU-<approval>-<year>-p<page>"],
    notes: "The operator's own statements, not figures Atlas computed. Only thermal (SAGD, cyclic steam) operators present.",
    files: []
  },
  {
    name: "Petrinex Business Associates",
    short: "Business associates",
    feeds: ["acquisitions"],
    fresh: "Petrinex Business Associates",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/public-data/apd/",
    summary: "Every company registered with Petrinex: its corporate status and, when it was amalgamated, the company it merged into.",
    contains: [
      "About 19,000 Alberta and 26,000 Saskatchewan companies, with their legal name and corporate status",
      "Official amalgamation records: 3,209 in Alberta and 1,018 in Saskatchewan, each with the code it merged into and the date"
    ],
    usedFor: "Company groups: Saskatchewan's amalgamations make the merged company part of its buyer's group (and its facility moves mergers); Alberta's are stored but not applied",
    updates: "Rebuilt by Petrinex every night; Atlas downloads both provinces' files (~0.8 MB each) on each update and keeps them only when they changed",
    citedAs: [],
    notes: "Groups also come from links we confirm by hand (reference/company_review.csv), which win over an amalgamation record.",
    files: []
  },
  {
    name: "Petrinex Facility Operator History",
    short: "Operator history",
    feeds: ["acquisitions"],
    fresh: "Petrinex Facility Operator History",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/public-data/apd/",
    summary: "Every Alberta and Saskatchewan facility's operators over time, month by month.",
    contains: [
      "For each facility: every operator it has had, and the production month each one took over (459,000 operator periods: 376,000 in Alberta, 84,000 in Saskatchewan)",
      "Atlas groups the changes by month: many facilities moving from one operator to another at once is a deal"
    ],
    usedFor: "Acquisition activity: facilities bought and sold, mergers (the seller's company was amalgamated into the buyer) and asset transfers, with dates and counterparties",
    updates: "Rebuilt by Petrinex every night; Atlas downloads both provinces' files (~7 MB and ~1.4 MB) on each update and keeps them only when they changed",
    citedAs: ["TRANSFERS-n"],
    notes: "Facility counts include inactive facilities, so they show a deal's size, not its production. Moves within a confirmed company group are left out. Saskatchewan's own amalgamation records aren't used yet, so a Saskatchewan merger shows as an asset transfer unless it is confirmed in our company links.",
    files: []
  },
  {
    name: "Petrinex Well Infrastructure",
    short: "Well infrastructure",
    feeds: ["wells", "areas"],
    fresh: "Petrinex Well Infrastructure",
    regions: ["Alberta", "Saskatchewan"],
    provider: "Petrinex",
    site: "https://www.petrinex.ca/public-data/apd/",
    summary: "Every Alberta and Saskatchewan well with its current status, licensee, field (Alberta) and pool.",
    contains: [
      "One entry per well event (a completed zone of a wellbore; about 824,000: 666,000 in Alberta, 158,000 in Saskatchewan): status (flowing, pumping, suspended, abandoned...; Saskatchewan: active, suspended...), fluid, licensee, the facility it reports to, field, pool, spud date and drilling direction",
      "Atlas counts wells by their current licensee"
    ],
    usedFor: "Well count by status (producing vs. suspended), producing areas (fields), producing zones (formations of single-zone wells), drilling activity",
    updates: "Rebuilt by Petrinex every night; Atlas downloads both provinces' files (~67 MB and ~13 MB) on each update and keeps them only when they changed",
    citedAs: ["WELLINFRA-n"],
    notes: "Most producing wells are commingled (several zones reported together), so their formation isn't given. Confidential wells hide their pool. Saskatchewan's file has no field names, so its producing areas are given as pools.",
    files: []
  },
  {
    name: "ECCC Greenhouse Gas Reporting Program (GHGRP)",
    short: "GHGRP",
    feeds: ["emissions"],
    fresh: "ECCC Greenhouse Gas",
    regions: ["Alberta", "Saskatchewan", "British Columbia"],
    provider: "Environment and Climate Change Canada",
    site: "https://open.canada.ca/data/en/dataset/a8ba14b7-7f23-462a-bdbb-83b0ef629823",
    summary: "Greenhouse gas emissions that every facility over the reporting threshold reports each year.",
    contains: [
      "Per facility and year since 2004: CO2, methane and other gases in tonnes CO2e, the reporting company, its Business Number and the facility's location and industry",
      "From 2022, the same broken down by source: combustion, flaring, venting, fugitive, industrial process..."
    ],
    usedFor: "Reported emissions: yearly totals, methane, the main sources and the largest facilities, for the Alberta, Saskatchewan and British Columbia facilities whose reporting company is one of our operators",
    updates: "Two CSVs (~21 MB), published once a year about 19 months after the reporting year; Atlas only downloads them again when they change",
    citedAs: ["GHGRP-n"],
    notes: "Only facilities over the reporting threshold report, so an operator's total understates its footprint. Companies are linked to Petrinex operators by exact name: subsidiaries and partnerships reporting under their own names can be missing for now.",
    files: []
  },
  {
    name: "Federal grants and contributions",
    short: "Federal grants",
    feeds: ["technology", "emissions"],
    fresh: "Federal grants",
    regions: ["Canada-wide"],
    provider: "Government of Canada",
    site: "https://open.canada.ca/data/en/dataset/432527ab-7aac-45b5-81d6-7597107a7013",
    summary: "Every federal grant and contribution agreement, published by the departments that fund them.",
    contains: [
      "Recipient, department, program, project title, agreement value and dates, with each amendment",
      "Atlas asks for our operators' names only (1.3 million agreements in all) and keeps each agreement's latest amended total"
    ],
    usedFor: "Federally funded technology and emissions projects (e.g. Emissions Reduction Fund, Energy Innovation Program, Clean Fuels, Strategic Innovation Fund)",
    updates: "Published quarterly; one query per update",
    citedAs: ["GRANTS-n"],
    notes: "Employment programs such as Canada Summer Jobs are left out. Values are committed agreement totals, not amounts paid.",
    files: [{ label: "Search grants and contributions", url: "https://search.open.canada.ca/grants/" }]
  },
  {
    name: "BC Energy Regulator data",
    short: "BC wells and volumes",
    feeds: ["production", "wells", "areas", "weighting", "infrastructure", "water", "acquisitions", "technology", "emissions",
            "integrity"],
    fresh: "BC volumes",
    regions: ["British Columbia"],
    provider: "BC Energy Regulator",
    site: "https://www.bcogc.ca/data-centre/",
    summary: "Monthly production, flaring, injection, completions, the well and facility lists with their locations, pipeline incidents and dormant wells for British Columbia (the Map page).",
    contains: [
      "Production by well and month since January 2022 (oil, condensate, gas, water; no operator in the file), the well list with its current status and operator, drilling events, and each facility's operators over time",
      "BC operators get their own codes (BC + 5 digits): Atlas links each to the Alberta company with the same name, so a company's totals cover every province (split by province in reports and exports)",
      "Volumes are credited to each well's current operator (BCER publishes no per-well operator history), so a well bought recently shows its whole history under its buyer",
      "Flared and vented gas from facility receipts (mostly gas plants and compressor stations), credited to the facility's operator that month",
      "Water and gas injection and disposal per well, with the scheme type (e.g. waterflood pressure maintenance); production by formation; completion and workover records (fracs) since 2022",
      "The facility list (every status; cancelled permits left out of counts and the map) and production per facility from facility receipts, credited to the facility's operator that month",
      "Locations: each well's surveyed coordinates; a facility takes a well's at the same site, else its NTS unit's centre or the wells in its section (shown as approximate)",
      "Pipeline incidents (the Incidents in BC map: pipelines only) and the dormant well list (BC's dormancy rule, not Alberta's inactive list); their operators are names, linked to codes by exact name",
      "Permitted pipeline routes (6,145 segments, ~21,500 km): routes recorded since July 2016, which include older pipelines whose route was recorded since; not every older pipeline. Contains information licensed under the Open Government Licence – British Columbia"
    ],
    usedFor: "British Columbia production, oil/gas weighting, water injected and disposed, flaring and venting, wells by status, producing areas, formations and drilling, fracs, facilities, pipeline incidents, dormant wells, facility moves between operators, and the Map page",
    updates: "Production is published monthly, the well and facility files about weekly; each update downloads the files that changed",
    citedAs: ["BCER-n"],
    notes: "Internal use only: BCER's terms say its material may not be reproduced or redistributed without the Province of British Columbia's permission. Spills at wells and facilities aren't published by operator (only pipeline incidents are). Fuel gas isn't loaded: some facilities report their whole throughput as fuel. Horizontal wells are recognised by their name (HZ). Facility production comes from facility receipts (about 99% of the wells' gas).",
    files: [
      { label: "Production (prod_csv.zip)", url: "https://iris.bcogc.ca/download/prod_csv.zip" },
      { label: "Wells and drilling (drill_csv.zip)", url: "https://iris.bcogc.ca/download/drill_csv.zip" },
      { label: "Facility index (facindex.csv)", url: "https://iris.bcogc.ca/download/facindex.csv" },
      { label: "Incidents in BC (map service)", url: "https://geoweb-ags.bc-er.ca/arcgis/rest/services/OPERATIONAL/INCIDENT_LOCATION_PT/FeatureServer/0" },
      { label: "Dormant well population (CSV)", url: "https://reports.bc-er.ca/ogc/f?p=200:81::CSV" },
      { label: "Pipeline segments (map service)", url: "https://geoweb-ags.bc-er.ca/arcgis/rest/services/PASR/PASR_PL_SEGMENT_LN/FeatureServer/0" },
      { label: "Open Government Licence – British Columbia", url: "https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc" }
    ]
  },
  {
    name: "BC petroleum and natural gas tenure",
    short: "BC land (PNG titles)",
    feeds: ["acquisitions"],
    regions: ["British Columbia"],
    provider: "Government of British Columbia",
    site: "https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad",
    summary: "The Provincial Oil and Gas Tenure Registry Extract: every Crown petroleum and natural gas title in British Columbia, its holders and its land (the Map page's Land layer).",
    contains: [
      "Each title's type, status, issue date, term, first-term end, area, bonus paid and $/ha; its holders with their shares; its land by NTS unit or DLS section; its rights by zone; and its wells",
      "Atlas draws each active title's land from its tract locations (NTS units exactly; DLS sections fitted to BC wells' surveyed locations), since the registry's title polygons aren't open; drawn areas match the registry's hectares within about 1%",
      "Holders are company names, linked to codes by exact name; a title takes the colour of its largest holder"
    ],
    usedFor: "The Map page's Land layer, a title's details and the land inside a drawn area (hectares by holder, titles whose first term ends within a year, titles without wells)",
    updates: "Published monthly; each update downloads it when it changed",
    citedAs: [],
    notes: "Contains information licensed under the Open Government Licence – British Columbia. Crown titles only, non-confidential records.",
    files: [
      { label: "Tenure registry extract (ips_extract.zip)", url: "https://catalogue.data.gov.bc.ca/dataset/300c0980-b5e3-4202-b0da-d816f14fadad/resource/c212a8a7-c625-4464-b9c8-4527c843f52f/download/ips_extract.zip" },
      { label: "Open Government Licence – British Columbia", url: "https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc" }
    ]
  },
  {
    name: "Alberta Township System (ATS v4.1)",
    short: "Alberta township grid",
    feeds: [],
    regions: ["Alberta"],
    provider: "Government of Alberta",
    site: "https://geospatial.alberta.ca/titan/rest/services/base/alberta_township_system/MapServer",
    summary: "Alberta's official survey grid: every township, section, quarter section and legal subdivision (the Map page's Township grid layer).",
    contains: [
      "Township outlines with township, range and meridian (7,237 townships), fetched once and kept",
      "Sections, quarters and legal subdivisions with their labels, drawn straight from the province's map service when zoomed in"
    ],
    usedFor: "The Map page's Township grid layer in Alberta",
    updates: "The grid rarely changes: Atlas fetches the townships the first time the layer is switched on",
    citedAs: [],
    notes: "Open Government Licence – Alberta. A township in both this grid and Canada's is drawn from this one.",
    files: [
      { label: "Open Government Licence – Alberta", url: "https://open.alberta.ca/licence" }
    ]
  },
  {
    name: "Dominion Land Survey grid",
    short: "DLS township grid",
    feeds: [],
    regions: ["Saskatchewan", "British Columbia"],
    provider: "Indigenous Services Canada",
    site: "https://geo.sac-isc.gc.ca/geomatics/rest/services/ATRIS_PRD/DOMINION_LAND_SURVEY_E/MapServer",
    summary: "The federal grid of Dominion Land Survey townships across Manitoba, Saskatchewan, Alberta and BC's Peace River Block (the Map page's Township grid layer outside Alberta).",
    contains: [
      "Township outlines with township, range and meridian, every meridian E1 to W6 (22,137 townships), fetched once and kept"
    ],
    usedFor: "The Map page's Township grid layer outside Alberta",
    updates: "The grid rarely changes: Atlas fetches it the first time the layer is switched on",
    citedAs: [],
    notes: "Published on Indigenous Services Canada's ATRIS map service; no licence is stated on the service. Townships only (no sections).",
    files: []
  },
  {
    name: "AER spatial files",
    short: "AB well, facility and pipeline locations",
    feeds: ["infrastructure", "integrity"],
    regions: ["Alberta"],
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/data-and-performance-reports/statistical-reports/st37",
    summary: "Where Alberta's wells, facilities, releases and pipelines are, for the Map page.",
    contains: [
      "ST37 List of Wells in Alberta: each well licence's surface latitude and longitude (540,000 licences)",
      "ST102 Facility List: each facility's point, by its Petrinex facility ID (125,000 facilities, every status)",
      "The release (FIS) file: a point for each release, joined to AER's release table by incident number",
      "The Enhanced Pipeline file: every licensed pipeline segment's route (323,000 segments), with its licensee's code, substance, status, diameter and material; low-pressure distribution lines aren't in it"
    ],
    usedFor: "The Map page in Alberta: wells, facilities, releases, inactive wells, operator changes and pipelines, their details and the totals of an area drawn on the map",
    updates: "ST37, ST102 and the pipeline file are published monthly; each update downloads the files that changed",
    citedAs: [],
    notes: "Alberta Energy Regulator data, used internally with the AER named as the source. Reselling or redistributing whole files needs the AER's written permission.",
    files: [
      { label: "ST37 wells (Excel)", url: "https://static.aer.ca/prd/documents/sts/st37/ST_37_Excel.zip" },
      { label: "ST102 facilities (shapefile)", url: "https://static.aer.ca/prd/data/codes/ST102-SHP.zip" },
      { label: "Releases (shapefile)", url: "https://static.aer.ca/prd/documents/data/FIS_EDD_SHP.zip" },
      { label: "Pipelines (shapefile)", url: "https://static.aer.ca/prd/data/pipeline/Pipelines_SHP.zip" },
      { label: "AER copyright and disclaimer", url: "https://www.aer.ca/copyright-and-disclaimer" }
    ]
  },
  {
    name: "Saskatchewan petroleum and pipeline maps",
    short: "SK well, incident and pipeline locations",
    feeds: ["infrastructure", "integrity"],
    regions: ["Saskatchewan"],
    provider: "Government of Saskatchewan",
    site: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer",
    summary: "Where Saskatchewan's wells, incidents and pipelines are, from the Ministry of Energy and Resources' map services, for the Map page.",
    contains: [
      "Every well completion's surface latitude and longitude, its formation and pool (matched to Petrinex's Saskatchewan well IDs)",
      "Oil and gas incidents since 1961, each a point with its land location and the reporting company's code (volumes are given without a unit)",
      "Licensed pipelines and flowlines (about 100,000 segments) with their owner's code, substance and status",
      "Saskatchewan facilities have no published coordinates under their Petrinex IDs: Atlas places each at the wells of its section"
    ],
    usedFor: "The Map page in Saskatchewan: wells, facilities, incidents, operator changes and pipelines, their details and the totals of an area drawn on the map",
    updates: "Refreshed about daily by the ministry; each update downloads the layers again and keeps them only when they changed",
    citedAs: [],
    notes: "Contains information licensed under the Government of Saskatchewan Standard Unrestricted Use Data Licence (Version 2.0). The pipeline service states no licence: taken to be the same ministry's licence, not yet confirmed with the ministry.",
    files: [
      { label: "Petroleum map service", url: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Petroleum/MapServer" },
      { label: "Pipelines map service", url: "https://gis.saskatchewan.ca/arcgis/rest/services/Economy/Pipelines/MapServer" },
      { label: "Standard Unrestricted Use Data Licence v2.0", url: "https://gisappl.saskatchewan.ca/Html5Ext/Resources/GOS_Standard_Unrestricted_Use_Data_Licence_v2.0.pdf" }
    ]
  }
];

// The brief's variables (CLAUDE.md "The brief it is working toward") and how far the data covers each, for the
// Data sources page's coverage matrix. A source's `feeds` lists the variables it supplies. status: covered | partial |
// limited. Keep in step with CLAUDE.md's status line and NOT_IN_DATA in backend/report/prompt.py.
export const BRIEF = [
  { key: "production", label: "Production", status: "covered", note: "Monthly oil, condensate, gas and water, Alberta, Saskatchewan and British Columbia, from 2022 (not oil sands mining)" },
  { key: "wells", label: "Well count", status: "covered", note: "Wells by status (producing, thermal, injection, suspended, abandoned), licences and inactive wells" },
  { key: "areas", label: "Producing areas and formations", status: "partial", note: "Areas by Petrinex field and pool (BCER area in British Columbia); Alberta formations only for single-zone wells (most producing wells are commingled); British Columbia production by formation" },
  { key: "weighting", label: "Oil vs. gas weighting", status: "covered", note: "Liquids share of production in boe" },
  { key: "infrastructure", label: "Operated infrastructure", status: "partial", note: "Facilities by type and status; British Columbia pipeline routes on the Map page (routes recorded since 2016); Alberta and Saskatchewan pipelines not yet" },
  { key: "water", label: "Produced-water indicators", status: "covered", note: "Water produced, injected (British Columbia: injected and disposed) and from source wells; water handling facilities" },
  { key: "acquisitions", label: "Acquisition activity", status: "partial", note: "Facilities bought and sold, mergers and amalgamations; deal terms aren't in the data" },
  { key: "technology", label: "Technology initiatives", status: "partial", note: "Federally funded projects, thermal operators' AER presentations, and British Columbia fracs and injection schemes" },
  { key: "emissions", label: "Emissions initiatives", status: "partial", note: "Reported GHG emissions, flaring and venting (British Columbia: facility receipts, no fuel gas), federally funded projects; unfunded initiatives not yet" },
  { key: "integrity", label: "Integrity events", status: "covered", note: "AER releases and inactive wells (Alberta); BC pipeline incidents and dormant wells (on the Map page; BC spills at wells and facilities aren't published by operator)" },
  { key: "priorities", label: "Operational priorities", status: "limited", note: "Only thermal operators' AER presentations state plans; company documents would fill it" }
];

// What the production numbers (Data page, reports, exports) cover and how to read them. Every statement names where
// it comes from: a published document (link) or how Atlas calculates (no link). No company names: the target list is
// confidential. Checked figures carry the date they were checked.
export const PRODUCTION_COVERAGE = {
  summary: [
    "Volumes the company group's operated facilities report to Petrinex, Alberta and Saskatchewan; British Columbia from the BC Energy Regulator",
    "Not included: oil sands mining, natural gas liquids from gas plants, other provinces and countries",
    "Gas is raw gas as facilities report it: it doesn't match company-reported gas"
  ],
  included: [
    { text: "Oil, condensate, gas and water each facility reports to Petrinex as produced, for the facilities the company group operates. Petrinex's OIL product is \"Crude Oil, Crude Bitumen\", so in-situ bitumen counts as oil.",
      sources: [LEARNING_AID] },
    { text: "Alberta and Saskatchewan, January 2022 to the latest month Petrinex has published; British Columbia from the BC Energy Regulator, credited to each well's current operator.", sources: [] },
    { text: "Checked 2026-10-05: Alberta oil in Atlas for 2025 was 2,484.7 thousand bbl/day; AER reports 547.7 crude oil + 1,950.0 in-situ bitumen = 2,497.7 (0.5% apart).",
      sources: [AER_OIL, AER_BITUMEN] }
  ],
  excluded: [
    { text: "Oil sands mining. Petrinex: the download \"excludes Waste Plant and Oil Sands volumetric reporting\". In-situ projects still appear in the file; mined bitumen doesn't (AER: 1,768.1 thousand bbl/day in Alberta in 2025). Companies with mines show only their other production.",
      sources: [LEARNING_AID, AER_BITUMEN] },
    { text: "Natural gas liquids recovered at gas plants (ethane, propane, butane...): only oil and condensate count as liquids here, so a company's \"crude oil and NGLs\" total is higher.",
      sources: [] },
    { text: "Volumes the public file withholds: confidential and experimental volumes, and terminals, meter stations, pipelines, custom treating, refineries and gas plant fractionation.",
      sources: [LEARNING_AID] },
    { text: "Production outside Alberta, Saskatchewan and British Columbia (other provinces, offshore, international).", sources: [] }
  ],
  reading: [
    { text: "Gross operated: 100% of what the group's operated facilities report, not the company's own share. Companies usually report their share before royalties, so the two differ where partners own part of a facility.",
      sources: [] },
    { text: "Gas is raw gas as each facility reports it. Checked 2026-10-05 against two companies' Q2 2026 reports, it didn't match their reported gas (lower for one, higher for the other) and the reason isn't established: don't quote it as a company's gas production.",
      sources: [] },
    { text: "Units: liquids in m³ and gas in 10³m³, as Petrinex reports them. Barrels = m³ × 6.2898; gas boe = 10³m³ × 35.3147 ÷ 6. Per day = the month's total ÷ its days (an average).",
      sources: [LEARNING_AID] },
    { text: "Total production is in barrels of oil equivalent (boe): oil and condensate in barrels plus gas converted at 6 Mcf to 1 barrel, the convention companies use in their reports. It's an energy equivalence, not a value equivalence: the same boe/day can be worth very different amounts depending on the oil and gas mix.",
      sources: [] },
    { text: "Operators amend recent months; each update re-downloads the last 12 months, so the latest months can still change.", sources: [] }
  ]
};

// What no current source covers, and where it could come from (the agreed roadmap)
export const NOT_COVERED = [
  { variable: "Oil sands mining volumes", from: "Not in Petrinex's public volumetric file; AER statistical reports or company quarterly reports" },
  { variable: "Natural gas liquids recovered at gas plants", from: "Petrinex's NGL and Marketable Gas Volumes download (not checked yet) or company reports" },
  { variable: "Technology and emissions initiatives without federal funding", from: "Emissions Reduction Alberta projects, the Alberta Emission Offset Registry, company documents (thermal operators: AER in-situ presentations)" },
  { variable: "Formations of commingled wells (most producing wells)", from: "AER zone data (e.g. the ST37 well list)" },
  { variable: "Saskatchewan facility list and integrity records (volumes, wells and operator history are covered)", from: "Petrinex Saskatchewan infrastructure files, Saskatchewan Ministry of Energy and Resources" },
  { variable: "BC spills at wells and facilities (pipeline incidents and dormant wells are covered)", from: "BCER's incident records (not published by operator)" },
  { variable: "BC fuel gas", from: "BCER facility receipts, once their lease-fuel figures are checked facility by facility" },
  { variable: "Operations outside Alberta, Saskatchewan and British Columbia", from: "Manitoba and US regulators' data (not in scope)" },
  { variable: "Deal terms (price, reasons)", from: "Company press releases and announcements (the facilities moved are in the data)" },
  { variable: "Operational priorities", from: "Annual and sustainability reports, investor presentations, job postings on operators' own careers sites (thermal operators: AER in-situ presentations)" }
];
