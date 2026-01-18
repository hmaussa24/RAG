import React, { useContext, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AppContext } from "../context/AppContext.jsx";
import { getChunks, getChunkDetail } from "../api.js";

export default function ChunksPage() {
  const { repos, stats, setError, loading } = useContext(AppContext);
  const [searchParams] = useSearchParams();

  const [chunkRepo, setChunkRepo] = useState("");
  const [chunkLang, setChunkLang] = useState("");
  const [chunkPath, setChunkPath] = useState("");
  const [chunkItems, setChunkItems] = useState([]);
  const [chunkOffset, setChunkOffset] = useState(null);
  const [chunkDetail, setChunkDetail] = useState(null);
  const [chunkDetailLoading, setChunkDetailLoading] = useState(false);

  useEffect(() => {
    const repoParam = searchParams.get("repo");
    if (repoParam) {
      setChunkRepo(repoParam);
      loadChunks(true, { repo: repoParam, lang: "", path_prefix: "" });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchParams]);

  async function loadChunks(reset = false, overrides = null) {
    setError("");
    try {
      const params = {
        repo:
          overrides && overrides.repo !== undefined
            ? overrides.repo
            : chunkRepo || undefined,
        lang:
          overrides && overrides.lang !== undefined
            ? overrides.lang
            : chunkLang || undefined,
        path_prefix:
          overrides && overrides.path_prefix !== undefined
            ? overrides.path_prefix
            : chunkPath || undefined,
        limit: 50,
        offset: reset ? undefined : chunkOffset || undefined
      };
      const result = await getChunks(params);
      setChunkItems((prev) =>
        reset ? result.items || [] : [...prev, ...(result.items || [])]
      );
      setChunkOffset(result.next_offset || null);
    } catch (err) {
      setError(err.message || "Error al cargar chunks");
    }
  }

  async function openChunkDetail(id) {
    setChunkDetailLoading(true);
    setError("");
    try {
      const detail = await getChunkDetail(id);
      setChunkDetail(detail);
    } catch (err) {
      setError(err.message || "Error al cargar detalle");
    } finally {
      setChunkDetailLoading(false);
    }
  }

  return (
    <>
      <section className="grid">
        <div className="card">
          <h2>Chunks por repo</h2>
          <div className="filters">
            <label>
              Repo
              <select
                value={chunkRepo}
                onChange={(e) => setChunkRepo(e.target.value)}
              >
                <option value="">Todos</option>
                {repos.map((repo) => (
                  <option key={repo} value={repo}>
                    {repo}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Lenguaje
              <select
                value={chunkLang}
                onChange={(e) => setChunkLang(e.target.value)}
              >
                <option value="">Todos</option>
                {stats?.langs &&
                  Object.keys(stats.langs).map((lang) => (
                    <option key={lang} value={lang}>
                      {lang}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Path prefix
              <input
                value={chunkPath}
                onChange={(e) => setChunkPath(e.target.value)}
                placeholder="/ruta/al/repo/src"
              />
            </label>
          </div>
          <div className="inline">
            <button onClick={() => loadChunks(true)} disabled={loading} type="button">
              Buscar chunks
            </button>
            <button
              onClick={() => {
                setChunkItems([]);
                setChunkOffset(null);
              }}
              className="secondary"
              type="button"
            >
              Limpiar
            </button>
          </div>
          <div className="sources">
            {chunkItems.length === 0 && (
              <span className="muted">Sin resultados</span>
            )}
            {chunkItems.map((item) => (
              <div key={item.id} className="source">
                <div className="kv">
                  <span>Repo</span>
                  <span>{item.repo || "—"}</span>
                </div>
                <div className="kv">
                  <span>Path</span>
                  <span>{item.path || "—"}</span>
                </div>
                <div className="kv">
                  <span>Lang</span>
                  <span>{item.lang || "—"}</span>
                </div>
                <div className="kv">
                  <span>Symbol</span>
                  <span>{item.symbol || "—"}</span>
                </div>
                <p className="preview">{item.preview || ""}</p>
                <button
                  className="secondary"
                  type="button"
                  onClick={() => openChunkDetail(item.id)}
                  disabled={chunkDetailLoading}
                >
                  Ver detalle
                </button>
              </div>
            ))}
          </div>
          {chunkOffset && (
            <button onClick={() => loadChunks(false)} disabled={loading} type="button">
              Cargar mas
            </button>
          )}
        </div>
      </section>

      {chunkDetail && (
        <div className="modal">
          <div className="modal-content">
            <div className="modal-header">
              <h3>Detalle del chunk</h3>
              <button
                className="secondary"
                type="button"
                onClick={() => setChunkDetail(null)}
              >
                Cerrar
              </button>
            </div>
            <div className="kv">
              <span>Repo</span>
              <span>{chunkDetail.repo || "—"}</span>
            </div>
            <div className="kv">
              <span>Path</span>
              <span>{chunkDetail.path || "—"}</span>
            </div>
            <div className="kv">
              <span>Lang</span>
              <span>{chunkDetail.lang || "—"}</span>
            </div>
            <div className="kv">
              <span>Symbol</span>
              <span>{chunkDetail.symbol || "—"}</span>
            </div>
            <pre className="code-block">{chunkDetail.content || ""}</pre>
          </div>
        </div>
      )}
    </>
  );
}
