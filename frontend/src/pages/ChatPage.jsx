import React, { useContext, useEffect, useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";
import { useSearchParams } from "react-router-dom";
import { AppContext } from "../context/AppContext.jsx";
import { getChatHistory, postAsk } from "../api.js";

const defaultFilters = { repo: "", lang: "", path_prefix: "" };

export default function ChatPage() {
  const { repos, stats, setError, historyByRepo, setHistoryByRepo } =
    useContext(AppContext);
  const [searchParams] = useSearchParams();
  const [question, setQuestion] = useState("");
  const [filters, setFilters] = useState(defaultFilters);
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState([]);
  const typingRef = useRef(null);
  const repoKey = filters.repo || "__all__";
  const repoHistory = historyByRepo[repoKey] || [];

  const hasFilters = useMemo(
    () => filters.repo || filters.lang || filters.path_prefix,
    [filters]
  );

  useEffect(() => {
    const repoParam = searchParams.get("repo");
    if (repoParam) {
      setFilters((prev) => ({ ...prev, repo: repoParam }));
      localStorage.setItem("rag_last_repo", repoParam);
      return;
    }
    const lastRepo = localStorage.getItem("rag_last_repo");
    if (lastRepo) {
      setFilters((prev) => ({ ...prev, repo: lastRepo }));
    }
  }, [searchParams]);

  useEffect(() => {
    const loadHistory = async () => {
      try {
        const response = await getChatHistory(repoKey, 50);
        setHistoryByRepo((prev) => {
          const existing = prev[repoKey] || [];
          const incoming = response.items || [];
          if (incoming.length === 0 && existing.length > 0) {
            return prev;
          }
          return { ...prev, [repoKey]: incoming };
        });
      } catch (err) {
        setError(err.message || "Error al cargar historial");
      }
    };
    loadHistory();
  }, [repoKey, setHistoryByRepo, setError]);

  useEffect(() => {
    if (filters.repo && filters.repo !== "__all__") {
      localStorage.setItem("rag_last_repo", filters.repo);
    }
  }, [filters.repo]);

  useEffect(() => {
    const mapped = repoHistory
      .slice()
      .reverse()
      .map((entry, idx) => ({
        id: `${entry.at}-${idx}`,
        role: "user",
        content: entry.question,
        ts: entry.at,
        sources: []
      }))
      .flatMap((userMsg, idx) => {
        const entry = repoHistory.slice().reverse()[idx];
        return [
          userMsg,
          {
            id: `${entry.at}-${idx}-assistant`,
            role: "assistant",
            content: entry.answer || "",
            ts: entry.at,
            sources: entry.sources || []
          }
        ];
      });
    setMessages(mapped);
  }, [repoHistory]);

  async function handleAsk(e) {
    e.preventDefault();
    if (!question.trim()) {
      setError("Escribe una pregunta");
      return;
    }
    if (!filters.repo || filters.repo === "__all__") {
      setError("Selecciona un repositorio para mantener el historial separado");
      return;
    }
    setLoading(true);
    setError("");
    const currentQuestion = question.trim();
    const userMessage = {
      id: `user-${Date.now()}`,
      role: "user",
      content: currentQuestion,
      ts: new Date().toISOString(),
      sources: []
    };
    const assistantMessage = {
      id: `assistant-${Date.now()}`,
      role: "assistant",
      content: "",
      ts: new Date().toISOString(),
      sources: [],
      status: "thinking"
    };
    setMessages((prev) => [...prev, userMessage, assistantMessage]);
    try {
      const payload = {
        question: currentQuestion,
        filters: hasFilters
          ? {
              repo: filters.repo || null,
              lang: filters.lang || null,
              path_prefix: filters.path_prefix || null
            }
          : null
      };
      const result = await postAsk(payload);
      const fullText = result.answer || "";
      const sources = result.sources || [];
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMessage.id
              ? {
                  ...msg,
                  status: "typing",
                  sources,
                  confidence: result.confidence,
                  usedChunks: result.used_chunks
                }
              : msg
          )
        );
      if (typingRef.current) {
        clearInterval(typingRef.current);
      }
      let index = 0;
      typingRef.current = setInterval(() => {
        index += 1;
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === assistantMessage.id
              ? {
                  ...msg,
                  content: fullText.slice(0, index),
                  status: index >= fullText.length ? "done" : "typing"
                }
              : msg
          )
        );
        if (index >= fullText.length) {
          clearInterval(typingRef.current);
        }
      }, 35);
      const entry = {
        at: new Date().toISOString(),
        question: payload.question,
        filters: payload.filters,
        answer: fullText,
        sources
      };
      const updated = [entry, ...repoHistory].slice(0, 50);
      const nextHistory = { ...historyByRepo, [repoKey]: updated };
      setHistoryByRepo(nextHistory);
      setQuestion("");
    } catch (err) {
      setError(err.message || "Error al consultar");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="chatgpt-page">
      <div className="chatgpt-shell">
        <div className="chatgpt-header">
          <div className="chatgpt-repo">
            <span>Repo actual</span>
            <span className="repo-chip">
              {filters.repo && filters.repo !== "__all__"
                ? filters.repo
                : "Selecciona repo"}
            </span>
          </div>
          <div className="chatgpt-select">
            <label>
              Repo
              <select
                value={filters.repo}
                onChange={(e) =>
                  setFilters({ ...filters, repo: e.target.value })
                }
              >
                <option value="">Selecciona un repo</option>
                <option value="__all__">General (sin repo)</option>
                {repos.map((repo) => (
                  <option key={repo} value={repo}>
                    {repo}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        <div className="chatgpt-messages">
          {history.length === 0 && (
            <div className="chatgpt-empty">
              <h3>¿En qué puedo ayudarte?</h3>
              <p className="muted">
                Escribe una pregunta sobre el repositorio seleccionado.
              </p>
            </div>
          )}
          {messages.map((msg) => (
            <div key={msg.id} className={`chatgpt-message ${msg.role}`}>
              <div className="chatgpt-bubble">
                {msg.role === "assistant" && msg.status === "thinking" ? (
                  <div className="chatgpt-typing">
                    <span className="dot" />
                    <span className="dot" />
                    <span className="dot" />
                    <span className="typing-text">Pensando...</span>
                  </div>
                ) : (
                  <ReactMarkdown
                    remarkPlugins={[remarkGfm]}
                    rehypePlugins={[rehypeHighlight]}
                  >
                    {msg.content || " "}
                  </ReactMarkdown>
                )}
                {msg.role === "assistant" && msg.status === "typing" && (
                  <span className="chatgpt-caret" />
                )}
              </div>
              {msg.role === "assistant" && (
                <div className="chatgpt-meta">
                  {msg.usedChunks !== undefined && (
                    <span>Chunks: {msg.usedChunks}</span>
                  )}
                  {msg.confidence !== undefined && (
                    <span>Confianza: {msg.confidence}</span>
                  )}
                </div>
              )}
              {msg.role === "assistant" && msg.sources?.length > 0 && (
                <details className="chatgpt-sources">
                  <summary>Ver fuentes ({msg.sources.length})</summary>
                  <div className="sources">
                    {msg.sources.map((source, sourceIdx) => (
                      <div
                        key={`${source.path}-${sourceIdx}`}
                        className="source"
                      >
                        <div className="kv">
                          <span>Repo</span>
                          <span>{source.repo || "—"}</span>
                        </div>
                        <div className="kv">
                          <span>Path</span>
                          <span>{source.path || "—"}</span>
                        </div>
                        <div className="kv">
                          <span>Lang</span>
                          <span>{source.lang || "—"}</span>
                        </div>
                        <div className="kv">
                          <span>Symbol</span>
                          <span>{source.symbol || "—"}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </details>
              )}
              <span className="timestamp">
                {new Date(msg.ts).toLocaleString()}
              </span>
            </div>
          ))}
        </div>

        <form onSubmit={handleAsk} className="chatgpt-input">
          <div className="chatgpt-input-box">
            <textarea
              rows={3}
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Escribe tu pregunta..."
            />
            <div className="chatgpt-input-actions">
              <button
                type="submit"
                disabled={loading || !filters.repo || filters.repo === "__all__"}
              >
                Enviar
              </button>
              <button
                type="button"
                className="secondary"
                onClick={() => setQuestion("")}
              >
                Limpiar
              </button>
            </div>
          </div>
          <details className="chatgpt-advanced">
            <summary>Filtros avanzados</summary>
            <div className="chatgpt-advanced-grid">
              <label>
                Lenguaje
                <select
                  value={filters.lang}
                  onChange={(e) =>
                    setFilters({ ...filters, lang: e.target.value })
                  }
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
                  value={filters.path_prefix}
                  onChange={(e) =>
                    setFilters({ ...filters, path_prefix: e.target.value })
                  }
                  placeholder="/ruta/al/repo/src"
                />
              </label>
            </div>
          </details>
        </form>
      </div>
    </div>
  );
}
