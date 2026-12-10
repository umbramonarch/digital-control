export async function fetchJson(url, opts = {}) {
  const init = {
    method: opts.method || "GET",
    headers: { "Content-Type": "application/json" },
  };
  if (opts.body !== undefined) {
    init.body = JSON.stringify(opts.body);
  }
  const resp = await fetch(url, init);
  if (!resp.ok) {
    const text = await resp.text();
    throw new Error(`${resp.status}: ${text}`);
  }
  return resp.json();
}

export function runJob(url, body, onProgress) {
  return new Promise(async (resolve, reject) => {
    try {
      const resp = await fetchJson(url, { method: "POST", body });
      if (resp.state === "Done" && resp.result) {
        resolve({ ...resp.result, cached: Boolean(resp.cached) });
        return;
      }
      if (resp.state === "Failed") {
        reject(new Error(resp.error || "SIMBA job failed"));
        return;
      }
      const es = new EventSource(`/api/jobs/${resp.job_id}/events`);
      es.addEventListener("progress", (e) => {
        const ev = JSON.parse(e.data);
        if (onProgress) onProgress(ev);
        if (ev.state === "Done") {
          es.close();
          resolve({ ...ev.result, cached: Boolean(ev.cached) });
        } else if (ev.state === "Failed" || ev.state === "Cancelled") {
          es.close();
          reject(new Error(ev.error || ev.message || ev.state));
        }
      });
      es.onerror = async () => {
        es.close();
        try {
          const poll = await fetchJson(`/api/jobs/${resp.job_id}`);
          if (poll.state === "Done" && poll.result) {
            resolve({ ...poll.result, cached: Boolean(poll.cached) });
          } else {
            reject(new Error(poll.error || "SSE connection lost"));
          }
        } catch (err) {
          reject(err);
        }
      };
    } catch (err) {
      reject(err);
    }
  });
}
