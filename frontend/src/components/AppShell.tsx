import type { ReactNode } from "react";
import { USE_MOCK_API } from "../api";

export type AppPage = "upload" | "teachers" | "board" | "runs";

interface AppShellProps {
  page: AppPage;
  crumb: string;
  children: ReactNode;
}

export function AppShell({ page, crumb, children }: AppShellProps) {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#upload" aria-label="Конструктор расписания ИЕНИМ">
          <span className="brand-mark">И</span>
          <span className="brand-copy"><strong>ИЕНИМ</strong><small>конструктор расписания</small></span>
        </a>
        <div className="side-label">РАБОЧЕЕ ПРОСТРАНСТВО</div>
        <nav className="nav-list" aria-label="Разделы">
          <a className={`nav-item ${page === "upload" ? "active" : ""}`} href="#upload">
            <span className="nav-icon">▦</span>Собрать расписание
          </a>
          <a className={`nav-item ${page === "teachers" ? "active" : ""}`} href="#teachers">
            <span className="nav-icon">✎</span>Анкеты преподавателей
          </a>
          <a className={`nav-item ${page === "board" ? "active" : ""}`} href="#board">
            <span className="nav-icon">▤</span>Сетка расписания
          </a>
          <a className={`nav-item ${page === "runs" ? "active" : ""}`} href="#runs"><span className="nav-icon">◷</span>Прогоны</a>
          <a className="nav-item muted" href="#upload"><span className="nav-icon">◷</span>Семестры</a>
          <a className="nav-item muted" href="#upload"><span className="nav-icon">♧</span>Входные файлы</a>
        </nav>
        <div className="sidebar-foot">
          <span className="online-dot" />
          <span><strong>Рабочее место</strong><small>локальная разработка</small></span>
        </div>
      </aside>

      <main className="main-content" id="top">
        <header className="topbar">
          <div className="breadcrumbs">
            <span>Рабочее пространство</span>
            <span className="crumb-sep">/</span>
            <strong>{crumb}</strong>
          </div>
          <span className={`api-pill ${USE_MOCK_API ? "mock" : "live"}`}>
            <i />
            {USE_MOCK_API ? "Демо-режим" : "Подключение к API"}
          </span>
        </header>
        {children}
      </main>
    </div>
  );
}
