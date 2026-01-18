import React, { useContext } from "react";
import { useNavigate } from "react-router-dom";
import { AppContext } from "../context/AppContext.jsx";

export default function ReposPage() {
  const { repoCards, stats } = useContext(AppContext);
  const navigate = useNavigate();

  function handleRepoChat(repoName) {
    navigate(`/chat?repo=${encodeURIComponent(repoName)}`);
  }

  function handleRepoChunks(repoName) {
    navigate(`/chunks?repo=${encodeURIComponent(repoName)}`);
  }

  return (
    <div className="repos-page">
      <section>
        <div className="section-header">
          <h2>Repositorios</h2>
          <div className="inline">
            <span className="muted">
              Total: {repoCards.length} | Chunks: {stats?.total_chunks ?? "—"}
            </span>
            <button
              type="button"
              className="secondary"
              onClick={() => navigate("/ingest")}
            >
              Agregar repo
            </button>
          </div>
        </div>
        <div className="grid">
          {repoCards.length === 0 && (
            <div className="card">
              <span className="muted">Sin repos</span>
            </div>
          )}
          {repoCards.map((repo) => (
            <div key={repo.name} className="card repo-card">
              <div className="repo-header">
                <h3>{repo.name}</h3>
                <span className="repo-chip">{repo.chunks} chunks</span>
              </div>
              <div className="repo-meta">
                <div className="repo-stat">
                  <span>Ultimo indexado</span>
                  <strong>
                    {repo.lastIndexed
                      ? new Date(repo.lastIndexed).toLocaleString()
                      : "—"}
                  </strong>
                </div>
                <div className="repo-stat">
                  <span>Lenguajes</span>
                  <strong>{Object.keys(repo.langs).length || 0}</strong>
                </div>
              </div>
              <div className="repo-tags">
                {Object.entries(repo.langs)
                  .sort((a, b) => b[1] - a[1])
                  .slice(0, 3)
                  .map(([lang, count]) => (
                    <span key={lang} className="badge">
                      {lang} · {count}
                    </span>
                  ))}
                {Object.keys(repo.langs).length === 0 && (
                  <span className="muted">Sin lenguajes</span>
                )}
              </div>
              <div className="repo-actions">
                <button
                  type="button"
                  className="secondary"
                  onClick={() => handleRepoChunks(repo.name)}
                >
                  Ver chunks
                </button>
                <button
                  type="button"
                  className="secondary"
                  onClick={() => handleRepoChat(repo.name)}
                >
                  Abrir chat
                </button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
