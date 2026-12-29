import { useState, useEffect } from "react";
const date = (n: number) => (n ? new Date(n * 1000).toLocaleString() : "—");
const names = (s: string) => s.replaceAll("_", " ");
const json = (o: any) => (
  <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
    {JSON.stringify(o, null, 2)}
  </pre>
);
function fields(
  obj: any,
  keys: string,
  change: (x: any) => void,
  options: any = {},
) {
  return (
    <div className="leadgrid">
      {keys
        .trim()
        .split(" ")
        .map((k) => {
          const v = obj[k],
            set = (n: any) => change({ ...obj, [k]: n });
          return (
            <label key={k}>
              {k === "ids" ? "Business IDs (comma separated)" : names(k)}
              {options[k] ? (
                <select value={v} onChange={(e) => set(e.target.value)}>
                  {options[k].map((x: string) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              ) : typeof v === "boolean" ? (
                <input
                  type="checkbox"
                  checked={v}
                  onChange={(e) => set(e.target.checked)}
                />
              ) : Array.isArray(v) ? (
                <input
                  key={k}
                  defaultValue={v.join(",")}
                  onChange={(e) =>
                    set(
                      e.target.value
                        .split(",")
                        .filter((x) => x.trim())
                        .map(Number),
                    )
                  }
                />
              ) : (
                <input
                  type={
                    typeof v === "number"
                      ? "number"
                      : ["start", "end"].includes(k)
                        ? "datetime-local"
                        : "text"
                  }
                  value={v ?? ""}
                  onChange={(e) =>
                    set(
                      typeof v === "number"
                        ? Number(e.target.value)
                        : ["start", "end"].includes(k)
                          ? e.target.value || null
                          : e.target.value,
                    )
                  }
                />
              )}
            </label>
          );
        })}
    </div>
  );
}
export default function Pilot({
  api,
}: {
  api: (s: string, d?: any) => Promise<any>;
}) {
  const [lib, L] = useState<any>(),
    [dash, D] = useState<any>(),
    [tab, T] = useState("Runs"),
    [draft, B] = useState<any>(),
    [edit, E] = useState<any>({}),
    [plan, P] = useState<any>(),
    [error, M] = useState(""),
    [busy, H] = useState(false),
    [detail, R] = useState<any>(),
    [filter, F] = useState(""),
    [offset, O] = useState(0),
    [limits, S] = useState<any>(),
    [versions, V] = useState<any[]>([]),
    [serial, K] = useState(0);
  const call = (path: string, data?: any) => api("/pilot/" + path, data);
  async function act(fn: () => Promise<any>) {
    H(true);
    M("");
    try {
      await fn();
      L(await call("library"));
    } catch (e: any) {
      M(e.message);
    } finally {
      H(false);
    }
  }
  useEffect(() => {
    act(async () => {});
  }, []);
  const id = detail?.run.id;
  useEffect(() => {
    if (busy) return;
    let live = true,
      pending = false;
    async function refresh() {
      if (pending || document.hidden) return;
      pending = true;
      try {
        const d = await call(
          "dashboard?offset=" + offset + "&status=" + filter,
        );
        const r = id && tab === "Runs" ? await call("detail?id=" + id) : null;
        if (live) {
          D(d);
          S((prev: any) => prev ?? d.limits);
          if (r) R(r);
          if (tab === "Library") {
            const l = await call("library");
            if (live) L(l);
          }
        }
      } catch (e: any) {
        if (live) M(e.message);
      } finally {
        pending = false;
      }
    }
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => {
      live = false;
      clearInterval(timer);
    };
  }, [busy, tab, id, filter, offset]);
  if (!lib || !dash)
    return <p role="status">{error || "Loading automation queue…"}</p>;
  function update(d: any) {
    B(d);
    P(null);
  }
  function open(d: any, f?: any) {
    E(f ? { id: f.id, version: f.version } : {});
    update(d);
    K(serial + 1);
    T("Builder");
  }
  function mode(m: string) {
    if (
      m === "Stopped" &&
      !confirm(
        "Cancel unfinished workflows and stop dispatch? In-flight operations may finish.",
      )
    )
      return;
    act(() => call("settings", { mode: m, limits: dash.limits }));
  }
  function command(command: string, x?: any) {
    if (
      ["Cancel", "Skip"].includes(command) &&
      !confirm(
        command +
          " this " +
          (command === "Skip" ? "record" : "workflow run") +
          "?",
      )
    )
      return;
    const reason = ["Approve", "Retry"].includes(command)
      ? prompt(
          x?.action === "A05"
            ? "Confirm authorisation for this exact website. Enter permission reference"
            : "Record your review or retry reason",
        )
      : "";
    if (reason === null) return;
    act(() => call("control", { id, command, reason, token: x?.token }));
  }
  const state = detail?.run.state;
  return (
    <fieldset className="leads" disabled={busy}>
      <div className="notice" role="status">
        {error || (busy ? "Updating…" : "")}
      </div>
      <section>
        <strong>Local worker · {dash.mode}</strong> · {dash.resources[0]} MB
        process · {dash.resources[1]} MB available
        <p>
          Runs only while the application is open. Stop requests cancellation at
          safe boundaries.
        </p>
        <button
          onClick={() => mode(dash.mode === "Active" ? "Paused" : "Active")}
        >
          {dash.mode === "Active" ? "Pause all" : "Resume dispatch"}
        </button>
        <button onClick={() => mode("Stopped")}>Emergency stop</button>
      </section>
      {[
        "Runs",
        "Library",
        "Builder",
        "Notifications",
        "Settings & backups",
      ].map((t) => (
        <button
          key={t}
          className={tab === t ? "primary" : ""}
          onClick={() => T(t)}
        >
          {t}
        </button>
      ))}
      {tab === "Runs" && (
        <>
          <section className="leadgrid">
            {Object.keys(dash.metrics).map((k) => (
              <div key={k}>
                {names(k)} <strong>{dash.metrics[k] ?? "—"}</strong>
              </div>
            ))}
          </section>
          {detail && (
            <section>
              <button onClick={() => R(null)}>Close detail</button>
              <h2>
                Run #{id} · {state}
              </h2>
              <p>
                {detail.run.origin} · v{detail.run.version} ·{" "}
                {detail.run.started
                  ? (detail.run.finished ?? Math.floor(Date.now() / 1000)) -
                    detail.run.started
                  : 0}
                s elapsed
              </p>
              {(state === "PAUSED"
                ? ["Resume", "Cancel"]
                : state === "WAITING_APPROVAL"
                  ? ["Skip", "Cancel"]
                  : ["COMPLETED_WITH_ERRORS", "FAILED"].includes(state)
                    ? ["Retry"]
                    : !detail.run.finished
                      ? ["Pause", "Cancel"]
                      : []
              ).map((c) => (
                <button key={c} onClick={() => command(c)}>
                  {c}
                </button>
              ))}
              {detail.steps.map((x: any) => (
                <div key={x.id} className="leadrow">
                  <div>
                    <strong>
                      {x.bid ? "#" + x.bid : "System"} · {lib.actions[x.action]}
                    </strong>
                    <p>
                      {x.state} · {x.attempts} attempts
                    </p>
                  </div>
                  <div style={{ overflowWrap: "anywhere" }}>
                    {x.error || x.result}
                    {x.token && (
                      <>
                        {json(x.inputs)}
                        {x.documents.length > 0 && (
                          <>
                            Inspect these versions in Document Studio
                            {json(x.documents)}
                          </>
                        )}
                        <button
                          className="primary"
                          onClick={() => command("Approve", x)}
                        >
                          Approve checkpoint
                        </button>
                      </>
                    )}
                  </div>
                </div>
              ))}
              <details>
                <summary>Record outcomes and execution log</summary>
                {json(detail.records)}
                {detail.history.map((h: any) => (
                  <p key={h.id}>
                    {date(h.created)} · {h.state} · {h.message}
                  </p>
                ))}
              </details>
            </section>
          )}
          <section>
            <h2>Execution history</h2>
            <label>
              Queue filter
              <select
                value={filter}
                onChange={(e) => {
                  F(e.target.value);
                  O(0);
                }}
              >
                <option value="">All states</option>
                {[
                  "QUEUED",
                  "RUNNING",
                  "WAITING_APPROVAL",
                  "RETRY_SCHEDULED",
                  "PAUSED",
                  "FAILED",
                  "COMPLETED_WITH_ERRORS",
                  "CANCELLED",
                  "COMPLETED",
                ].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
            </label>
            {!dash.runs.length && (
              <p>No matching runs. Open Library to configure a workflow.</p>
            )}
            {dash.runs.map((r: any) => (
              <div className="leadrow" key={r.id}>
                <button
                  onClick={() =>
                    act(async () => R(await call("detail?id=" + r.id)))
                  }
                >
                  #{r.id} · {r.name}
                </button>
                <span>
                  {r.state} · {r.done}/{r.total} steps{" "}
                  {(r.failed > 0 || r.skipped > 0) && (
                    <strong className="block">
                      Review · {r.failed} failed · {r.skipped} skipped
                    </strong>
                  )}
                </span>
                <span>
                  {r.note} {!r.finished && " · Due " + date(r.due)}
                </span>
              </div>
            ))}
            <button disabled={!offset} onClick={() => O(offset - 40)}>
              Previous
            </button>
            <button
              disabled={dash.runs.length < 40}
              onClick={() => O(offset + 40)}
            >
              Next
            </button>
            <details>
              <summary>Shared queue · next 50 jobs</summary>
              {json(dash.jobs)}
            </details>
          </section>
        </>
      )}
      {tab === "Library" && (
        <>
          <section>
            <h2>Saved workflows & schedules</h2>
            {!lib.flows.length && (
              <p>Choose a template below. New versions start inactive.</p>
            )}
            {lib.flows.map((f: any) => {
              const d = JSON.parse(f.data);
              return (
                <div key={f.id} className="leadrow">
                  <div>
                    <strong>{d.name}</strong> · v{f.version}
                    <p>
                      {f.trigger} · Next {date(f.next)}
                    </p>
                  </div>
                  <div>
                    <button onClick={() => open(d, f)}>Edit</button>
                    <button onClick={() => open(d)}>Duplicate</button>
                    <button
                      onClick={() =>
                        act(async () => V(await call("versions?id=" + f.id)))
                      }
                    >
                      History
                    </button>
                    <button
                      onClick={() =>
                        act(() =>
                          call("activate", { id: f.id, active: !f.active }),
                        )
                      }
                    >
                      {f.active ? "Deactivate" : "Activate"}
                    </button>
                    {f.active && (
                      <button
                        className="primary"
                        onClick={() =>
                          act(async () => {
                            const i = await call("run", {
                              id: f.id,
                              key: crypto.randomUUID(),
                            });
                            R(await call("detail?id=" + i));
                            T("Runs");
                          })
                        }
                      >
                        Run now
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
            {versions.map((v) => (
              <button key={v.version} onClick={() => open(JSON.parse(v.data))}>
                Copy {JSON.parse(v.data).name} v{v.version}
              </button>
            ))}
          </section>
          <section>
            <h2>Start from a template</h2>
            <div className="leadgrid">
              {Object.keys(lib.templates).map((k) => (
                <button key={k} onClick={() => open(lib.templates[k])}>
                  {k} · {lib.templates[k].name}
                </button>
              ))}
            </div>
          </section>
        </>
      )}
      {tab === "Builder" && (
        <section key={serial}>
          <h2>Workflow builder</h2>
          <button onClick={() => open(lib.templates.A03)}>New workflow</button>
          <label>
            Import JSON
            <input
              type="file"
              accept=".json"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file)
                  act(async () => {
                    if (file.size > 50000) throw Error("Maximum 50 KB");
                    const d = JSON.parse(await file.text());
                    open((await call("plan", d)).definition);
                  });
              }}
            />
          </label>
          {draft && (
            <>
              {fields(
                draft,
                "name description trigger ids town industry stage limit timeout step_seconds retries failure",
                update,
                {
                  trigger: lib.triggers,
                  failure: ["Stop", "Skip record", "Independent", "Review"],
                },
              )}
              <p>
                Timeouts in seconds. Blank filters select up to the record
                limit. System actions run alone.
              </p>
              {fields(draft, "start end timezone hours", update)}
              <p>
                Hours restrict execution to weekdays from 08:00 to 17:00 local
                time.
              </p>
              {draft.trigger === "Schedule" &&
                fields(draft, "frequency interval missed", update, {
                  frequency: ["Once", "Hourly", "Daily", "Weekly", "Monthly"],
                  missed: ["Skip", "Once", "Catch up"],
                })}
              <h3>Steps</h3>
              <p>
                After lists required earlier step numbers, separated by commas.
                Mandatory approvals always apply.
              </p>
              {draft.steps.map((s: any, i: number) => {
                const set = (n: any) =>
                  update({
                    ...draft,
                    steps: draft.steps.map((x: any, j: number) =>
                      j === i ? n : x,
                    ),
                  });
                return (
                  <section key={i}>
                    <label>
                      Step {i + 1}
                      <select
                        value={s.action}
                        onChange={(e) => set({ ...s, action: e.target.value })}
                      >
                        {Object.keys(lib.actions).map((k) => (
                          <option key={k} value={k}>
                            {k} · {lib.actions[k]}
                          </option>
                        ))}
                      </select>
                    </label>
                    {fields(
                      s,
                      "after condition " +
                        (lib.gates.includes(s.action) ? "" : "approval ") +
                        (["A17", "A18"].includes(s.action) ? "days" : ""),
                      set,
                      {
                        condition: [
                          "Always",
                          "Website",
                          "Qualified",
                          "Client",
                          "Nonclient",
                        ],
                      },
                    )}
                    {lib.gates.includes(s.action) && (
                      <strong>Owner approval required</strong>
                    )}
                  </section>
                );
              })}
              <button
                onClick={() =>
                  update({
                    ...draft,
                    steps: [...draft.steps, lib.templates.A08.steps[0]],
                  })
                }
              >
                Add step
              </button>
              <button
                disabled={draft.steps.length === 1}
                onClick={() =>
                  update({ ...draft, steps: draft.steps.slice(0, -1) })
                }
              >
                Remove last step
              </button>
              <button
                onClick={() => act(async () => P(await call("plan", draft)))}
              >
                Dry run
              </button>
              <button
                onClick={() => {
                  const a = document.createElement("a");
                  a.href = URL.createObjectURL(
                    new Blob([JSON.stringify(draft, null, 2)], {
                      type: "application/json",
                    }),
                  );
                  a.download = "workflow.json";
                  a.click();
                  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
                }}
              >
                Export JSON
              </button>
              <button
                className="primary"
                onClick={() =>
                  act(async () => {
                    await call("save", { ...edit, definition: draft });
                    B(null);
                    T("Library");
                  })
                }
              >
                Save inactive
              </button>
              {plan && (
                <section>
                  <h3>Dry run · no writes</h3>
                  <p>{plan.requirements}</p>
                  {json(plan.steps)}
                  {json(plan.records)}
                </section>
              )}
            </>
          )}
        </section>
      )}
      {tab === "Notifications" && (
        <section>
          {!dash.notices.length && "No notifications."}
          {dash.notices.map((n: any) => (
            <div className="leadrow" key={n.id}>
              <span>
                {date(n.created)} · {n.message} · {n.status}
              </span>
              <div>
                {["Read", "Unread", "Acknowledged", "Dismissed"]
                  .filter((s) => s !== n.status)
                  .map((status) => (
                    <button
                      key={status}
                      onClick={() =>
                        act(() => call("notice", { id: n.id, status }))
                      }
                    >
                      {status}
                    </button>
                  ))}
              </div>
            </div>
          ))}
        </section>
      )}
      {tab === "Settings & backups" && (
        <section>
          <h2>Dispatch limits</h2>
          <p>
            Capacity counts open workflows. Minimum free memory and maximum
            process memory are in MB. Cooldown is seconds per domain. Events are
            limited per tick. Retention prompts review without deleting files.
          </p>
          {fields(limits, Object.keys(limits).join(" "), S)}
          <button
            onClick={() =>
              act(() => call("settings", { mode: dash.mode, limits }))
            }
          >
            Save limits
          </button>
          <h2>Verified backups</h2>
          {!dash.backups.length && "Use template A28 for a local snapshot."}
          {dash.backups.map((b: any) => (
            <div key={b.step} className="leadrow">
              {date(b.created)} · {b.filename} · {b.bytes} bytes
              <button
                onClick={() =>
                  act(async () => {
                    await call("verify", { step: b.step });
                    M("Integrity verified");
                  })
                }
              >
                Verify again
              </button>
            </div>
          ))}
        </section>
      )}
    </fieldset>
  );
}
