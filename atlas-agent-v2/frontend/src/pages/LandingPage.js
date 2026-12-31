import React, { useEffect, useRef, useState } from "react";
import { C, FONT_DISPLAY, ui } from "../styles/theme";
import { ArrowUpRight, ChevronDown, ChevronLeft } from "lucide-react";
import Icon from "../components/common/Icon";
import Logo from "../components/common/Logo";
import ThemeToggle from "../components/common/ThemeToggle";
import { useTheme } from "../hooks/useTheme";
import DemoVideo from "../components/landing/DemoVideo";
import { LandingBackdrop, ScrollProgress, useScrollMotion } from "../components/landing/LandingMotion";
import Story from "../components/landing/Story";
import Devices from "../components/landing/Devices";
import Spotlight from "../components/landing/Spotlight";
import SignInDialog from "../components/landing/SignInDialog";

// The public front page, before signing in. Redesigned 2026-12-29 (user: "more modern", "avoid a boring grid style
// design", "get creative with the animations and how the application scrolls") as one scrolled story instead of rows of
// cards. Order: the hero (the headline rising word by word on load, one line, Sign in, the tour on video tilting flat as
// it scrolls up), the sources in one line; the story (components/landing/Story.js: one app window pinned beside the
// words, each page of Atlas wiping up into it as its words reach the reading line, segments under it to jump between
// them); three more pages as a list in large type that fills in as it scrolls by; Chirality Research's links; a closing
// sign-in that grows into place; the footer. Videos: components/landing/DemoVideo.js (posters only with reduced
// motion). Stills: public/landing/<name>-<theme>.jpg (whole app windows from the database copy, light and dark). The
// shared file in the footage is sample data on a real Canadian Natural well (the user's choice), said in one line under
// the videos. Footer pages: About, Contact, Privacy, Terms are placeholders; Data sources lists the real credits.
// "Sign in" opens the sign-in popup over the page (components/landing/SignInDialog.js); signing in (onSignIn) opens
// the app's Map. Motion lives in global.css (.landing-*) and
// components/landing/LandingMotion.js (scroll variables, backdrop, progress bar); with reduced motion everything stands
// still and shows at once.
const DISCLAIMER = "Demo footage. The shared file shown is sample data, not a file shared by Canadian Natural Resources.";
const HEADLINE = ["Western", "Canada's", "oil", "and", "gas", "data."];
const SOURCES = ["Petrinex", "Alberta Energy Regulator", "BC Energy Regulator", "Government of Saskatchewan",
                 "Crown land sales", "Government of Canada"];
// the story's steps, one per page of Atlas, in the order the window shows them
const STEPS = [
  { id: "landing-wells", video: "wells", window: "Atlas · Map", label: "Map",
    title: "Down to the wells you care about.",
    lead: "Pick an operator, a formation and a rate, and the map keeps only those wells. Open one for its production, " +
          "drilling days, stages, casing and frac water.",
    points: ["Every well, facility and pipeline the regulators publish for BC, Alberta and Saskatchewan",
             "The top 10, 25 or 100 producers in one click",
             "The table and the map stay in step"],
    alt: "Recording: the map filtered to Canadian Natural's Montney wells in BC, the top 10 listed, one well opened" },
  { id: "landing-shared", video: "shared", window: "Atlas · Shared", label: "Shared", note: DISCLAIMER,
    title: "Files operators choose to share.",
    lead: "An operator attaches a file to one of its wells and picks who sees it. Chirality reviews it, then it opens " +
          "in Atlas as a table beside the public record.",
    points: ["Find your wells by licence, location or UWI",
             "Public, or private for anonymous benchmarking only",
             "The file stays with the well after an operator change"],
    alt: "Recording: a well found by licence on the Shared page, its sample completion file opened as a table" },
  { id: "landing-operators", image: "operators", window: "Atlas · Operators", label: "Operators",
    title: "One company group at a time.",
    lead: "Production by product, type and area, its largest assets and its transfers.",
    alt: "The Operators page: an operator's production history, this month's figures and its top assets" },
  { id: "landing-snapshot", image: "snapshot", window: "Atlas · Snapshot", label: "Snapshot",
    title: "The basin this month.",
    lead: "Production by province, the largest operators, the biggest movers and recent deals.",
    alt: "The Snapshot page: production by province, the top operators, movers, transfers and land sales" },
  { id: "landing-benchmarks", image: "benchmarks", window: "Atlas · Benchmarks", label: "Benchmarks",
    title: "Drilling and completions against peers.",
    lead: "BC wells against peer wells. You see your own wells; other operators stay anonymous.",
    alt: "The Benchmarks dashboard: an operator's drilling and completion metrics against anonymous peers" },
  { id: "landing-transfers", image: "transfers", window: "Atlas · Transfers", label: "Transfers",
    title: "Every facility that changed hands.",
    lead: "With the wells and pipelines that went with it.",
    alt: "The Transfers timeline: facilities moved by month, mergers and the largest deals marked" }
];
// two pages in close-up (components/landing/Spotlight.js): what each covers, beside the page itself
const SPOTLIGHTS = [
  { id: "landing-incidents", name: "Incidents", image: "incidents", window: "Atlas · Incidents",
    line: "Every release the regulators record, matched to the company group behind the licence.",
    covers: [["Regulators", ["AER", "Saskatchewan", "BCER pipelines"]],
             ["Detail", ["Cause", "Failure type", "Substance", "Volume released", "Volume recovered"]],
             ["Impact", ["Injuries", "Sensitive areas", "Offsite", "Wildlife"]],
             ["Map", ["Each release as a point", "Beside the operator's wells"]]],
    alt: "The Incidents page: releases by month, the largest causes and the log of releases" },
  { id: "landing-land", name: "Land sales", image: "landsales", window: "Atlas · Land Sales",
    line: "Crown P&NG parcels offered and sold, who bought them and what they paid.",
    covers: [["Provinces", ["Alberta", "Saskatchewan", "British Columbia"]],
             ["Figures", ["Bonus", "Hectares", "$/ha", "By month"]],
             ["Buyers", ["Every bidder", "Joint bids at their share"]],
             ["Ahead", ["Alberta parcels offered at the next sales"]],
             ["Map", ["Parcels shaded by $/ha"]]],
    alt: "The Land Sales page: figures, bonus by month, the largest buyers and every sale" }
];
const MORE = [
  ["Exports", "CSV files with every column described: production, wells, frac jobs, chemicals and land sales."]
];
// Chirality Research's own site: its home, its papers, its services (each opens in a new tab)
const DISCOVER = [
  ["Chirality Research", "The research group that builds Atlas.", "https://chiralityresearch.org/"],
  ["Publications", "Papers and reports.", "https://chiralityresearch.org/publications/"],
  ["Services", "What Chirality Research offers.", "https://chiralityresearch.org/services/"]
];
const CREDITS = "Data: Petrinex (© Government of Alberta), Alberta Energy Regulator, BC Energy Regulator, " +
                "Government of Saskatchewan, Government of Canada.";
// the footer's columns: [heading, [[label, action]]]; an action is a section to scroll to ("#id") or a page ("page:key")
const FOOTER = [
  ["Atlas", [["Map", "#landing-wells"], ["Shared", "#landing-shared"], ["Operators", "#landing-operators"],
             ["Benchmarks", "#landing-benchmarks"], ["Transfers", "#landing-transfers"],
             ["Incidents", "#landing-incidents"], ["Land sales", "#landing-land"]]],
  ["Company", [["Chirality Research", "https://chiralityresearch.org/"],
               ["Publications", "https://chiralityresearch.org/publications/"],
               ["Services", "https://chiralityresearch.org/services/"], ["Contact", "page:contact"]]],
  ["Legal", [["Privacy policy", "page:privacy"], ["Terms of service", "page:terms"], ["Data sources", "page:sources"]]]
];
// the footer's pages: placeholders, except Data sources (the credits and licences Atlas works under)
const PAGES = {
  about: { title: "About Chirality Research", placeholder: true },
  contact: { title: "Contact", placeholder: true },
  privacy: { title: "Privacy policy", placeholder: true },
  terms: { title: "Terms of service", placeholder: true },
  sources: {
    title: "Data sources",
    lines: [
      ["Petrinex", "Volumes, facilities, wells and operator history for Alberta and Saskatchewan. © Government of Alberta; non-commercial use with acknowledgement."],
      ["Alberta Energy Regulator", "Licences, releases, inactive wells, locations, pipelines and frac disclosures. Used with attribution."],
      ["BC Energy Regulator", "Wells, production, drilling, completions, facilities, pipelines and incidents. Used with credit."],
      ["Government of Alberta", "Crown petroleum and natural gas land sales; the Alberta Township System (Open Government Licence – Alberta)."],
      ["Government of British Columbia", "Crown petroleum and natural gas sale results."],
      ["Government of Saskatchewan", "Wells, incidents, pipelines and dispositions (Standard Unrestricted Use Data Licence v2.0)."],
      ["Government of Canada", "Greenhouse gas reporting and federal grants (Open Government Licence – Canada)."],
      ["Maps", "Base map by OpenFreeMap; satellite imagery Sentinel-2 cloudless by EOX (CC BY-NC-SA 4.0)."]
    ]
  }
};
const YEAR = new Date().getFullYear();
// smooth scrolling, unless reduced motion is asked for
function scrollBehaviour() {
  if (window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return "auto";
  return "smooth";
}
const scrollTo = id => document.getElementById(id)?.scrollIntoView({ behavior: scrollBehaviour(), block: "start" });

export default function LandingPage({ mode, onSignIn }) {
  const { theme } = useTheme();
  const [signingIn, setSigningIn] = useState(false);  // the sign-in popup is open
  const openSignIn = () => setSigningIn(true);
  const [page, setPage] = useState(null);  // a footer page's key, or null for the front page
  const root = useRef(null);
  useScrollMotion(root);
  useEffect(() => { window.scrollTo(0, 0); }, [page]);
  // a footer link: open its page, or scroll to its section
  const go = action => {
    if (action.startsWith("page:")) {
      setPage(action.slice(5));
      return;
    }
    setPage(null);
    window.setTimeout(() => scrollTo(action.slice(1)), 0);
  };

  let body;
  if (page) body = <FooterPage page={PAGES[page]} onBack={() => setPage(null)} />;
  else body = <Front theme={theme} onSignIn={openSignIn} />;
  return (
    <>
    <div ref={root} style={s.page} className="landing-page">
      <LandingBackdrop />
      <header style={s.bar} className="nav-chrome">
        <button type="button" style={s.home} onClick={() => setPage(null)} aria-label="Atlas, front page">
          <Logo fontSize={22} byline="logo" />
        </button>
        <span style={s.barEnd}>
          <ThemeToggle />
          <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.barButton }} onClick={openSignIn}>
            Sign in
          </button>
        </span>
        <ScrollProgress />
      </header>
      {body}
      <Footer onGo={go} />
    </div>
    {signingIn && <SignInDialog mode={mode} onSignIn={onSignIn} onClose={() => setSigningIn(false)} />}
    </>
  );
}

// A run of headline words, each rising into place in turn (`from` = the first word's place in the whole headline)
function Words({ words, from }) {
  return words.map((word, i) => (
    <React.Fragment key={word}>
      <span className="landing-word" style={{ "--i": from + i }}>{word}</span>{" "}
    </React.Fragment>
  ));
}

function Front({ theme, onSignIn }) {
  return (
    <>
      <section style={s.hero} className="landing-hero-fade" aria-labelledby="landing-title">
        <h1 id="landing-title" style={s.title}>
          <span style={s.titleLine}><Words words={HEADLINE} from={0} /></span>
        </h1>
        <p style={s.lead} className="landing-in landing-in-2">
          Production, wells, transfers and land sales from Petrinex, the AER, the BCER and Saskatchewan, matched to the
          companies behind them.
        </p>
        <div style={s.heroActions} className="landing-in landing-in-3">
          <button type="button" style={{ ...ui.button, ...s.cta }} onClick={onSignIn}>Sign in</button>
          <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.cta }}
            onClick={() => scrollTo("landing-wells")}>
            What's in Atlas<Icon as={ChevronDown} />
          </button>
        </div>
      </section>
      <div style={s.heroVideo} className="landing-in landing-in-4">
        <div className="landing-tilt">
          <DemoVideo name="tour" title="Atlas"
            label="Recording: a tour of Atlas from the map through Operators, Snapshot, Water, Land Sales, Benchmarks and Shared" />
        </div>
        <p style={s.disclaimer}>{DISCLAIMER}</p>
      </div>

      <section style={s.sources} aria-label="Data sources">
        <span style={s.sourcesLabel}>Data from</span>
        {SOURCES.map(name => <span key={name} style={s.source}>{name}</span>)}
      </section>

      <div style={s.storyBox}>
        <Story steps={STEPS} theme={theme} smooth={scrollBehaviour()} />
      </div>

      <Devices theme={theme} />

      <section style={s.spots} aria-label="Incidents and land sales">
        {SPOTLIGHTS.map((spot, i) => <Spotlight key={spot.id} spot={spot} theme={theme} flip={i % 2 === 1} />)}
      </section>

      <section id="landing-more" style={s.more} aria-label="More in Atlas">
        {MORE.map(([name, line]) => (
          <div key={name} style={s.moreRow} className="landing-more-row">
            <h2 style={s.moreName} className="landing-fill">{name}</h2>
            <p style={s.moreLine}>{line}</p>
          </div>
        ))}
      </section>

      <section style={s.discover} className="landing-discover-box" aria-labelledby="landing-discover">
        <h2 id="landing-discover" style={s.discoverTitle}>From Chirality Research</h2>
        <div style={s.discoverList}>
          {DISCOVER.map(([name, line, href]) => (
            <a key={href} href={href} target="_blank" rel="noopener noreferrer" style={s.discoverLink}
              className="landing-discover">
              <span style={s.discoverName}>{name}</span>
              <span style={s.discoverLine}>{line}</span>
              <Icon as={ArrowUpRight} size={18} />
            </a>
          ))}
        </div>
      </section>

      <section style={s.close} className="landing-grow" aria-labelledby="landing-close">
        <h2 id="landing-close" style={s.closeTitle}>Sign in to Atlas</h2>
        <p style={s.closeText}>Atlas is open to Chirality Research's team and partner operators.</p>
        <button type="button" style={{ ...ui.button, ...s.cta }} onClick={onSignIn}>Sign in</button>
      </section>
    </>
  );
}

// A footer page: a placeholder (said plainly), or Data sources' credits
function FooterPage({ page, onBack }) {
  return (
    <main style={s.doc}>
      <button type="button" style={s.back} onClick={onBack}><Icon as={ChevronLeft} />Atlas</button>
      <h1 style={s.docTitle}>{page.title}</h1>
      {page.placeholder && (
        <p style={s.docText}>
          Placeholder. Chirality Research's {page.title.toLowerCase()} will go here. It isn't written yet and is not a
          legal document.
        </p>
      )}
      {page.lines && (
        <dl style={s.sourcesList}>
          {page.lines.map(([name, text]) => (
            <div key={name} style={s.sourceRow} className="landing-row">
              <dt style={s.sourceName}>{name}</dt>
              <dd style={s.sourceText}>{text}</dd>
            </div>
          ))}
        </dl>
      )}
    </main>
  );
}

// A footer link: a web address opens in a new tab; a section or page of this one is a button
function FooterLink({ label, action, onGo }) {
  if (action.startsWith("http")) {
    return (
      <a href={action} target="_blank" rel="noopener noreferrer" style={s.footerLink} className="landing-link">{label}</a>
    );
  }
  return (
    <button type="button" style={s.footerLink} className="landing-link" onClick={() => onGo(action)}>{label}</button>
  );
}

function Footer({ onGo }) {
  return (
    <footer style={s.footer}>
      <div style={s.footerTop} className="landing-footer">
        <div style={s.footerBrand}>
          <img src={`${process.env.PUBLIC_URL}/chirality-logo-white.gif`} alt="Chirality Research" style={s.footerLogo} />
          <span style={s.footerLine}>Atlas is built and run by Chirality Research.</span>
        </div>
        {FOOTER.map(([heading, links]) => (
          <nav key={heading} style={s.footerCol} aria-label={heading}>
            <span style={s.footerHead}>{heading}</span>
            {links.map(([label, action]) => <FooterLink key={label} label={label} action={action} onGo={onGo} />)}
          </nav>
        ))}
      </div>
      <div style={s.footerBottom}>
        <span>© {YEAR} Chirality Research</span>
        <span>{CREDITS}</span>
      </div>
    </footer>
  );
}

const WIDTH = 1200;   // px: the page's centred column
const GUTTER = 32;    // px: its side margins
const column = { width: "100%", maxWidth: WIDTH + 2 * GUTTER, margin: "0 auto", padding: `0 ${GUTTER}px`,
                 boxSizing: "border-box" };
const s = {
  page: { minHeight: "100vh", display: "flex", flexDirection: "column", background: C.bg, color: C.textSoft,
          overflowX: "clip" },
  bar: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16, padding: `14px ${GUTTER}px`,
         borderBottom: `1px solid ${C.line}`, position: "sticky", top: 0, zIndex: 5, background: C.bg },
  home: { background: "none", border: "none", padding: 0, cursor: "pointer" },
  barEnd: { display: "flex", alignItems: "center", gap: 14 },
  barButton: { padding: "6px 16px" },
  // the hero: a short headline in two beats (the second quieter), one line, two buttons, then the tour in its window
  hero: { ...column, maxWidth: 980, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center",
          gap: 22, paddingTop: "clamp(56px, 12vh, 128px)", paddingBottom: 48 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontWeight: 700, color: C.text, fontSize: "clamp(36px, 6.4vw, 76px)",
           lineHeight: 1.02, letterSpacing: "-0.035em", display: "flex", flexDirection: "column" },
  titleLine: { display: "block", textWrap: "balance" },
  lead: { margin: 0, fontSize: 18, lineHeight: 1.55, color: C.textSoft, maxWidth: 620 },
  heroActions: { display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 12, marginTop: 6 },
  cta: { padding: "11px 24px", fontSize: 15 },
  heroVideo: { ...column, display: "flex", flexDirection: "column", gap: 10 },
  disclaimer: { margin: 0, fontSize: 12.5, lineHeight: 1.5, color: C.muted, textAlign: "center" },
  // the sources in one quiet line (wraps on a narrow screen)
  sources: { ...column, display: "flex", flexWrap: "wrap", alignItems: "baseline", justifyContent: "center",
             gap: "8px 22px", paddingTop: 48, paddingBottom: 24 },
  sourcesLabel: { fontSize: 13, color: C.muted },
  source: { fontSize: 14, fontWeight: 600, color: C.textSoft },
  // the story: as wide as the page's column, with room above and below for the first and last steps to reach the line
  storyBox: { ...column, paddingTop: 24, paddingBottom: 24 },
  // three more pages: a list in large type, each name over a rule with its line beside it (under it on a phone)
  more: { ...column, display: "flex", flexDirection: "column", paddingTop: 0, paddingBottom: 56 },
  // the two spotlights, one under the other, the window on alternating sides
  spots: { ...column, display: "flex", flexDirection: "column", paddingTop: 56 },
  moreRow: { display: "grid", gridTemplateColumns: "minmax(0, 7fr) minmax(0, 5fr)", gap: "8px 40px",
             alignItems: "baseline", padding: "22px 0", borderTop: `1px solid ${C.line}` },
  moreName: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: "clamp(34px, 6vw, 76px)", fontWeight: 700, color: C.text,
              lineHeight: 1, letterSpacing: "-0.04em" },
  moreLine: { margin: 0, fontSize: 16, lineHeight: 1.5, maxWidth: 420 },
  // Chirality Research's site: a heading beside three link rows (stacked on a phone)
  discover: { ...column, display: "grid", gridTemplateColumns: "minmax(0, 5fr) minmax(0, 7fr)", gap: 40,
              paddingTop: 24, paddingBottom: 24 },
  discoverTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 26, fontWeight: 700, color: C.text,
                   letterSpacing: "-0.02em" },
  discoverList: { display: "flex", flexDirection: "column" },
  discoverLink: { display: "grid", gridTemplateColumns: "minmax(0, 2fr) minmax(0, 3fr) auto", alignItems: "center",
                  gap: 16, padding: "16px 0", borderTop: `1px solid ${C.line}`, textDecoration: "none",
                  color: C.textSoft },
  discoverName: { fontFamily: FONT_DISPLAY, fontSize: 18, fontWeight: 700, color: C.text },
  discoverLine: { fontSize: 15, lineHeight: 1.5 },
  close: { ...column, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 16,
           paddingTop: 96, paddingBottom: 112 },
  closeTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: "clamp(36px, 6vw, 72px)", fontWeight: 700,
                color: C.text, letterSpacing: "-0.035em", lineHeight: 1.02 },
  closeText: { margin: 0, fontSize: 17, maxWidth: 520, lineHeight: 1.5 },
  // a footer page
  doc: { ...column, maxWidth: 820 + 2 * GUTTER, paddingTop: 40, paddingBottom: 64, display: "flex",
         flexDirection: "column", gap: 16, alignItems: "flex-start" },
  back: { ...ui.linkBtn, fontSize: 14 },
  docTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 36, fontWeight: 700, color: C.text },
  docText: { margin: 0, fontSize: 16, lineHeight: 1.55 },
  sourcesList: { margin: 0, width: "100%" },
  sourceRow: { display: "grid", gridTemplateColumns: "220px minmax(0, 1fr)", gap: "4px 24px", padding: "14px 0",
               borderBottom: `1px solid ${C.line}` },
  sourceName: { fontWeight: 600, color: C.text, fontSize: 15 },
  sourceText: { margin: 0, fontSize: 15, lineHeight: 1.5 },
  // Chirality Research's footer: the company, then link columns; the copyright and data credits under them
  footer: { marginTop: "auto", borderTop: `1px solid ${C.line}`, background: C.bg, paddingTop: 40, paddingBottom: 24 },
  footerTop: { ...column, display: "grid", gridTemplateColumns: "minmax(0, 2fr) repeat(3, minmax(0, 1fr))", gap: 24 },
  footerBrand: { display: "flex", flexDirection: "column", gap: 6 },
  // Chirality Research's logo (white artwork: the theme's --company-logo filter darkens it on a light ground)
  footerLogo: { height: 36, width: "auto", alignSelf: "flex-start", display: "block", filter: "var(--company-logo)",
                marginBottom: 4 },
  footerLine: { fontSize: 13, lineHeight: 1.5, maxWidth: 280 },
  footerCol: { display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start" },
  footerHead: { fontSize: 13, fontWeight: 600, color: C.text },
  footerLink: { background: "none", border: "none", padding: 0, cursor: "pointer", fontFamily: "inherit", fontSize: 13,
                textDecoration: "none", color: C.textSoft, textAlign: "left" },
  footerBottom: { ...column, display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "6px 24px",
                  fontSize: 12, color: C.muted, marginTop: 28, paddingTop: 16, borderTop: `1px solid ${C.line}` }
};
