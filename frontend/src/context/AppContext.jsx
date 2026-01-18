import React, { createContext, useCallback, useEffect, useMemo, useState } from "react";
import {
  getHealth,
  getRepos,
  getReposDetails,
  getStats,
  getLocalRepos,
  getJobsErrors
} from "../api.js";

export const AppContext = createContext(null);

export function AppProvider({ children }) {
  const [health, setHealth] = useState(null);
  const [repos, setRepos] = useState([]);
  const [repoDetails, setRepoDetails] = useState([]);
  const [stats, setStats] = useState(null);
  const [localRepos, setLocalRepos] = useState([]);
  const [localRoot, setLocalRoot] = useState("");
  const [jobsErrors, setJobsErrors] = useState([]);
  const [jobsErrorsUnavailable, setJobsErrorsUnavailable] = useState(false);
  const [autoRefreshErrors, setAutoRefreshErrors] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [historyByRepo, setHistoryByRepo] = useState({});
  const [toast, setToast] = useState("");

  useEffect(() => {
    const savedByRepo = localStorage.getItem("rag_history_by_repo");
    if (savedByRepo) {
      try {
        setHistoryByRepo(JSON.parse(savedByRepo));
        return;
      } catch {
        setHistoryByRepo({});
      }
    }
    const legacy = localStorage.getItem("rag_history");
    if (legacy) {
      try {
        const legacyItems = JSON.parse(legacy);
        const migrated = { __all__: legacyItems };
        setHistoryByRepo(migrated);
        localStorage.setItem(
          "rag_history_by_repo",
          JSON.stringify(migrated)
        );
      } catch {
        setHistoryByRepo({});
      }
    }
  }, []);

  const refreshAll = useCallback(async () => {
    setError("");
    try {
      const [
        healthData,
        reposData,
        statsData,
        localData,
        errorsData,
        detailsData
      ] = await Promise.all([
        getHealth(),
        getRepos(),
        getStats(),
        getLocalRepos(),
        getJobsErrors(),
        getReposDetails()
      ]);
      setHealth(healthData);
      setRepos(reposData.repos || []);
      setStats(statsData);
      setLocalRepos(localData.repos || []);
      setLocalRoot(localData.root || "");
      setJobsErrors(errorsData.items || []);
      setJobsErrorsUnavailable(Boolean(errorsData.unavailable));
      setRepoDetails(detailsData.items || []);
    } catch (err) {
      setError(err.message || "Error al cargar datos");
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  useEffect(() => {
    if (!autoRefreshErrors) return undefined;
    let active = true;
    const interval = setInterval(async () => {
      try {
        const errorsData = await getJobsErrors();
        if (!active) return;
        setJobsErrors(errorsData.items || []);
        setJobsErrorsUnavailable(Boolean(errorsData.unavailable));
        if (errorsData.unavailable) {
          setAutoRefreshErrors(false);
        }
      } catch (err) {
        if (!active) return;
        setError(err.message || "Error al cargar errores");
      }
    }, 5000);
    return () => {
      active = false;
      clearInterval(interval);
    };
  }, [autoRefreshErrors]);

  useEffect(() => {
    if (!toast) return undefined;
    const timeout = setTimeout(() => setToast(""), 4000);
    return () => clearTimeout(timeout);
  }, [toast]);

  const repoCards = useMemo(() => {
    if (repoDetails.length > 0) {
      return repoDetails.map((repo) => ({
        name: repo.name,
        chunks: repo.chunks,
        langs: repo.langs || {},
        lastIndexed: repo.last_indexed || null
      }));
    }
    return repos.map((repo) => ({
      name: repo,
      chunks: stats?.repos?.[repo] ?? 0,
      langs: {},
      lastIndexed: null
    }));
  }, [repos, stats, repoDetails]);

  const value = {
    health,
    repos,
    repoCards,
    repoDetails,
    stats,
    localRepos,
    localRoot,
    jobsErrors,
    jobsErrorsUnavailable,
    autoRefreshErrors,
    setAutoRefreshErrors,
    loading,
    setLoading,
    error,
    setError,
    historyByRepo,
    setHistoryByRepo,
    toast,
    setToast,
    refreshAll
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

