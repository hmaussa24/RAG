const API_BASE = import.meta.env.VITE_API_BASE_URL || "";

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || `Error ${response.status}`);
  }
  return response.json();
}

export function getHealth() {
  return request("/health");
}

export function getRepos() {
  return request("/repos");
}

export function getReposDetails() {
  return request("/repos/details");
}

export function getStats() {
  return request("/stats");
}

export function postIngest(repo, options = {}) {
  return request("/ingest", {
    method: "POST",
    body: JSON.stringify({ repo, force: Boolean(options.force) })
  });
}

export function getLocalRepos() {
  return request("/local-repos");
}

export function postIngestLocal(name, options = {}) {
  return request("/ingest-local", {
    method: "POST",
    body: JSON.stringify({ name, force: Boolean(options.force) })
  });
}

export function getJobStatus(id) {
  return request(`/jobs/${id}`);
}

export function getJobsErrors() {
  const url = `${API_BASE}/jobs/errors`;
  return fetch(url)
    .then(async (response) => {
      if (response.status === 404) {
        return { items: [], unavailable: true };
      }
      if (!response.ok) {
        const text = await response.text();
        throw new Error(text || `Error ${response.status}`);
      }
      const data = await response.json();
      return { ...data, unavailable: false };
    })
    .catch((err) => {
      if (String(err?.message || "").includes("404")) {
        return { items: [], unavailable: true };
      }
      throw err;
    });
}

export function postReindex() {
  return request("/reindex", {
    method: "POST"
  });
}

export function postAsk(payload) {
  return request("/ask", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function getChunks(params = {}) {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== null && String(value).length > 0) {
      query.set(key, String(value));
    }
  });
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request(`/chunks${suffix}`);
}

export function getChunkDetail(id) {
  return request(`/chunks/${id}`);
}

export function getChatHistory(repo, limit = 50) {
  const query = new URLSearchParams();
  if (repo) {
    query.set("repo", repo);
  }
  if (limit) {
    query.set("limit", String(limit));
  }
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request(`/chat/history${suffix}`);
}
