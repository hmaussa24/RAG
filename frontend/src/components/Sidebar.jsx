import React from "react";
import { NavLink } from "react-router-dom";

const MENU_ITEMS = [
  { to: "/", label: "Repositorios", initial: "R", showBadge: true },
  { to: "/chat", label: "Chat", initial: "C" },
  { to: "/chunks", label: "Chunks", initial: "CH" },
  { to: "/ingest", label: "Agregar repos", initial: "A" },
  { to: "/stats", label: "Estado y estadisticas", initial: "E" }
];

export default function Sidebar({ menuCollapsed, setMenuCollapsed, repoCount }) {
  return (
    <aside className={`sidebar ${menuCollapsed ? "collapsed" : ""}`}>
      <div className="brand">
        <h1>RAG UI</h1>
        <p className="subtitle">Panel local</p>
      </div>
      <nav className="menu">
        {MENU_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `menu-item ${isActive ? "active" : ""}`
            }
          >
            {menuCollapsed ? (
              <span className="menu-initial">{item.initial}</span>
            ) : (
              <span className="menu-label">{item.label}</span>
            )}
            {!menuCollapsed && item.showBadge && (
              <span className="menu-badge">{repoCount}</span>
            )}
          </NavLink>
        ))}
      </nav>
      <button
        className="menu-toggle"
        type="button"
        onClick={() => setMenuCollapsed((value) => !value)}
      >
        {menuCollapsed ? "›" : "‹"}
      </button>
    </aside>
  );
}

