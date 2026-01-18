import React, { useContext, useMemo } from "react";
import { useLocation } from "react-router-dom";
import Sidebar from "./Sidebar.jsx";
import { AppContext } from "../context/AppContext.jsx";

const TITLES = {
  "/": {
    title: "Repositorios",
    subtitle: "Lista de repos indexados"
  },
  "/chat": {
    title: "Chat",
    subtitle: "Conversacion con contexto del repo"
  },
  "/chunks": {
    title: "Chunks",
    subtitle: "Explora chunks filtrados por repo"
  },
  "/ingest": {
    title: "Agregar repos",
    subtitle: "Agregar repositorios al indice"
  },
  "/stats": {
    title: "Estado",
    subtitle: "Estado del sistema y estadisticas generales"
  }
};

export default function Layout({ children }) {
  const location = useLocation();
  const current = TITLES[location.pathname] || TITLES["/"];
  const [menuCollapsed, setMenuCollapsed] = React.useState(false);
  const { repoCards, refreshAll, loading, toast, error } =
    useContext(AppContext);
  const breadcrumb = useMemo(() => {
    const parts = location.pathname.split("/").filter(Boolean);
    if (parts.length === 0) return ["Home"];
    return ["Home", ...parts.map((part) => part[0].toUpperCase() + part.slice(1))];
  }, [location.pathname]);

  return (
    <div className="layout">
      <Sidebar
        menuCollapsed={menuCollapsed}
        setMenuCollapsed={setMenuCollapsed}
        repoCount={repoCards.length}
      />
      <main className="page">
        <div className="topbar">
          <div className="breadcrumbs">
            {breadcrumb.map((item, index) => (
              <span key={`${item}-${index}`} className="crumb">
                {item}
              </span>
            ))}
          </div>
          <div className="topbar-actions">
            <button
              className="secondary"
              onClick={refreshAll}
              disabled={loading}
            >
              Refrescar
            </button>
          </div>
        </div>
        <header className="header">
          <div>
            <h1>{current.title}</h1>
            <p className="subtitle">{current.subtitle}</p>
          </div>
        </header>
        {toast && <div className="alert success">{toast}</div>}
        {error && <div className="alert error">{error}</div>}
        {children}
      </main>
    </div>
  );
}

