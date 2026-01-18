import React, { useContext, useState } from "react";
import { AppContext } from "../context/AppContext.jsx";
import { postReindex } from "../api.js";

export default function StatsPage() {
  const { health, stats, refreshAll, setError } = useContext(AppContext);
  const [loading, setLoading] = useState(false);

  async function handleReindex() {
    setLoading(true);
    setError("");
    try {
      await postReindex();
      await refreshAll();
    } catch (err) {
      setError(err.message || "Error al reindexar");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="grid">
      <div className="card">
        <h2>Estado</h2>
        <div className="kv">
          <span>API</span>
          <span>{health?.status || "—"}</span>
        </div>
        <div className="kv">
          <span>Qdrant</span>
          <span>{health?.qdrant || "—"}</span>
        </div>
        <button onClick={handleReindex} disabled={loading}>
          Reindexar BM25
        </button>
      </div>
      <div className="card">
        <h2>Estadisticas generales</h2>
        <div className="kv">
          <span>Total chunks</span>
          <span>{stats?.total_chunks ?? "—"}</span>
        </div>
        <div className="stats">
          <div>
            <h4>Por lenguaje</h4>
            {stats?.langs &&
              Object.entries(stats.langs).map(([lang, count]) => (
                <div className="kv" key={lang}>
                  <span>{lang}</span>
                  <span>{count}</span>
                </div>
              ))}
          </div>
        </div>
      </div>
    </section>
  );
}
