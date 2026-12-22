import React, { useEffect, useRef, useState } from "react";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";
import { ArrowUpRight, ChevronDown, ChevronLeft } from "lucide-react";
import Icon from "../components/common/Icon";
import Logo from "../components/common/Logo";
import ThemeToggle from "../components/common/ThemeToggle";
import { useTheme } from "../hooks/useTheme";
import DemoVideo from "../components/landing/DemoVideo";
import { LandingBackdrop, ScrollProgress, useScrollMotion } from "../components/landing/LandingMotion";

// The public front page, before signing in (2026-12-04, after barreltrace.ca's rhythm: a short two-beat headline, the
// product itself in a window, then sections that each pair footage with a few plain words). Order: the hero (headline,
// Sign in, a tour of the app on video), the sources in one line, two video sections (filtering the map down to wells;
// opening a file an operator shared), four pages as stills, three more in a row, Chirality Research's links, a closing
// sign-in, the footer. Videos: components/landing/DemoVideo.js (poster only with reduced motion). Stills:
// public/landing/<name>-<theme>.jpg (whole app windows from the database copy, light and dark). The shared file in the
// footage is sample data on a real Canadian Natural well (the user's choice), said in one line under the videos.
// Footer pages: About, Contact, Privacy, Terms are placeholders; Data sources lists the real credits. "Sign in" opens
// the sign-in page (onSignIn), then the app's Map. Motion: the hero comes up once on load; each section fades up as it
// comes into view (global.css .landing-*; none with reduced motion). Since 2026-12-08 also a slow animated backdrop, a
// scroll progress bar under the top bar and the hero video tilting flat as it scrolls up (components/landing/LandingMotion.js).
const DISCLAIMER = "Demo footage. The shared file shown is sample data, not a file shared by Canadian Natural Resources.";
const SOURCES = ["Petrinex", "Alberta Energy Regulator", "BC Energy Regulator", "Government of Saskatchewan",
                 "Crown land sales", "Government of Canada"];
const SECTIONS = [
  { id: "landing-wells", video: "wells", window: "Atlas · Map", label: "Map",
    title: "Down to the wells you care about.",
    lead: "Pick an operator, a formation and a rate, and the map keeps only those wells. Open one for its production, " +
          "drilling days, stages, casing and frac water.",
    points: ["Every well, facility and pipeline the regulators publish for BC, Alberta and Saskatchewan",
             "The top 10, 25 or 100 producers in one click",
             "The table and the map stay in step"],
    alt: "Recording: the map filtered to Canadian Natural's Montney wells in BC, the top 10 listed, one well opened" },
  { id: "landing-shared", video: "shared", window: "Atlas · Shared", label: "Shared", flip: true, disclaimer: true,
    title: "Files operators choose to share.",
    lead: "An operator attaches a file to one of its wells and picks who sees it. Chirality reviews it, then it opens " +
          "in Atlas as a table beside the public record.",
    points: ["Find your wells by licence, location or UWI",
             "Public, or private for anonymous benchmarking only",
             "The file stays with the well after an operator change"],
    alt: "Recording: a well found by licence on the Shared page, its sample completion file opened as a table" }
];
const PAGES_SHOWN = [
  { id: "landing-operators", image: "operators", title: "Operators",
    line: "One company group at a time: production by product, type and area, its largest assets and its transfers.",
    alt: "The Operators page: an operator's production history, this month's figures and its top assets" },
  { id: "landing-snapshot", image: "snapshot", title: "Snapshot",
    line: "The basin this month: production by province, the largest operators, the biggest movers and recent deals.",
    alt: "The Snapshot page: production by province, the top operators, movers, transfers and land sales" },
  { id: "landing-benchmarks", image: "benchmarks", title: "Benchmarks",
    line: "BC drilling and completions against peer wells. You see your own wells; other operators stay anonymous.",
    alt: "The Benchmarks dashboard: an operator's drilling and completion metrics against anonymous peers" },
  { id: "landing-transfers", image: "transfers", title: "Transfers",
    line: "Every facility that changed operator, with the wells and pipelines that went with it.",
    alt: "The Transfers timeline: facilities moved by month, mergers and the largest deals marked" }
];
const MORE = [
  ["Incidents", "AER releases, searchable by licensee, cause and substance."],
  ["Land sales", "Crown parcels offered and sold in all three provinces, with the bonus and $/ha."],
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
             ["Benchmarks", "#landing-benchmarks"], ["Transfers", "#landing-transfers"]]],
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
const shot = (name, theme) => `${process.env.PUBLIC_URL}/landing/${name}-${theme}.jpg`;
const scrollTo = id => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });

// Each .landing-reveal fades up the first time it comes into view (all at once without IntersectionObserver)
function useReveal(page) {
  useEffect(() => {
    const items = [...document.querySelectorAll(".landing-reveal")];
    if (typeof IntersectionObserver === "undefined") {
      items.forEach(el => el.classList.add("is-in"));
      return undefined;
    }
    const seen = new IntersectionObserver(entries => entries.forEach(e => {
      if (!e.isIntersecting) return;
      e.target.classList.add("is-in");
      seen.unobserve(e.target);
    }), { rootMargin: "0px 0px -12% 0px" });
    items.forEach(el => seen.observe(el));
    return () => seen.disconnect();
  }, [page]);
}

export default function LandingPage({ onSignIn }) {
  const { theme } = useTheme();
  const [page, setPage] = useState(null);  // a footer page's key, or null for the front page
  const root = useRef(null);
  useScrollMotion(root);
  useEffect(() => { window.scrollTo(0, 0); }, [page]);
  useReveal(page);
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
  else body = <Front theme={theme} onSignIn={onSignIn} />;
  return (
    <div ref={root} style={s.page} className="landing-page">
      <LandingBackdrop />
      <header style={s.bar} className="nav-chrome">
        <button type="button" style={s.home} onClick={() => setPage(null)} aria-label="Atlas, front page">
          <Logo size={22} fontSize={22} byline="logo" />
        </button>
        <span style={s.barEnd}>
          <ThemeToggle />
          <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.barButton }} onClick={onSignIn}>
            Sign in
          </button>
        </span>
        <ScrollProgress />
      </header>
      {body}
      <Footer onGo={go} />
    </div>
  );
}

function Front({ theme, onSignIn }) {
  return (
    <>
      <section style={s.hero} aria-labelledby="landing-title">
        <h1 id="landing-title" style={s.title} className="landing-in">
          Western Canada's oil and gas data. <span style={s.titleSoft}>Sorted by operator.</span>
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
            label="Recording: a tour of Atlas from the map through Operators, Snapshot, Areas, Benchmarks and Shared" />
        </div>
        <p style={s.disclaimer}>{DISCLAIMER}</p>
      </div>

      <section style={s.sources} aria-label="Data sources">
        <span style={s.sourcesLabel}>Data from</span>
        {SOURCES.map(name => <span key={name} style={s.source}>{name}</span>)}
      </section>

      {SECTIONS.map(section => <VideoSection key={section.id} section={section} />)}

      <section style={s.grid} className="landing-grid" aria-label="Pages">
        {PAGES_SHOWN.map(item => (
          <article key={item.id} id={item.id} style={s.card} className="landing-reveal">
            <div style={s.cardText}>
              <h2 style={s.cardTitle}>{item.title}</h2>
              <p style={s.cardLine}>{item.line}</p>
            </div>
            <div style={s.cardShotBox}>
              <img style={s.cardShot} src={shot(item.image, theme)} alt={item.alt} loading="lazy" />
            </div>
          </article>
        ))}
      </section>

      <section id="landing-more" style={s.more} className="landing-more landing-reveal" aria-label="More in Atlas">
        {MORE.map(([name, line]) => (
          <div key={name} style={s.moreItem}>
            <h2 style={s.moreName}>{name}</h2>
            <p style={s.moreLine}>{line}</p>
          </div>
        ))}
      </section>

      <section style={s.discover} className="landing-reveal" aria-labelledby="landing-discover">
        <h2 id="landing-discover" style={s.discoverTitle}>From Chirality Research</h2>
        <div style={s.discoverGrid} className="landing-more">
          {DISCOVER.map(([name, line, href]) => (
            <a key={href} href={href} target="_blank" rel="noopener noreferrer" style={s.discoverLink}
              className="landing-discover">
              <span style={s.discoverName}>{name}<Icon as={ArrowUpRight} size={18} /></span>
              <span style={s.discoverLine}>{line}</span>
            </a>
          ))}
        </div>
      </section>

      <section style={s.close} className="landing-reveal" aria-labelledby="landing-close">
        <h2 id="landing-close" style={s.closeTitle}>Sign in to Atlas</h2>
        <p style={s.closeText}>Atlas is open to Chirality Research's team and partner operators.</p>
        <button type="button" style={{ ...ui.button, ...s.cta }} onClick={onSignIn}>Sign in</button>
      </section>
    </>
  );
}

// One feature: its words beside its video (the video first on alternate rows; stacked on a phone, words first)
function VideoSection({ section }) {
  let className = "landing-split landing-reveal";
  if (section.flip) className = "landing-split landing-split-flip landing-reveal";
  return (
    <section id={section.id} style={s.split} className={className} aria-labelledby={`${section.id}-title`}>
      <div style={s.splitText} className="landing-split-text">
        <span style={s.kicker}>{section.label}</span>
        <h2 id={`${section.id}-title`} style={s.splitTitle}>{section.title}</h2>
        <p style={s.splitLead}>{section.lead}</p>
        <ul style={s.points}>
          {section.points.map(point => <li key={point} style={s.point}>{point}</li>)}
        </ul>
      </div>
      <div style={s.splitVideo} className="landing-split-video">
        <DemoVideo name={section.video} title={section.window} label={section.alt} />
        {section.disclaimer && <p style={s.disclaimer}>{DISCLAIMER}</p>}
      </div>
    </section>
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
  hero: { ...column, maxWidth: 900, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center",
          gap: 18, paddingTop: "clamp(48px, 9vh, 96px)", paddingBottom: 40 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontWeight: 700, color: C.text, fontSize: "clamp(34px, 5.4vw, 60px)",
           lineHeight: 1.05, letterSpacing: "-0.025em" },
  titleSoft: { color: C.muted },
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
  // a feature: words on one side, the video on the other (global.css .landing-split flips and stacks it)
  split: { ...column, display: "grid", gridTemplateColumns: "minmax(0, 5fr) minmax(0, 8fr)", gap: 48,
           alignItems: "center", paddingTop: 72, paddingBottom: 24 },
  splitText: { display: "flex", flexDirection: "column", gap: 14 },
  splitVideo: { display: "flex", flexDirection: "column", gap: 10, minWidth: 0 },
  kicker: { alignSelf: "flex-start", fontSize: 13, fontWeight: 600, color: C.text, paddingLeft: 10,
            borderLeft: `3px solid ${C.brand}` },
  splitTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: "clamp(26px, 3vw, 36px)", fontWeight: 700,
                color: C.text, lineHeight: 1.12, letterSpacing: "-0.02em" },
  splitLead: { margin: 0, fontSize: 16, lineHeight: 1.6 },
  points: { margin: 0, padding: 0, listStyle: "none", display: "flex", flexDirection: "column" },
  point: { fontSize: 14, lineHeight: 1.45, padding: "9px 0", borderTop: `1px solid ${C.line}` },
  // four pages as stills, two by two (one column on a phone): each a panel, its words over its window
  grid: { ...column, display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 24, paddingTop: 88,
          paddingBottom: 24 },
  card: { display: "flex", flexDirection: "column", gap: 16, background: C.surface, border: `1px solid ${C.line}`,
          borderRadius: R.panel, padding: "22px 22px 0", overflow: "hidden", minWidth: 0 },
  cardText: { display: "flex", flexDirection: "column", gap: 6 },
  cardTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 20, fontWeight: 700, color: C.text },
  cardLine: { margin: 0, fontSize: 14.5, lineHeight: 1.5, maxWidth: 520 },
  // the still sits at the card's foot, its top corners rounded, cropped to the app's upper part (16:9)
  cardShotBox: { marginTop: "auto", aspectRatio: "16 / 9", overflow: "hidden", border: `1px solid ${C.line}`,
                 borderBottom: "none", borderRadius: `${R.control}px ${R.control}px 0 0` },
  cardShot: { display: "block", width: "100%", height: "auto" },
  // three more, side by side under a rule (stacked on a phone, global.css .landing-more)
  more: { ...column, display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 40, paddingTop: 56,
          paddingBottom: 40 },
  moreItem: { borderTop: `2px solid ${C.text}`, paddingTop: 16, display: "flex", flexDirection: "column", gap: 8 },
  moreName: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 20, fontWeight: 700, color: C.text },
  moreLine: { margin: 0, fontSize: 15, lineHeight: 1.5 },
  // Chirality Research's site: three links side by side under a rule (stacked on a phone)
  discover: { ...column, display: "flex", flexDirection: "column", gap: 20, paddingTop: 24, paddingBottom: 24 },
  discoverTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 26, fontWeight: 700, color: C.text },
  discoverGrid: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 40 },
  discoverLink: { display: "flex", flexDirection: "column", gap: 6, padding: "16px 0", borderTop: `1px solid ${C.line}`,
                  textDecoration: "none", color: C.textSoft },
  discoverName: { display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 18,
                  fontWeight: 700, color: C.text },
  discoverLine: { fontSize: 15, lineHeight: 1.5 },
  close: { ...column, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 14,
           paddingTop: 64, paddingBottom: 88 },
  closeTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 34, fontWeight: 700, color: C.text,
                letterSpacing: "-0.02em" },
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
