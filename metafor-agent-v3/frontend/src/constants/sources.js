// The data sources Atlas downloads (menu 3), as described on the Source info page. The links must include every
// URL the backend cites (a backend test checks this), so update both when a source changes.
export const SOURCES = [
  {
    name: "Petrinex public reference lists",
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
    provider: "Petrinex",
    site: "https://www.petrinex.ca/PD/Pages/default.aspx",
    summary: "Monthly volumes reported by every facility in Alberta: what was produced, injected, flared, vented and used as fuel.",
    contains: [
      "One file per production month since January 2022 (~8 MB zipped)",
      "Atlas totals each month per operator, activity and product; the files themselves aren't kept"
    ],
    usedFor: "Production (oil, gas, condensate), oil/gas weighting, produced and source water, water and steam injection, flared, vented and fuel gas",
    updates: "Published about a month after the production month; each update also re-downloads the last 12 months, because operators amend their volumes",
    citedAs: ["VOLUMES-n", "EMISSIONS-n"],
    notes: "Experimental and confidential volumes are left out of the public files, so totals may understate. Flared and vented gas are indicators of emissions, not emission measurements.",
    files: []
  },
  {
    name: "AER Well Licence List",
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
    provider: "Alberta Energy Regulator",
    site: "https://www.aer.ca/regulating-development/rules-and-directives/directives/directive-013",
    summary: "Wells that are inactive under Directive 013 (suspension requirements for wells).",
    contains: ["Licence, licensee (BA code), UWI, inactive date, compliance status and AER risk class"],
    usedFor: "Inactive wells per operator and how many are non-compliant",
    updates: "Excel file (~12 MB) that AER publishes daily",
    citedAs: ["INACTIVE-n"],
    files: [{ label: "Inactive Well Licence List (XLSX)", url: "https://static.aer.ca/prd/data/codes/Inactive_Well_Licence_List.xlsx" }]
  }
];

// What no current source covers, and where it could come from (the agreed roadmap)
export const NOT_COVERED = [
  { variable: "Technology and emissions initiatives", from: "Federal grants and contributions, Emissions Reduction Alberta projects, the Alberta Emission Offset Registry, company documents" },
  { variable: "Measured emissions (CO2e, methane)", from: "ECCC Greenhouse Gas Reporting Program facility data" },
  { variable: "Producing areas and formations", from: "AER ST37 well list and ST103 code lists" },
  { variable: "Acquisition activity", from: "Company press releases and announcements (partly: amalgamations in the BA list)" },
  { variable: "Operational priorities", from: "Annual and sustainability reports, investor presentations, job postings on operators' own careers sites" }
];
