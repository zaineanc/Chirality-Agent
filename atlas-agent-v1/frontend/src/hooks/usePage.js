import { useState, useEffect } from "react";
import { PAGES } from "../constants/pages";

// The page named in the address ("#/sources"), so links, Back and Forward work without a router library.
// An unknown address shows Home; "#/map", the map's old page, is Home now. What follows a "?" belongs to the page
// itself (Compare's operators: "#/compare?op=A&op=B").
const pageFromHash = () => {
  const path = window.location.hash.replace(/^#\/?/, "").split("?")[0].replace(/^map$/, "");
  return (PAGES.find(p => p.path === path) || PAGES.find(p => p.key === "home")).key;
};

export default function usePage() {
  const [page, setPage] = useState(pageFromHash);

  useEffect(() => {
    const onChange = () => {
      setPage(pageFromHash());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  return page;
}
