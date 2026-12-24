import { useEffect, useState } from "react";
import type { AppPage } from "./components/AppShell";
import { BoardPage } from "./pages/BoardPage";
import { UploadPage } from "./pages/UploadPage";

function pageFromHash(): AppPage {
  return window.location.hash.startsWith("#board") ? "board" : "upload";
}

export default function App() {
  const [page, setPage] = useState<AppPage>(pageFromHash);

  useEffect(() => {
    const sync = () => setPage(pageFromHash());
    window.addEventListener("hashchange", sync);
    if (!window.location.hash) window.location.hash = "#upload";
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  return page === "board" ? <BoardPage /> : <UploadPage />;
}
