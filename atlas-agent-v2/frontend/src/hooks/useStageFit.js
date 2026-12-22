import { useLayoutEffect } from "react";

// One-screen pages (App.js `fixed`) are laid out at least --stage-min-h tall (global.css); a shorter window scrolls
// the page instead of squashing its charts. A part that needs more height than that (the Benchmarks dashboard once its
// tiles wrap to more rows) asks for it here: `needed` px from the top of `ref`'s element, plus the page's bottom
// padding. The page grows to fit, the window scrolls, and the request ends when the part unmounts.
const BOTTOM_PAD = 24;

export default function useStageFit(ref, needed) {
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || !needed) return undefined;
    const top = el.getBoundingClientRect().top + window.scrollY;
    const root = document.documentElement;
    root.style.setProperty("--stage-fit-h", `${Math.ceil(top + needed + BOTTOM_PAD)}px`);
    return () => root.style.removeProperty("--stage-fit-h");
  }, [ref, needed]);
}
