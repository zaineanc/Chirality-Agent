// The data sources Atlas downloads (menu 3), as described on the Source info page. The links must include every
// URL the backend cites (a backend test checks this), so update both when a source changes.
export const SOURCES = [
  {
    name: "Petrinex public reference lists",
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
    notes: "Experimental and confidential volumes are left out of the public files, so totals may understate. Flared and vented gas are indicators of emissions, not emission measurements.",
    files: []
  },
  {
    name: "AER Well Licence List",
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
    regions: ["Alberta", "Saskatchewan"],
    provider: "Environment and Climate Change Canada",
    site: "https://open.canada.ca/data/en/dataset/a8ba14b7-7f23-462a-bdbb-83b0ef629823",
    summary: "Greenhouse gas emissions that every facility over the reporting threshold reports each year.",
    contains: [
      "Per facility and year since 2004: CO2, methane and other gases in tonnes CO2e, the reporting company, its Business Number and the facility's location and industry",
      "From 2022, the same broken down by source: combustion, flaring, venting, fugitive, industrial process..."
    ],
    usedFor: "Reported emissions: yearly totals, methane, the main sources and the largest facilities, for the Alberta and Saskatchewan facilities whose reporting company is one of our operators",
    updates: "Two CSVs (~21 MB), published once a year about 19 months after the reporting year; Atlas only downloads them again when they change",
    citedAs: ["GHGRP-n"],
    notes: "Only facilities over the reporting threshold report, so an operator's total understates its footprint. Companies are linked to Petrinex operators by exact name: subsidiaries and partnerships reporting under their own names can be missing for now.",
    files: []
  },
  {
    name: "Federal grants and contributions",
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
  }
];

// What no current source covers, and where it could come from (the agreed roadmap)
export const NOT_COVERED = [
  { variable: "Technology and emissions initiatives without federal funding", from: "Emissions Reduction Alberta projects, the Alberta Emission Offset Registry, company documents (thermal operators: AER in-situ presentations)" },
  { variable: "Formations of commingled wells (most producing wells)", from: "AER zone data (e.g. the ST37 well list)" },
  { variable: "Saskatchewan wells, facilities and integrity records (volumes are covered)", from: "Petrinex Saskatchewan infrastructure files, Saskatchewan Ministry of Energy and Resources" },
  { variable: "Operations outside Alberta and Saskatchewan", from: "BC, Manitoba and US regulators' data (not in scope)" },
  { variable: "Deal terms (price, reasons)", from: "Company press releases and announcements (the facilities moved are in the data)" },
  { variable: "Operational priorities", from: "Annual and sustainability reports, investor presentations, job postings on operators' own careers sites (thermal operators: AER in-situ presentations)" }
];
