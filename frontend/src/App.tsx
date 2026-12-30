import { RunsPage } from "./pages/RunsPage";
import { useEffect, useState } from "react";
import type { AppPage } from "./components/AppShell";
import { BoardPage } from "./pages/BoardPage";
import { TeachersPage } from "./pages/TeachersPage";
import { UploadPage } from "./pages/UploadPage";

function pageFromHash(): AppPage {
  if (window.location.hash.startsWith("#runs")) return "runs";
  if (window.location.hash.startsWith("#teachers")) return "teachers";
  if (window.location.hash.startsWith("#board")) return "board";
  return "upload";
}

export default function App() {
  const [page, setPage] = useState<AppPage>(pageFromHash);
  const [route, setRoute] = useState(window.location.hash);

  useEffect(() => {
    const sync = () => { setPage(pageFromHash()); setRoute(window.location.hash); };
    window.addEventListener("hashchange", sync);
    if (!window.location.hash) window.location.hash = "#upload";
    return () => window.removeEventListener("hashchange", sync);
  }, []);

  if (page === "runs") return <RunsPage key={route} />;
  if (page === "board") return <BoardPage key={route} />;
  if (page === "teachers") return <TeachersPage />;
  return <UploadPage />;
}
