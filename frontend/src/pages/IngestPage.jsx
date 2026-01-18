import React, { useContext, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AppContext } from "../context/AppContext.jsx";
import { getJobStatus, postIngest, postIngestLocal } from "../api.js";

export default function IngestPage() {
  const {
    localRepos,
    localRoot,
    jobsErrors,
    jobsErrorsUnavailable,
    autoRefreshErrors,
    setAutoRefreshErrors,
    historyByRepo,
    setHistoryByRepo,
    refreshAll,
    setError,
    setToast
  } = useContext(AppContext);
  const navigate = useNavigate();

  const [repoUrl, setRepoUrl] = useState("");
  const [selectedLocalRepo, setSelectedLocalRepo] = useState("");
  const [pickedLocalRepo, setPickedLocalRepo] = useState("");
  const [ingestJobId, setIngestJobId] = useState("");
  const [ingestJob, setIngestJob] = useState(null);
  const [loading, setLoading] = useState(false);
  const [forceReindex, setForceReindex] = useState(false);
  const flatHistory = Object.entries(historyByRepo || {}).flatMap(
    ([repoKey, items]) =>
      (items || []).map((entry) => ({
        ...entry,
        repo_key: repoKey
      }))
  );

  useEffect(() => {
    if (!ingestJobId) return undefined;
    let active = true;
    const interval = setInterval(async () => {
      try {
        const job = await getJobStatus(ingestJobId);
        if (!active) return;
        setIngestJob(job);
        if (job.status === "completed" || job.status === "failed") {
          clearInterval(interval);
          if (job.status === "completed") {
            await refreshAll();
            setToast("Repo agregado e indexado correctamente.");
            navigate("/");
          }
        }
      } catch (err) {
        if (!active) return;
        setError(err.message || "Error al consultar job");
        clearInterval(interval);
      }
    }, 1000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [ingestJobId, navigate, refreshAll, setError, setToast]);

  async function handleIngest(e) {
    e.preventDefault();
    if (!repoUrl.trim()) {
      setError("Ingresa una URL git o una ruta absoluta");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await postIngest(repoUrl.trim(), { force: forceReindex });
      setIngestJobId(result.job_id);
      setIngestJob({ status: result.status });
    } catch (err) {
      setError(err.message || "Error al ingestar");
    } finally {
      setLoading(false);
    }
  }

  async function handleIngestLocal() {
    if (!selectedLocalRepo) {
      setError("Selecciona un repo local");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const result = await postIngestLocal(selectedLocalRepo, {
        force: forceReindex
      });
      setIngestJobId(result.job_id);
      setIngestJob({ status: result.status });
    } catch (err) {
      setError(err.message || "Error al ingestar repo local");
    } finally {
      setLoading(false);
    }
  }

  function handleLocalPicker(e) {
    const files = Array.from(e.target.files || []);
    if (files.length === 0) {
      return;
    }
    const first = files[0];
    const relative = first.webkitRelativePath || "";
    const repoName = relative.split("/")[0];
    if (!repoName) {
      setError("No se pudo detectar el repo seleccionado");
      return;
    }
    setPickedLocalRepo(repoName);
    setSelectedLocalRepo(repoName);
  }

  function exportHistory() {
    const blob = new Blob([JSON.stringify(historyByRepo, null, 2)], {
      type: "application/json"
    });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "rag_history.json";
    link.click();
    URL.revokeObjectURL(url);
  }

  function exportHistoryCsv() {
    if (flatHistory.length === 0) return;
    const header = ["fecha", "pregunta", "repo", "respuesta"];
    const rows = flatHistory.map((entry) => [
      entry.at,
      entry.question,
      entry.filters?.repo || (entry.repo_key === "__all__" ? "" : entry.repo_key),
      (entry.answer || "").replaceAll('"', '""')
    ]);
    const csvLines = [header, ...rows]
      .map((row) => row.map((cell) => `"${cell}"`).join(","))
      .join("\n");
    const blob = new Blob([csvLines], { type: "text/csv" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "rag_history.csv";
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <section className="grid">
        <div className="card">
          <h2>Agregar repositorio</h2>
          <form onSubmit={handleIngest} className="form">
            <label>
              URL git o ruta absoluta (cualquier carpeta)
              <input
                value={repoUrl}
                onChange={(e) => setRepoUrl(e.target.value)}
                placeholder="/Users/tu-usuario/proyectos/mi-repo"
              />
            </label>
            <label className="toggle">
              <input
                type="checkbox"
                checked={forceReindex}
                onChange={(e) => setForceReindex(e.target.checked)}
              />
              Reindexar forzado (ignora cache)
            </label>
            <button type="submit" disabled={loading}>
              Ingestar
            </button>
          </form>
          <p className="muted">
            Puedes usar cualquier ruta absoluta en tu Mac (no requiere
            LOCAL_REPOS_ROOT).
          </p>
          <div className="divider" />
          <div className="form">
            <label>
              Repos locales ({localRoot || "configura LOCAL_REPOS_ROOT"})
              <select
                value={selectedLocalRepo}
                onChange={(e) => setSelectedLocalRepo(e.target.value)}
              >
                <option value="">Selecciona un repo</option>
                {localRepos.map((repo) => (
                  <option key={repo} value={repo}>
                    {repo}
                  </option>
                ))}
              </select>
            </label>
            <label>
              O elegir carpeta local
              <input
                type="file"
                webkitdirectory="true"
                directory="true"
                onChange={handleLocalPicker}
              />
            </label>
            <button
              type="button"
              onClick={handleIngestLocal}
              disabled={loading}
            >
              Ingestar repo local
            </button>
            {pickedLocalRepo && (
              <span className="muted">
                Carpeta detectada: {pickedLocalRepo}
              </span>
            )}
          </div>
          {ingestJob && (
            <div className="alert info">
              Estado: {ingestJob.status} {ingestJob.stage ? `(${ingestJob.stage})` : ""}
              {ingestJob.total_files > 0 && (
                <span>
                  {" "}| Archivos: {ingestJob.processed_files}/
                  {ingestJob.total_files}
                </span>
              )}
              {ingestJob.chunks_indexados > 0 && (
                <span> | Chunks: {ingestJob.chunks_indexados}</span>
              )}
              {ingestJob.error && <span> | Error: {ingestJob.error}</span>}
              {ingestJob.total_files > 0 && (
                <div className="progress">
                  <div
                    className="progress-bar"
                    style={{
                      width: `${Math.min(
                        100,
                        Math.round(
                          (ingestJob.processed_files / ingestJob.total_files) *
                            100
                        )
                      )}%`
                    }}
                  />
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      <section className="grid">
        <div className="card">
          <h2>Historial</h2>
          <div className="inline">
            <button onClick={exportHistory} disabled={flatHistory.length === 0}>
              Exportar JSON
            </button>
            <button onClick={exportHistoryCsv} disabled={flatHistory.length === 0}>
              Exportar CSV
            </button>
            <button
              className="secondary"
              type="button"
              onClick={() => {
                setHistoryByRepo({});
                localStorage.removeItem("rag_history_by_repo");
              }}
            >
              Limpiar historial
            </button>
          </div>
          <div className="history">
            {flatHistory.length === 0 && <span className="muted">Sin consultas</span>}
            {flatHistory.map((entry, idx) => (
              <div key={`${entry.at}-${idx}`} className="history-item">
                <div className="kv">
                  <span>Fecha</span>
                  <span>{new Date(entry.at).toLocaleString()}</span>
                </div>
                <div className="kv">
                  <span>Pregunta</span>
                  <span>{entry.question}</span>
                </div>
                <div className="kv">
                  <span>Repo</span>
                  <span>{entry.filters?.repo || (entry.repo_key === "__all__" ? "—" : entry.repo_key)}</span>
                </div>
                <p className="preview">{entry.answer}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="card">
          <h2>Errores de jobs</h2>
          <div className="inline">
            <button
              type="button"
              onClick={async () => {
                try {
                  await refreshAll();
                } catch (err) {
                  setError(err.message || "Error al cargar errores");
                }
              }}
            >
              Actualizar
            </button>
            <label className="toggle">
              <input
                type="checkbox"
                checked={autoRefreshErrors}
                onChange={(e) => setAutoRefreshErrors(e.target.checked)}
              />
              Auto-refresh
            </label>
          </div>
          {jobsErrorsUnavailable && (
            <span className="muted">
              Endpoint /jobs/errors no disponible en el backend.
            </span>
          )}
          <div className="history">
            {jobsErrors.length === 0 && <span className="muted">Sin errores</span>}
            {jobsErrors.map((item, idx) => (
              <div key={`${item.ts}-${idx}`} className="history-item">
                <div className="kv">
                  <span>Fecha</span>
                  <span>{new Date(item.ts).toLocaleString()}</span>
                </div>
                <div className="kv">
                  <span>Job</span>
                  <span>{item.job_id}</span>
                </div>
                <div className="kv">
                  <span>Repo</span>
                  <span>{item.repo_path}</span>
                </div>
                <p className="preview">{item.error}</p>
              </div>
            ))}
          </div>
        </div>
      </section>
    </>
  );
}
