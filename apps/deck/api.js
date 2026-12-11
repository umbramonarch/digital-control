const _ACTIVE_STREAMS = new Set();

export function closeActiveStreams() {
  for (const stream of _ACTIVE_STREAMS) {
    try {
      stream.close();
    } catch (_err) {
    }
  }
  _ACTIVE_STREAMS.clear();
}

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
    let settled = false;
    const finish = (fn, val) => {
      if (settled) return;
      settled = true;
      fn(val);
    };

    try {
      const resp = await fetchJson(url, { method: "POST", body });
      if (resp.state === "Done" && resp.result) {
        finish(resolve, { ...resp.result, cached: Boolean(resp.cached) });
        return;
      }
      if (resp.state === "Failed") {
        finish(reject, new Error(resp.error || "SIMBA job failed"));
        return;
      }
      if (resp.state === "Cancelled") {
        finish(resolve, null);
        return;
      }

      const pollUntilDone = async () => {
        let netErrors = 0;
        while (!settled) {
          await new Promise((r) => setTimeout(r, 500));
          if (settled) return;
          try {
            const poll = await fetchJson(`/api/jobs/${resp.job_id}`);
            netErrors = 0;
            if (onProgress && poll.message) onProgress(poll);
            if (poll.state === "Done" && poll.result) {
              finish(resolve, { ...poll.result, cached: Boolean(poll.cached) });
              return;
            }
            if (poll.state === "Cancelled") {
              finish(resolve, null);
              return;
            }
            if (poll.state === "Failed") {
              finish(reject, new Error(poll.error || "SIMBA job failed"));
              return;
            }
          } catch (err) {
            netErrors += 1;
            if (netErrors >= 5) {
              finish(reject, err);
              return;
            }
          }
        }
      };

      const es = new EventSource(`/api/jobs/${resp.job_id}/events`);
      const tracked = {
        close: () => {
          es.close();
          if (!settled) finish(resolve, null);
        },
      };
      _ACTIVE_STREAMS.add(tracked);

      const cleanupEs = () => {
        es.close();
        _ACTIVE_STREAMS.delete(tracked);
      };

      es.addEventListener("progress", async (e) => {
        const ev = JSON.parse(e.data);
        if (onProgress) onProgress(ev);
        if (ev.state === "Done") {
          cleanupEs();
          if (ev.result) {
            finish(resolve, { ...ev.result, cached: Boolean(ev.cached) });
          } else {
            try {
              const poll = await fetchJson(`/api/jobs/${resp.job_id}`);
              if (poll.result) {
                finish(resolve, { ...poll.result, cached: Boolean(poll.cached) });
              } else {
                finish(reject, new Error("missing job result"));
              }
            } catch (err) {
              finish(reject, err);
            }
          }
        } else if (ev.state === "Cancelled") {
          cleanupEs();
          finish(resolve, null);
        } else if (ev.state === "Failed") {
          cleanupEs();
          finish(reject, new Error(ev.error || ev.message || ev.state));
        }
      });

      es.onerror = () => {
        es.close();
        _ACTIVE_STREAMS.delete(tracked);
        if (!settled) {
          pollUntilDone();
        }
      };
    } catch (err) {
      finish(reject, err);
    }
  });
}
