import { useState, useEffect, ReactNode } from "react";
type Data = Record<string, any>;
const label = (s: string) =>
  (
    ({
      bid: "Business ID",
      doc: "Invoice number",
      pid: "Verified payment ID",
      quote: "Accepted quotation ID",
      contract: "Accepted offer ID",
      dated: "Date",
      ref: "Reference",
      unit: "Unit price",
      first: "First billing month",
      last: "Contract end",
      interval: "Months per invoice",
      days: "Payment days",
      month: "Month (first day)",
      amount: "Amount",
      terms: "Payment terms",
      paid: "Paid",
      free_now: "Available now",
    }) as Data
  )[s] || s.replaceAll("_", " ");
const currency = (n: number) =>
  "R " +
  (n < 0 ? "−" : "") +
  Math.floor(Math.abs(n) / 100).toLocaleString("en-ZA") +
  "." +
  String(Math.abs(n) % 100).padStart(2, "0");
const dates = ["dated", "due", "first", "last", "month", "paid"];
const integer = [
  "bid",
  "doc",
  "pid",
  "quote",
  "contract",
  "months",
  "interval",
  "days",
  "collection",
  "retention",
  "customers",
];
const key = (k: string) => k.replace("?", "");
export default function Capital({
  api,
  token,
  legacy,
}: {
  api: (url: string, d?: any) => Promise<any>;
  token: string;
  legacy: ReactNode;
}) {
  const [cfg, C] = useState<Data>(),
    [tab, T] = useState("Overview"),
    [data, D] = useState<Data>(),
    [period, P] = useState({ start: "", end: "" }),
    [q, Q] = useState(""),
    [offset, O] = useState(0),
    [notice, N] = useState(""),
    [busy, B] = useState(false),
    [loading, L] = useState(true),
    [serial, S] = useState(0),
    [count, K] = useState(1),
    [detail, V] = useState<Data>(),
    [quote, H] = useState(false);
  const call = (s: string, d?: any) => api("/capital/" + s, d);
  const query = new URLSearchParams({
    ...period,
    q,
    offset: String(offset),
    name: tab,
  }).toString();
  useEffect(() => {
    call("config")
      .then((c) => {
        C(c);
        P({ start: c.day.slice(0, 7) + "-01", end: c.day });
      })
      .catch((e) => N(e.message));
  }, []);
  useEffect(() => {
    if (!period.end || tab === "Legacy ledger") return;
    let live = true;
    L(true);
    D(undefined);
    call("report?" + query)
      .then((r) => {
        if (live) D(r);
      })
      .catch((e) => {
        if (live) N(e.message);
      })
      .finally(() => {
        if (live) L(false);
      });
    return () => {
      live = false;
    };
  }, [query, serial]);
  if (!cfg) return <p role="status">{notice || "Loading Capital…"}</p>;
  const has = (r: string) => cfg.rights.includes(r);
  const choices: Data = {
    method: ["EFT", "Cash", "Card", "Other"],
    category: cfg.categories,
    kind: ["Credit", "Refund", "Reversal"],
    type: ["Setup", "Monthly", "Third party", "Advertising"],
    name: ["Base", "Conservative", "Optimistic"],
  };
  async function action(fn: () => Promise<any>) {
    B(true);
    N("");
    try {
      await fn();
    } catch (e: any) {
      N(e.message);
    } finally {
      B(false);
    }
  }
  function field(raw: string, prefix = "") {
    const k = key(raw),
      name = prefix + k;
    const attrs = { name, required: !raw.endsWith("?") };
    return (
      <label key={name}>
        {label(k)}
        {!attrs.required ? " (optional)" : ""}
        {choices[k] ? (
          <select {...attrs}>
            {choices[k].map((v: string) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        ) : ["optional", "recurring"].includes(k) ? (
          <input type="checkbox" name={name} />
        ) : (
          <input
            {...attrs}
            type={
              dates.includes(k)
                ? "date"
                : integer.includes(k) || k === "quantity"
                  ? "number"
                  : "text"
            }
            defaultValue={
              dates.includes(k)
                ? ["month", "first"].includes(k)
                  ? cfg!.day.slice(0, 7) + "-01"
                  : cfg!.day
                : ((
                    {
                      quantity: 1,
                      months: 1,
                      discount: "0",
                      setup: "0",
                      interval: 1,
                      days: 14,
                    } as Data
                  )[k] ?? "")
            }
          />
        )}
      </label>
    );
  }
  function form(right: string, path: string, title: string, fields: string) {
    if (!has(right)) return null;
    return (
      <details key={path}>
        <summary>{title}</summary>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget,
              raw = new FormData(form);
            const body: Data = {};
            for (const [k, v] of raw.entries())
              if (!k.includes(":") && v !== "") body[k] = v;
            if (path === "invoice" && !quote) {
              body.items = Array.from({ length: count }, (_, i) =>
                Object.fromEntries(
                  [
                    "label",
                    "type",
                    "quantity",
                    "unit",
                    "discount",
                    "optional",
                  ].map((k) => [
                    k === "type" ? "kind" : k,
                    raw.get(i + ":" + k) ?? false,
                  ]),
                ),
              );
            }
            if (!confirm(title + "? This saves a local record.")) return;
            action(async () => {
              const result = await call(path, body);
              form.reset();
              K(1);
              H(false);
              N(
                title +
                  " · Saved" +
                  (typeof result === "number" ? " #" + result : ""),
              );
              S(serial + 1);
              O(0);
            });
          }}
        >
          <div className="leadgrid">
            {fields.split(" ").map((k) => field(k))}
          </div>
          {path === "invoice" && (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={quote}
                  onChange={(e) => H(e.target.checked)}
                />{" "}
                Use accepted Studio quotation
              </label>
              {quote ? (
                field("quote")
              ) : (
                <>
                  {field("months")}
                  {Array.from({ length: count }, (_, i) => (
                    <div className="leadrow" key={i}>
                      {[
                        "label",
                        "type",
                        "quantity",
                        "unit",
                        "discount",
                        "optional",
                      ].map((k) => field(k, i + ":"))}
                    </div>
                  ))}
                  <button
                    type="button"
                    disabled={count >= 40}
                    onClick={() => K(count + 1)}
                  >
                    Add line
                  </button>
                  <button
                    type="button"
                    disabled={count <= 1}
                    onClick={() => K(count - 1)}
                  >
                    Remove last line
                  </button>
                </>
              )}
              <p>
                Monthly prices apply for the selected months. Optional lines are
                excluded. Tax and payment instructions come from Studio
                branding.
              </p>
            </>
          )}
          <button className="primary">Save {title.toLowerCase()}</button>
        </form>
      </details>
    );
  }
  async function download(path: string, fmt: string) {
    const r = await fetch("/capital/" + path + "&fmt=" + fmt, {
      headers: { Authorization: token },
    });
    if (!r.ok)
      throw Error("Export unavailable. Check permissions and report size.");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(await r.blob());
    link.download = "Capital-" + tab + "." + fmt;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 2000);
  }
  function controls(r: Data) {
    const button = (right: string, a: string, allowed: boolean) =>
      allowed &&
      has(right) && (
        <button
          onClick={() => {
            const evidence = prompt(
              a === "Issue"
                ? "Only after actual delivery. Enter delivery evidence"
                : a + " · Enter authorisation or evidence reference",
            );
            if (!evidence) return;
            const paid =
              a === "Pay expense"
                ? prompt("Actual payment date YYYY-MM-DD", cfg!.day)
                : undefined;
            if (paid === null) return;
            action(async () => {
              await call("decision", {
                id: r.id ?? r.doc,
                action: a,
                evidence,
                paid,
              });
              S(serial + 1);
              V(undefined);
              N(a + " · Recorded");
            });
          }}
        >
          {a}
        </button>
      );
    return (
      <div className="flex flex-wrap gap-2">
        {tab === "Invoices" && (
          <>
            <button
              onClick={() =>
                action(async () =>
                  V({ doc: r.doc, ...(await call("preview?doc=" + r.doc)) }),
                )
              }
            >
              Inspect #{r.doc}
            </button>
            {button("prepare_invoice", "Submit", r.state === "DRAFT")}
            {button(
              "approve_invoice",
              "Approve",
              r.state === "PENDING_APPROVAL",
            )}
            {button("approve_invoice", "Issue", r.state === "APPROVED")}
            {button(
              "approve_invoice",
              "Cancel",
              !r.issued && r.state !== "CANCELLED",
            )}
            {has("export_finance") &&
              ["pdf", "html"].map((f) => (
                <button
                  key={f}
                  onClick={() => action(() => download("file?doc=" + r.doc, f))}
                >
                  Invoice {f.toUpperCase()}
                </button>
              ))}
          </>
        )}
        {tab === "Payments" && button("verify_payment", "Verify", !r.pid)}
        {tab === "Expenses" && (
          <>
            {button("approve_expense", "Approve expense", !r.approved)}
            {button("approve_expense", "Pay expense", r.approved && !r.paid)}
          </>
        )}
        {tab === "Corrections" &&
          has("correct_finance") &&
          button("approve_invoice", "Approve correction", !r.approved)}
        {tab === "Recurring" && (
          <>
            {button("budgets", "Pause", r.status === "Active")}
            {button("budgets", "Resume", r.status === "Paused")}
            {button("budgets", "End", r.status !== "Cancelled")}
          </>
        )}
      </div>
    );
  }
  return (
    <fieldset className="leads" disabled={busy}>
      <div className="notice" role="status">
        {busy ? "Working…" : notice}
      </div>
      <h2>Capital · ZAR</h2>
      <p>
        Local management records · Johannesburg time. No transfers or automatic
        delivery.
      </p>
      <div className="flex flex-wrap gap-2">
        {[...cfg.views, ...(cfg.owner ? ["Legacy ledger"] : [])].map((v) => (
          <button
            key={v}
            className={tab === v ? "primary" : ""}
            onClick={() => {
              T(v);
              O(0);
              Q("");
              V(undefined);
              N("");
              K(1);
              H(false);
            }}
          >
            {v === "Overview"
              ? "Finance overview"
              : v === "Corrections"
                ? "Credit notes & corrections"
                : v}
          </button>
        ))}
      </div>
      {tab === "Legacy ledger" ? (
        <>
          <p>
            Unverified historical invoices and payments are separate from
            Capital period reports.
          </p>
          {legacy}
        </>
      ) : (
        <>
          <section key={tab}>
            <h2>{tab}</h2>
            {tab === "Overview" && (
              <>
                <p>
                  Capital entries only. Agency fees are gross billed before
                  credits. Cash movement includes client funds. Outstanding and
                  unallocated balances are cumulative at period end. Unknown
                  opening balances remain blank.
                </p>
                {cfg.owner &&
                  form(
                    "finance",
                    "opening",
                    "Opening cash before first Capital entry",
                    "amount",
                  )}
              </>
            )}
            {tab === "Invoices" &&
              form(
                "prepare_invoice",
                "invoice",
                "Invoice draft",
                "bid ref contract? dated due terms notes?",
              )}
            {tab === "Payments" && (
              <>
                {form(
                  "record_payment",
                  "receipt",
                  "Payment claim",
                  "bid doc? amount dated method ref evidence notes?",
                )}
                {form(
                  "verify_payment",
                  "allocate",
                  "Allocate verified funds",
                  "pid doc amount ref",
                )}
              </>
            )}
            {tab === "Corrections" && (
              <>
                <p>
                  Credit an outstanding invoice using its number. Refund or
                  reverse a verified payment using its payment ID. Include the
                  invoice number for allocated funds. Record only documented
                  corrections.
                </p>
                {form(
                  "correct_finance",
                  "adjust",
                  "Correction draft",
                  "kind doc? pid? amount ref reason",
                )}
              </>
            )}
            {tab === "Expenses" &&
              form(
                "record_expense",
                "expense",
                "Expense record",
                "bid? category amount dated supplier purpose ref recurring service? hours?",
              )}
            {tab === "Recurring" && (
              <>
                <p>
                  Active contracts only. Use Autopilot F01 to draft the next due
                  period. End the existing plan before recording amended terms.
                </p>
                {has("prepare_invoice") &&
                  form(
                    "budgets",
                    "plan",
                    "Billing plan",
                    "bid ref first last monthly setup service days interval agreement",
                  )}
              </>
            )}
            {tab === "Budgets" &&
              form(
                "budgets",
                "budget",
                "Monthly budget",
                "month category amount",
              )}
            {tab === "Services" && (
              <p>
                Exact service labels link agency fees to approved direct
                expenses. Unassigned costs are excluded. Gross estimates are
                withheld when credits need allocation.
              </p>
            )}
            {tab === "Profitability" && (
              <p>
                Estimated billed agency fees less recorded direct costs.
                Incomplete costs or credits require manual review. No recognised
                accounting profit.
              </p>
            )}
            {tab === "Scenarios" && (
              <>
                <p>
                  Hypothetical only. Enter monthly operating costs, one-time
                  acquisition costs and integer percentages for collection and
                  monthly retention.
                </p>
                {form(
                  "budgets",
                  "scenario",
                  "Hypothetical scenario",
                  "name customers monthly retention collection operating delivery_per_client acquisition months",
                )}
              </>
            )}
            {tab === "Executive" && (
              <p>
                Current operating counts appear alongside period finance totals.
                Win percentage uses won plus lost as its denominator.
              </p>
            )}
            {tab === "Receivables" && (
              <p>Outstanding at period end · Age in days past due</p>
            )}
            {tab === "Cash flow" && (
              <p>
                Daily recorded amounts. Select a week or month under Finance
                overview for period totals. These are not bank balances.
              </p>
            )}
          </section>
          <section>
            <div className="leadgrid">
              {(["start", "end"] as const).map((k) => (
                <label key={k}>
                  {k}
                  <input
                    type="date"
                    value={period[k]}
                    max={cfg!.day}
                    onChange={(e) => {
                      P({ ...period, [k]: e.target.value });
                      O(0);
                    }}
                  />
                </label>
              ))}
              <label>
                Filter results
                <input
                  value={q}
                  onChange={(e) => {
                    Q(e.target.value);
                    O(0);
                  }}
                />
              </label>
            </div>
            <button
              onClick={() => {
                S(serial + 1);
                N("");
              }}
            >
              Reload register
            </button>
            {detail && (
              <article>
                <button onClick={() => V(undefined)}>Close preview</button>
                <article className="paper">
                  <h2>
                    {detail.brand.name} · INV-
                    {String(detail.doc).padStart(6, "0")}
                  </h2>
                  <p>
                    {detail.customer} · {detail.location}
                  </p>
                  <p>
                    {detail.dated} · Due {detail.due}
                  </p>
                  {detail.quote && (
                    <p>
                      Quotation #{detail.quote} v{detail.quotation_version}
                    </p>
                  )}
                  {detail.contract && <p>Contract #{detail.contract}</p>}
                  {detail.totals.lines.map((x: string, i: number) => (
                    <p key={i}>{x}</p>
                  ))}
                  <dl className="leadgrid">
                    {[
                      "agency",
                      "Advertising",
                      "Third party",
                      "tax",
                      "total",
                    ].map((k) => (
                      <div key={k}>
                        <dt>
                          {k === "agency"
                            ? "Agency fees over " + detail.months + " month(s)"
                            : label(k)}
                        </dt>
                        <dd>{currency(detail.totals[k])}</dd>
                      </div>
                    ))}
                  </dl>
                  <p>{detail.terms}</p>
                  <p>{detail.notes}</p>
                  <p>{detail.brand.payment}</p>
                </article>
              </article>
            )}
            {loading
              ? "Loading records…"
              : data && (
                  <>
                    <strong>
                      {data.total} {data.total === 1 ? "result" : "results"} ·{" "}
                      {data.total ? offset + 1 : 0}–
                      {Math.min(offset + 25, data.total)}
                    </strong>
                    {!!data.total && has("export_finance") && (
                      <div className="flex gap-2 flex-wrap">
                        {["csv", "pdf", "html"].map((f) => (
                          <button
                            key={f}
                            onClick={() =>
                              action(() => download("report?" + query, f))
                            }
                          >
                            {f === "csv" ? "All rows" : "Page"} ·{" "}
                            {f.toUpperCase()}
                          </button>
                        ))}
                      </div>
                    )}
                    {!data.total && (
                      <p>No matching records. Check your dates and filters.</p>
                    )}
                    {data.rows.map((r: Data, i: number) => (
                      <section key={i}>
                        <dl className="leadgrid">
                          {Object.entries(r).map(([k, v]) => (
                            <div className="break-words min-w-0" key={k}>
                              <dt>
                                {k === "paid" && tab === "Expenses"
                                  ? "Payment date"
                                  : label(k)}
                              </dt>
                              <dd className="font-semibold">
                                {data.amounts.includes(k) &&
                                typeof v === "number"
                                  ? currency(v)
                                  : (v ?? "—")}
                              </dd>
                            </div>
                          ))}
                        </dl>
                        {controls(r)}
                      </section>
                    ))}
                    <button disabled={!offset} onClick={() => O(offset - 25)}>
                      Previous page
                    </button>
                    <button
                      disabled={offset + 25 >= data.total}
                      onClick={() => O(offset + 25)}
                    >
                      Next page
                    </button>
                  </>
                )}
          </section>
        </>
      )}
    </fieldset>
  );
}
