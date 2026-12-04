import React, { useEffect, useState } from "react";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";
import { ArrowUpRight, ChevronDown, ChevronLeft } from "lucide-react";
import Icon from "../components/common/Icon";
import Logo from "../components/common/Logo";
import ThemeToggle from "../components/common/ThemeToggle";
import AppBackdrop from "../components/common/AppBackdrop";
import { useTheme } from "../hooks/useTheme";
import FeatureCarousel from "../components/landing/FeatureCarousel";

// The public front page, before signing in, laid out like a product page and centred: the hero (headline, Sign in,
// the app itself rising out of the horizon of the three provinces the data covers); four features with a screenshot
// each, alternating sides; three more in a row; a closing sign-in; Chirality Research's footer. Screenshots live in
// public/landing/ (taken from Atlas with no company named, light and dark to match the theme). Motion: one load
// sequence in the hero, and each feature fades up as it comes into view (global.css .landing-*; none when the
// computer asks for reduced motion). Footer pages: About, Contact, Privacy, Terms are placeholders; Data sources lists
// the real credits. "Sign in" opens the sign-in page (onSignIn), then the app's Home.
const FEATURES = [
  { id: "landing-map", tab: "Map", image: "map", title: "Wells, pipelines and land sales on one map",
    lead: "Every well, facility and pipeline the regulators publish for BC, Alberta and Saskatchewan, with incidents " +
          "and Crown land sales. Colour wells by status or by what they produce.",
    points: ["Filter by operator, formation, field or rate",
             "Draw a shape to add up the wells inside it",
             "Click a well for its drilling, frac and production records"],
    alt: "The Atlas map: wells and Crown land sale parcels across Western Canada" },
  { id: "landing-operators", tab: "Operators", image: "operators", title: "Production by operator",
    lead: "Monthly volumes from Petrinex and the BC Energy Regulator, grouped by parent company so subsidiaries and " +
          "amalgamated codes count together.",
    points: ["Oil, condensate, gas and water, with month-over-month and year-over-year change",
             "Water cut, flaring, areas, spuds and frac jobs",
             "Any table downloads as CSV"],
    alt: "An operator's production in Atlas, by product, with monthly and yearly change" },
  { id: "landing-benchmarks", tab: "Benchmarks", image: "benchmarks", title: "Drilling and completion benchmarks",
    lead: "BC horizontal wells compared within a formation, field and range of spud years. You see your own wells; " +
          "other operators stay anonymous.",
    points: ["Quartile, percentile and rank for each metric",
             "Drill days, metres a day, stages, treated length, 12-month production",
             "Put a single well up against everyone else's"],
    alt: "The Benchmarks overview: drilling, completion and production metrics with quartiles and peer percentiles" },
  { id: "landing-transfers", tab: "Transfers", image: "transfers", title: "Facility transfers and what moved with them",
    lead: "Petrinex records each time a facility changes operator. Atlas lists those moves with the wells, facilities " +
          "and pipelines tied to them, and production before and after.",
    points: ["Licences, UWIs, surface and bottom-hole locations",
             "Who holds each asset today",
             "Wells, facilities and pipelines as separate downloads"],
    alt: "The Transfers timeline: an operator's production with its deals marked, and facilities bought and sold" }
];
const MORE = [
  ["Shared", "Upload well files and choose who sees them. Chirality reviews each one before it goes up."],
  ["Incidents", "AER releases, searchable by licensee, cause and substance."],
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
  ["Atlas", [["Map", "slide:0"], ["Operator data", "slide:1"], ["Benchmarks", "slide:2"], ["Transfers", "slide:3"],
             ["Shared", "#landing-more"]]],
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
  const [slide, setSlide] = useState(0);   // the feature carousel's slide
  useEffect(() => { window.scrollTo(0, 0); }, [page]);
  useReveal(page);
  // a footer link: open its page, or scroll to its section (a feature: the carousel, on that slide)
  const go = action => {
    if (action.startsWith("page:")) {
      setPage(action.slice(5));
      return;
    }
    setPage(null);
    if (action.startsWith("slide:")) {
      setSlide(Number(action.slice(6)));
      window.setTimeout(() => scrollTo("landing-features"), 0);
      return;
    }
    window.setTimeout(() => scrollTo(action.slice(1)), 0);
  };

  let body;
  if (page) body = <FooterPage page={PAGES[page]} onBack={() => setPage(null)} />;
  else body = <Front theme={theme} onSignIn={onSignIn} slide={slide} onSlide={setSlide} />;
  return (
    <div style={s.page}>
      <header style={s.bar}>
        <button type="button" style={s.home} onClick={() => setPage(null)} aria-label="Atlas, front page">
          <Logo size={22} fontSize={22} byline="logo" />
        </button>
        <span style={s.barEnd}>
          <ThemeToggle />
          <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.barButton }} onClick={onSignIn}>
            Sign in
          </button>
        </span>
      </header>
      {body}
      <Footer onGo={go} />
    </div>
  );
}

function Front({ theme, onSignIn, slide, onSlide }) {
  return (
    <>
      <section style={s.hero} className="landing-hero" aria-labelledby="landing-title">
        <AppBackdrop layout="hero" />
        <div style={s.heroText}>
          <h1 id="landing-title" style={s.title} className="landing-in">Western Canada's public oil and gas data, in one place.</h1>
          <p style={s.lead} className="landing-in landing-in-2">
            Production, wells, facilities, transfers and land sales from Petrinex, the AER, the BCER and Saskatchewan,
            matched up by operator. BC drilling and completions are benchmarked against peer wells.
          </p>
          <div style={s.heroActions} className="landing-in landing-in-3">
            <button type="button" style={{ ...ui.button, ...s.cta }} onClick={onSignIn}>Sign in</button>
            <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.cta }}
              onClick={() => scrollTo("landing-features")}>
              What's in Atlas<Icon as={ChevronDown} />
            </button>
          </div>
        </div>
      </section>
      <div style={s.heroShotWrap} className="landing-in landing-in-4">
        <img style={s.heroShot} src={shot("app", theme)} alt="Atlas: the map of Alberta's wells with the layers panel" />
      </div>

      <div style={s.features} className="landing-reveal">
        <FeatureCarousel features={FEATURES} slide={slide} onSlide={onSlide} src={image => shot(image, theme)} />
      </div>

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
        <dl style={s.sources}>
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
  // overflowX clip (not hidden: the top bar stays sticky): the carousel's side windows run off the page's edges
  page: { minHeight: "100vh", display: "flex", flexDirection: "column", background: C.bg, color: C.textSoft,
          overflowX: "clip" },
  bar: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16, padding: `14px ${GUTTER}px`,
         borderBottom: `1px solid ${C.line}`, position: "sticky", top: 0, zIndex: 5, background: C.bg },
  home: { background: "none", border: "none", padding: 0, cursor: "pointer" },
  barEnd: { display: "flex", alignItems: "center", gap: 14 },
  barButton: { padding: "6px 16px" },
  // the hero: the copy centred over a collage of Atlas's screenshots (AppBackdrop), its middle clear; the app's framed
  // screenshot rises out of its foot
  // the copy in the sky, room under it for the land; the screenshot overlaps only the land
  hero: { position: "relative", overflow: "hidden", display: "flex", justifyContent: "center" },
  heroText: { position: "relative", maxWidth: 780, padding: `clamp(48px, 10vh, 104px) ${GUTTER}px 230px`, display: "flex",
              flexDirection: "column", alignItems: "center", textAlign: "center", gap: 20 },
  title: { margin: 0, fontFamily: FONT_DISPLAY, fontWeight: 700, color: C.text, fontSize: "clamp(36px, 5.6vw, 62px)",
           lineHeight: 1.04, letterSpacing: "-0.015em" },
  lead: { margin: 0, fontSize: 18, lineHeight: 1.55, color: C.textSoft, maxWidth: 600 },
  heroActions: { display: "flex", flexWrap: "wrap", justifyContent: "center", gap: 12, marginTop: 6 },
  cta: { padding: "11px 24px", fontSize: 15 },
  heroShotWrap: { ...column, marginTop: -120, position: "relative", zIndex: 1 },
  heroShot: { display: "block", width: "100%", height: "auto", borderRadius: R.float, border: `1px solid ${C.line}`,
              boxShadow: C.shadowDialog },
  // the feature carousel's column (components/landing/FeatureCarousel.js)
  features: { ...column, paddingTop: 88, paddingBottom: 40 },
  // three more, side by side under a rule (stacked on a phone, global.css .landing-more)
  more: { ...column, display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 40, paddingTop: 48,
          paddingBottom: 48 },
  moreItem: { borderTop: `2px solid ${C.text}`, paddingTop: 16, display: "flex", flexDirection: "column", gap: 8 },
  moreName: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
  moreLine: { margin: 0, fontSize: 15, lineHeight: 1.5 },
  // Discover more: Chirality Research's site, three links side by side under a rule (stacked on a phone)
  discover: { ...column, display: "flex", flexDirection: "column", gap: 20, paddingTop: 24, paddingBottom: 24 },
  discoverTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 28, fontWeight: 700, color: C.text },
  discoverGrid: { display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 40 },
  discoverLink: { display: "flex", flexDirection: "column", gap: 6, padding: "16px 0", borderTop: `1px solid ${C.line}`,
                  textDecoration: "none", color: C.textSoft },
  discoverName: { display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 20,
                  fontWeight: 700, color: C.text },
  discoverLine: { fontSize: 15, lineHeight: 1.5 },
  close: { ...column, display: "flex", flexDirection: "column", alignItems: "center", textAlign: "center", gap: 14,
           paddingTop: 56, paddingBottom: 80 },
  closeTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 36, fontWeight: 700, color: C.text },
  closeText: { margin: 0, fontSize: 17, maxWidth: 520, lineHeight: 1.5 },
  // a footer page
  doc: { ...column, maxWidth: 820 + 2 * GUTTER, paddingTop: 40, paddingBottom: 64, display: "flex",
         flexDirection: "column", gap: 16, alignItems: "flex-start" },
  back: { ...ui.linkBtn, fontSize: 14 },
  docTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 36, fontWeight: 700, color: C.text },
  docText: { margin: 0, fontSize: 16, lineHeight: 1.55 },
  sources: { margin: 0, width: "100%" },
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
                textDecoration: "none",
                color: C.textSoft, textAlign: "left" },
  footerBottom: { ...column, display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "6px 24px",
                  fontSize: 12, color: C.muted, marginTop: 28, paddingTop: 16, borderTop: `1px solid ${C.line}` }
};
