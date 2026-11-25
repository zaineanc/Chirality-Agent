import React, { useEffect, useState } from "react";
import { C, FONT_DISPLAY, R, ui } from "../styles/theme";
import { ChevronDown, ChevronLeft } from "lucide-react";
import Icon from "../components/common/Icon";
import Logo from "../components/common/Logo";
import ThemeToggle from "../components/common/ThemeToggle";
import HorizonBackdrop from "../components/common/HorizonBackdrop";
import { useTheme } from "../hooks/useTheme";

// The public front page, before signing in, laid out like a product page and centred: the hero (headline, Sign in,
// the app itself rising out of the horizon of the three provinces the data covers); four features with a screenshot
// each, alternating sides; three more in a row; a closing sign-in; Chirality Research's footer. Screenshots live in
// public/landing/ (taken from Atlas with no company named, light and dark to match the theme). Motion: one load
// sequence in the hero, and each feature fades up as it comes into view (global.css .landing-*; none when the
// computer asks for reduced motion). Footer pages: About, Contact, Privacy, Terms are placeholders; Data sources lists
// the real credits. "Sign in" opens the sign-in page (onSignIn), then the app's Home.
const FEATURES = [
  { id: "landing-map", image: "map", title: "Every well on one map",
    lead: "Wells, facilities, pipelines, incidents and Crown land sales across BC, Alberta and Saskatchewan, coloured " +
          "by status or production.",
    points: ["Filter by operator, formation, field and production rate",
             "Draw an area to total its wells, production and liability",
             "Open any well for its drilling, completion and production history"],
    alt: "The Atlas map of central Alberta: wells and Crown land sale parcels over satellite imagery" },
  { id: "landing-operators", image: "operators", title: "An operator's production at a glance",
    lead: "Monthly volumes from Petrinex and the BC Energy Regulator, rolled up by company group.",
    points: ["Oil, condensate, gas and water, month on month and year on year",
             "Areas, water cut, flaring and drilling activity in one view",
             "Any table exported as CSV"],
    alt: "An operator's summary in Atlas: production by product with monthly and yearly change" },
  { id: "landing-benchmarks", image: "benchmarks", title: "Benchmarks against your peers",
    lead: "Drilling and completion performance for every BC well, ranked against the peer group you choose.",
    points: ["Quartiles, percentiles and rank on every metric",
             "Peers kept anonymous; your own wells in full",
             "One well against the other operators' wells"],
    alt: "The Benchmarks overview: drilling, completion and results metrics with quartiles and peer percentiles" },
  { id: "landing-transfers", image: "transfers", title: "Every transfer, with what came with it",
    lead: "Facility operator changes from Petrinex, with the production before and after each deal.",
    points: ["The wells, facilities and pipelines in each move",
             "Surface and bottom-hole locations, licences and UWIs",
             "Each asset type exported as its own table"],
    alt: "The Transfers timeline: an operator's production with its deals marked, and facilities bought and sold" }
];
const MORE = [
  ["Shared", "Your own well files, kept private or shared, beside the public regulator data."],
  ["Incidents", "Every release the AER has recorded, searchable by licensee, cause and substance."],
  ["Reports", "A source-cited profile of any operator, built from the data and sent by email."]
];
const CREDITS = "Data: Petrinex (© Government of Alberta), Alberta Energy Regulator, BC Energy Regulator, " +
                "Government of Saskatchewan, Government of Canada.";
// the footer's columns: [heading, [[label, action]]]; an action is a section to scroll to ("#id") or a page ("page:key")
const FOOTER = [
  ["Atlas", [["Map", "#landing-map"], ["Operator data", "#landing-operators"], ["Benchmarks", "#landing-benchmarks"],
             ["Transfers", "#landing-transfers"], ["Shared", "#landing-more"]]],
  ["Company", [["About Chirality Research", "page:about"], ["Contact", "page:contact"]]],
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
  useEffect(() => { window.scrollTo(0, 0); }, [page]);
  useReveal(page);
  // a footer link: scroll to its section, or open its page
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

function Front({ theme, onSignIn }) {
  return (
    <>
      <section style={s.hero} className="landing-hero" aria-labelledby="landing-title">
        <HorizonBackdrop />
        <div style={s.heroText}>
          <h1 id="landing-title" style={s.title} className="landing-in">Western Canada's oil and gas data, on one map.</h1>
          <p style={s.lead} className="landing-in landing-in-2">
            Atlas brings the regulators' public records together for operators: production, wells, facilities, transfers
            and land sales, with benchmarks against your peers.
          </p>
          <div style={s.heroActions} className="landing-in landing-in-3">
            <button type="button" style={{ ...ui.button, ...s.cta }} onClick={onSignIn}>Sign in</button>
            <button type="button" style={{ ...ui.button, ...ui.buttonSecondary, ...s.cta }}
              onClick={() => scrollTo("landing-map")}>
              See what's inside<Icon as={ChevronDown} />
            </button>
          </div>
        </div>
      </section>
      <div style={s.heroShotWrap} className="landing-in landing-in-4">
        <img style={s.heroShot} src={shot("app", theme)} alt="Atlas: the map of Alberta's wells with the layers panel" />
      </div>

      <div style={s.features}>
        {FEATURES.map((f, i) => {
          // alternate sides: the screenshot right, then left (on a narrow screen it always follows the text)
          let rowClass = "landing-feature landing-reveal";
          if (i % 2) rowClass = "landing-feature landing-feature-flip landing-reveal";
          return (
            <section key={f.id} id={f.id} style={s.feature} className={rowClass} aria-labelledby={`${f.id}-title`}>
              <div style={s.featureText}>
                <h2 id={`${f.id}-title`} style={s.featureTitle}>{f.title}</h2>
                <p style={s.featureLead}>{f.lead}</p>
                <ul style={s.points}>
                  {f.points.map(pt => <li key={pt} style={s.point}>{pt}</li>)}
                </ul>
              </div>
              <img className="landing-shot" style={s.shot} src={shot(f.image, theme)} alt={f.alt} loading="lazy" />
            </section>
          );
        })}
      </div>

      <section id="landing-more" style={s.more} className="landing-more landing-reveal" aria-label="More in Atlas">
        {MORE.map(([name, line]) => (
          <div key={name} style={s.moreItem}>
            <h2 style={s.moreName}>{name}</h2>
            <p style={s.moreLine}>{line}</p>
          </div>
        ))}
      </section>

      <section style={s.close} className="landing-reveal" aria-labelledby="landing-close">
        <h2 id="landing-close" style={s.closeTitle}>Sign in to Atlas</h2>
        <p style={s.closeText}>Atlas is Chirality Research's research tool, open to its team and partner operators.</p>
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

function Footer({ onGo }) {
  return (
    <footer style={s.footer}>
      <div style={s.footerTop} className="landing-footer">
        <div style={s.footerBrand}>
          <span style={s.footerName}>Chirality Research</span>
          <span style={s.footerLine}>Atlas is built and run by Chirality Research.</span>
        </div>
        {FOOTER.map(([heading, links]) => (
          <nav key={heading} style={s.footerCol} aria-label={heading}>
            <span style={s.footerHead}>{heading}</span>
            {links.map(([label, action]) => (
              <button key={label} type="button" style={s.footerLink} className="landing-link" onClick={() => onGo(action)}>
                {label}
              </button>
            ))}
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
  page: { minHeight: "100vh", display: "flex", flexDirection: "column", background: C.bg, color: C.textSoft },
  bar: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: 16, padding: `14px ${GUTTER}px`,
         borderBottom: `1px solid ${C.line}`, position: "sticky", top: 0, zIndex: 5, background: C.bg },
  home: { background: "none", border: "none", padding: 0, cursor: "pointer" },
  barEnd: { display: "flex", alignItems: "center", gap: 14 },
  barButton: { padding: "6px 16px" },
  // the hero: the copy centred in the sky, the provinces' horizon along its foot; the app's screenshot rises out of it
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
  // the features: the text beside its screenshot, alternating (global.css .landing-feature flips and stacks them)
  features: { ...column, display: "flex", flexDirection: "column", paddingTop: 72 },
  feature: { display: "grid", gridTemplateColumns: "minmax(0, 5fr) minmax(0, 7fr)", gap: 56, alignItems: "center",
             padding: "48px 0" },
  featureText: { display: "flex", flexDirection: "column", gap: 14, maxWidth: 460 },
  featureTitle: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 34, fontWeight: 700, color: C.text, lineHeight: 1.08 },
  featureLead: { margin: 0, fontSize: 16, lineHeight: 1.55 },
  points: { margin: 0, paddingLeft: 18, display: "flex", flexDirection: "column", gap: 8, fontSize: 15, lineHeight: 1.45 },
  point: { paddingLeft: 2 },
  shot: { display: "block", width: "100%", height: "auto", border: `1px solid ${C.line}`, borderRadius: R.float,
          boxShadow: C.shadowFloat },
  // three more, side by side under a rule (stacked on a phone, global.css .landing-more)
  more: { ...column, display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 40, paddingTop: 48,
          paddingBottom: 48 },
  moreItem: { borderTop: `2px solid ${C.text}`, paddingTop: 16, display: "flex", flexDirection: "column", gap: 8 },
  moreName: { margin: 0, fontFamily: FONT_DISPLAY, fontSize: 22, fontWeight: 700, color: C.text },
  moreLine: { margin: 0, fontSize: 15, lineHeight: 1.5 },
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
  footerName: { fontFamily: FONT_DISPLAY, fontSize: 18, fontWeight: 700, color: C.text },
  footerLine: { fontSize: 13, lineHeight: 1.5, maxWidth: 280 },
  footerCol: { display: "flex", flexDirection: "column", gap: 8, alignItems: "flex-start" },
  footerHead: { fontSize: 13, fontWeight: 600, color: C.text },
  footerLink: { background: "none", border: "none", padding: 0, cursor: "pointer", fontFamily: "inherit", fontSize: 13,
                color: C.textSoft, textAlign: "left" },
  footerBottom: { ...column, display: "flex", flexWrap: "wrap", justifyContent: "space-between", gap: "6px 24px",
                  fontSize: 12, color: C.muted, marginTop: 28, paddingTop: 16, borderTop: `1px solid ${C.line}` }
};
