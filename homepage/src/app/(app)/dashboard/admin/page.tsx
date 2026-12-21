"use client";

/**
 * Desk admin: who is on what, until when, and the levers to fix it.
 *
 * Staff-only — the API refuses anyone without User.is_admin, so nothing here is
 * a security boundary; it is the controls.
 *
 * Clean on purpose: one stat strip, one table, one catalogue, one footnote. The
 * expiry editor is **hidden until a chip is clicked** — three controls per row
 * (date, apply, clear) made every row look like a form; a row that is not being
 * edited shows a single chip. A staff-granted plan carries an **expiry date**:
 * the quota layer refuses it the moment the date passes, and an hourly sweep
 * makes the downgrade visible everywhere, so the date column never lies.
 */

import { useState } from "react";
import { CalendarClock, Check, Download, Search, ShieldCheck, Users, X } from "lucide-react";

import { Async, errorMessage } from "@/components/app/async";
import { PageHead, Panel, SectionTitle, Stat } from "@/components/app/ui";
import { deskApi } from "@/lib/desk-api";
import { useApi } from "@/lib/use-api";
import { usePlan } from "@/lib/use-plan";
import { cn } from "@/lib/utils";

const PLANS = ["free", "plus", "pro", "premium"] as const;

const PLAN_TONE: Record<string, { color: string; border: string }> = {
  free: { color: "#9aa6b5", border: "rgba(154,166,181,0.35)" },
  plus: { color: "#8ec2ff", border: "rgba(142,194,255,0.35)" },
  pro: { color: "#fbd34d", border: "rgba(251,211,77,0.35)" },
  premium: { color: "#c9b8ff", border: "rgba(201,184,255,0.4)" },
};

function expiryLabel(ms: number | null, expired: boolean): { text: string; color: string } {
  if (expired) return { text: "expired", color: "#ff6b7d" };
  if (ms === null) return { text: "no expiry", color: "#fbd34d" };
  const days = Math.ceil((ms - Date.now()) / 86_400_000);
  if (days <= 0) return { text: "ends today", color: "#ff9f43" };
  if (days <= 7) return { text: `${days}d left`, color: "#ff9f43" };
  return { text: new Date(ms).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "2-digit" }), color: "#aab5c4" };
}

export default function AdminPage() {
  const me = usePlan();
  const overview = useApi(() => deskApi.adminOverview(), []);
  const [query, setQuery] = useState("");
  const [planFilter, setPlanFilter] = useState<string>("");
  const [page, setPage] = useState(0);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const limit = 20;

  const users = useApi(
    () => deskApi.adminUsers({ q: query || undefined, plan: planFilter || undefined, limit, offset: page * limit }),
    [query, planFilter, page],
  );
  const audit = useApi(() => deskApi.adminAudit(100), []);

  if (!me.loading && !me.isAdmin) {
    return (
      <div className="rounded-2xl border border-[#f2f5f9]/[0.12] bg-[#141a26] p-8">
        <ShieldCheck className="h-6 w-6 text-[#f6465d]" />
        <h1 className="mt-3 font-display text-[24px] font-extrabold text-[#f2f5f9]">Staff only</h1>
        <p className="mt-1 text-[14px] text-[#8d99a6]">
          This console changes plans and permissions. Your account is not marked as desk staff.
        </p>
      </div>
    );
  }

  async function patch(userId: string, body: Parameters<typeof deskApi.adminSetUser>[1], message: string, email: string) {
    setError(null);
    setNote(null);
    try {
      await deskApi.adminSetUser(userId, body);
      setNote(`${message} · ${email}`);
      users.reload();
      overview.reload();
    } catch (cause) {
      setError(errorMessage(cause));
    }
  }

  function startEdit(userId: string, current: number | null) {
    setEditing(userId);
    setDraft(current ? new Date(current).toISOString().slice(0, 10) : "");
  }

  function closeEdit() {
    setEditing(null);
    setDraft("");
  }

  async function downloadCsv() {
    setError(null);
    setNote(null);
    try {
      const response = await fetch("/api/desk/admin/users/export", { credentials: "same-origin" });
      if (!response.ok) throw new Error(`Export failed (${response.status})`);
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = "sabay-traders.csv";
      anchor.click();
      URL.revokeObjectURL(url);
      setNote("Trader book downloaded.");
    } catch (cause) {
      setError(errorMessage(cause));
    }
  }

  return (
    <div className="space-y-5">
      <PageHead
        eyebrow="Staff"
        title="Admin console"
        sub="Plans, expiries, entitlements and usage for every trader on the desk."
        right={
          <button
            type="button"
            onClick={() => void downloadCsv()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#f2f5f9]/[0.14] px-3 py-2 text-[13px] text-[#d5dbd1] transition-colors hover:border-[#f0b90b]/40"
          >
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
        }
      />

      {/* ── the desk in six numbers ────────────────────────────────── */}
      <Async query={overview}>
        {(data) => (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6">
            <Stat label="Traders" value={data.users} hint={`${data.active_today} active today`} tone="gold" />
            <Stat
              label="Paid plans"
              value={(data.by_plan.pro ?? 0) + (data.by_plan.premium ?? 0)}
              hint={`free ${data.by_plan.free ?? 0} · plus ${data.by_plan.plus ?? 0}`}
            />
            <Stat
              label="Expiring ≤ 7d"
              value={data.expiring_soon_7d}
              hint="grants ending this week"
              tone={data.expiring_soon_7d > 0 ? "bear" : undefined}
            />
            <Stat label="New · 7d" value={data.new_traders_7d} hint="signups this week" tone="bull" />
            <Stat label="Signals today" value={data.signals_today} hint={`${data.cards_24h} cards · 24h`} />
            <Stat
              label="Revenue"
              value={`$${data.revenue_total.toLocaleString("en-US", { maximumFractionDigits: 0 })}`}
              hint={`${data.paid_subscriptions} paid orders`}
              tone="gold"
            />
          </div>
        )}
      </Async>

      {/* ── the book of traders ────────────────────────────────────── */}
      <Panel className="space-y-3">
        <SectionTitle right={<Users className="h-3.5 w-3.5 text-[#f5c542]" />}>Traders</SectionTitle>

        <div className="flex flex-wrap items-center gap-2">
          <label className="flex min-w-[220px] flex-1 items-center gap-2 rounded-lg border border-[#f2f5f9]/[0.12] bg-[#141a26] px-2.5 py-1.5">
            <Search className="h-3.5 w-3.5 text-[#8d99a6]" />
            <input
              value={query}
              onChange={(event) => {
                setPage(0);
                setQuery(event.target.value);
              }}
              placeholder="Search email or name…"
              className="w-full bg-transparent text-[14px] text-[#f2f5f9] outline-none placeholder:text-[#a6ad9f]"
            />
          </label>

          <div className="flex items-center gap-1">
            {["", ...PLANS].map((option) => (
              <button
                key={option || "all"}
                type="button"
                onClick={() => {
                  setPage(0);
                  setPlanFilter(option);
                }}
                className={cn(
                  "rounded-full px-2.5 py-1 font-mono text-[12px] tracking-[0.06em] uppercase transition-colors",
                  planFilter === option
                    ? "bg-[var(--ink-solid)] text-[var(--ink-solid-on)]"
                    : "border border-[#f2f5f9]/[0.12] text-[#8d99a6] hover:text-[#f2f5f9]",
                )}
              >
                {option || "all"}
              </button>
            ))}
          </div>
        </div>

        {note ? (
          <p className="flex items-center gap-1.5 rounded-md border border-[#0ecb81]/25 bg-[#0ecb81]/[0.06] px-3 py-2 text-[13px] text-[#2fbc92]">
            <Check className="h-3.5 w-3.5" /> {note}
          </p>
        ) : null}
        {error ? (
          <p className="rounded-md border border-[#f6465d]/25 bg-[#f6465d]/[0.05] px-3 py-2 text-[13px] text-[#f6465d]">{error}</p>
        ) : null}

        <Async query={users}>
          {(data) => (
            <div className="max-h-[560px] overflow-auto rounded-lg border border-[#f2f5f9]/[0.06]">
              <table className="w-full min-w-[820px] border-collapse text-left">
                <thead className="sticky top-0 z-10 bg-[#141a26]">
                  <tr className="border-b border-[#f2f5f9]/[0.09]">
                    {["Trader", "Plan", "Expires", "Today", "Role", "Joined"].map((head) => (
                      <th
                        key={head}
                        className={cn(
                          "px-2.5 py-2 font-mono text-[10px] tracking-[0.16em] text-[#8d99a6] uppercase",
                          head === "Joined" && "text-right",
                        )}
                      >
                        {head}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.users.map((row) => {
                    const tone = PLAN_TONE[row.plan] ?? PLAN_TONE.free;
                    const expiry = expiryLabel(row.plan_expires_at, row.plan_expired);
                    const paidPlan = row.plan !== "free";
                    const isEditing = editing === row.id;
                    return (
                      <tr
                        key={row.id}
                        className={cn(
                          "border-b border-[#f2f5f9]/[0.05] align-middle transition-colors last:border-0",
                          isEditing ? "bg-[#f0b90b]/[0.04]" : "hover:bg-[#f2f5f9]/[0.02]",
                        )}
                      >
                        <td className="px-2.5 py-2.5">
                          <span className="block text-[13px] font-medium text-[#f2f5f9]">{row.name}</span>
                          <span className="block font-mono text-[12px] text-[#8d99a6]">{row.email}</span>
                          {!row.email_verified && (
                            <button
                              type="button"
                              title="Confirm this trader's e-mail out of band (F-09)"
                              onClick={() => void patch(row.id, { email_verified: true }, "Email verified", row.email)}
                              className="mt-0.5 rounded-full border border-[#f0b90b]/35 px-2 py-[1px] font-mono text-[10px] tracking-[0.08em] text-[#fbd34d] uppercase transition-colors hover:border-[#f0b90b]/70"
                            >
                              unverified · verify
                            </button>
                          )}
                        </td>
                        <td className="px-2.5 py-2.5">
                          <select
                            value={PLANS.includes(row.plan as (typeof PLANS)[number]) ? row.plan : "free"}
                            onChange={(event) =>
                              void patch(row.id, { plan: event.target.value }, `Plan → ${event.target.value}`, row.email)
                            }
                            className="rounded-full border px-2.5 py-1 font-mono text-[12px] uppercase outline-none"
                            style={{ color: tone.color, borderColor: tone.border, background: tone.color + "14" }}
                          >
                            {PLANS.map((option) => (
                              <option key={option} value={option} className="bg-[#141a26]">
                                {option}
                              </option>
                            ))}
                          </select>
                        </td>
                        <td className="px-2.5 py-2.5">
                          {!paidPlan ? (
                            <span className="font-mono text-[12px] text-[#667484]">—</span>
                          ) : isEditing ? (
                            /* the editor replaces the chip in the one row being edited */
                            <div className="flex items-center gap-1.5">
                              <input
                                type="date"
                                autoFocus
                                value={draft}
                                onChange={(event) => setDraft(event.target.value)}
                                onKeyDown={(event) => {
                                  if (event.key === "Escape") closeEdit();
                                }}
                                className="rounded-md border border-[#f0b90b]/40 bg-[#141a26] px-1.5 py-1 font-mono text-[11px] text-[#c2c9d2] outline-none [color-scheme:dark]"
                              />
                              <button
                                type="button"
                                title="Save this expiry"
                                onClick={() => {
                                  if (draft) {
                                    void patch(
                                      row.id,
                                      { plan_expires_at: new Date(`${draft}T23:59:59`).getTime() },
                                      "Expiry set",
                                      row.email,
                                    );
                                  }
                                  closeEdit();
                                }}
                                className="grid h-6 w-6 place-items-center rounded-md border border-[#0ecb81]/30 text-[#2fbc92] hover:bg-[#0ecb81]/10"
                              >
                                <Check className="h-3 w-3" />
                              </button>
                              {row.plan_expires_at ? (
                                <button
                                  type="button"
                                  title="Remove the expiry — the plan never ends"
                                  onClick={() => {
                                    void patch(row.id, { plan_expires_at: null }, "Expiry cleared", row.email);
                                    closeEdit();
                                  }}
                                  className="grid h-6 w-6 place-items-center rounded-md border border-[#f2f5f9]/[0.12] text-[#8d99a6] hover:text-[#f2f5f9]"
                                >
                                  <X className="h-3 w-3" />
                                </button>
                              ) : null}
                              <button
                                type="button"
                                title="Cancel"
                                onClick={closeEdit}
                                className="grid h-6 w-6 place-items-center rounded-md text-[#8d99a6] hover:text-[#f2f5f9]"
                              >
                                <X className="h-3 w-3 rotate-45" />
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => startEdit(row.id, row.plan_expires_at)}
                              title="Click to set or change the expiry date"
                              className="inline-flex items-center gap-1.5 rounded-full border px-2 py-[3px] font-mono text-[11px] tabular-nums transition-colors hover:border-[#f0b90b]/50"
                              style={{ color: expiry.color, borderColor: expiry.color + "44" }}
                            >
                              <CalendarClock className="h-3 w-3" />
                              {expiry.text}
                            </button>
                          )}
                        </td>
                        <td className="px-2.5 py-2.5 font-mono text-[12px] tabular-nums text-[#c3cabf]">
                          <span
                            title={`${row.usage.signals}/${row.usage.signals_limit} signals · ${row.usage.analyzer}/${row.usage.analyzer_limit} analyzer`}
                          >
                            {row.usage.signals}
                            <span className="text-[#a6ad9f]">/{row.usage.signals_limit >= 9999 ? "∞" : row.usage.signals_limit}</span>
                            <span className="mx-1.5 text-[#667484]">·</span>
                            {row.usage.analyzer}
                            <span className="text-[#a6ad9f]">/{row.usage.analyzer_limit >= 999 ? "∞" : row.usage.analyzer_limit}</span>
                          </span>
                        </td>
                        <td className="px-2.5 py-2.5">
                          <button
                            type="button"
                            onClick={() => void patch(row.id, { is_admin: !row.is_admin }, row.is_admin ? "Role → trader" : "Role → staff", row.email)}
                            className={cn(
                              "rounded-full px-2.5 py-[3px] font-mono text-[11px] tracking-[0.1em] uppercase transition-colors",
                              row.is_admin
                                ? "bg-[#f0b90b]/15 text-[#fbd34d]"
                                : "border border-[#f2f5f9]/[0.12] text-[#8d99a6] hover:text-[#f2f5f9]",
                            )}
                          >
                            {row.is_admin ? "staff" : "trader"}
                          </button>
                        </td>
                        <td className="px-2.5 py-2.5 text-right font-mono text-[12px] tabular-nums text-[#a6ad9f]">
                          {new Date(row.created_at).toLocaleDateString("en-GB", { day: "2-digit", month: "short", year: "2-digit" })}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>

              <div className="flex items-center justify-between border-t border-[#f2f5f9]/[0.06] px-3 py-2.5 font-mono text-[12px] text-[#8d99a6]">
                <span>
                  {data.total} traders · page {Math.floor(data.offset / limit) + 1}
                </span>
                <div className="flex gap-1.5">
                  <button
                    type="button"
                    onClick={() => setPage((value) => Math.max(0, value - 1))}
                    disabled={page === 0}
                    className="rounded-md border border-[#f2f5f9]/[0.12] px-2 py-1 disabled:opacity-40"
                  >
                    Prev
                  </button>
                  <button
                    type="button"
                    onClick={() => setPage((value) => value + 1)}
                    disabled={(page + 1) * limit >= data.total}
                    className="rounded-md border border-[#f2f5f9]/[0.12] px-2 py-1 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            </div>
          )}
        </Async>
      </Panel>

      {/* ── security events: logins, failures, password/2FA, plan edits ── */}
      <Panel className="space-y-3">
        <SectionTitle right={<ShieldCheck className="h-3.5 w-3.5 text-[#f5c542]" />}>Security events</SectionTitle>
        <p className="text-[13px] leading-relaxed text-[#8d99a6]">
          Logins, failed attempts, e-mail verification, password and 2FA changes, and staff plan edits — newest first,
          Cambodia time (GMT+7).
        </p>
        <Async query={audit}>
          {(data) => (
            <div className="max-h-[320px] overflow-auto rounded-lg border border-[#f2f5f9]/[0.06]">
              <table className="w-full min-w-[640px] border-collapse text-left">
                <thead className="sticky top-0 z-10 bg-[#141a26]">
                  <tr className="border-b border-[#f2f5f9]/[0.09]">
                    {["When (GMT+7)", "Event", "Account", "Detail"].map((head) => (
                      <th
                        key={head}
                        className="px-2.5 py-2 font-mono text-[10px] tracking-[0.16em] text-[#8d99a6] uppercase"
                      >
                        {head}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.events.length === 0 ? (
                    <tr>
                      <td colSpan={4} className="px-3 py-4 text-[13px] text-[#8d99a6]">
                        No events yet.
                      </td>
                    </tr>
                  ) : (
                    data.events.map((event) => (
                      <tr key={event.id} className="border-b border-[#f2f5f9]/[0.05] last:border-0">
                        <td className="px-2.5 py-1.5 font-mono text-[11px] tabular-nums text-[#a6ad9f]">
                          {new Date(event.created_at).toLocaleString("en-GB", {
                            timeZone: "Asia/Bangkok",
                            day: "2-digit",
                            month: "short",
                            hour: "2-digit",
                            minute: "2-digit",
                            second: "2-digit",
                            hour12: false,
                          })}
                        </td>
                        <td className="px-2.5 py-1.5 font-mono text-[12px] text-[#f2f5f9]">{event.action}</td>
                        <td className="px-2.5 py-1.5 font-mono text-[11px] text-[#8d99a6]">{event.user_id ?? "—"}</td>
                        <td
                          className="max-w-[280px] truncate px-2.5 py-1.5 font-mono text-[11px] text-[#8d99a6]"
                          title={event.detail ?? ""}
                        >
                          {event.detail ?? "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          )}
        </Async>
      </Panel>

      {/* ── the catalogue, from the same numbers the desk enforces ── */}
      <Async query={overview}>
        {(data) => (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {data.plans.map((plan) => {
              const tone = PLAN_TONE[plan.id] ?? PLAN_TONE.free;
              const limits = data.limits[plan.id];
              return (
                <div
                  key={plan.id}
                  className="rounded-xl border bg-[#10151c] p-3.5"
                  style={{ borderColor: tone.border, borderTopColor: tone.color, borderTopWidth: 2 }}
                >
                  <div className="flex items-center justify-between">
                    <p className="font-mono text-[12px] font-semibold tracking-[0.14em] uppercase" style={{ color: tone.color }}>
                      {plan.name}
                    </p>
                    <span className="font-mono text-[13px] tabular-nums text-[#d5dbd1]">${plan.price}</span>
                  </div>
                  <p className="mt-2 font-mono text-[11px] leading-relaxed text-[#8d99a6]">
                    {limits.signals_per_day >= 9999 ? "unlimited" : limits.signals_per_day} signals/day ·{" "}
                    {limits.analyzer_per_day} analyzer/day
                  </p>
                  <p className="mt-1.5 font-mono text-[11px] text-[#667484]">
                    {data.by_plan[plan.id] ?? 0} traders on this plan
                  </p>
                </div>
              );
            })}
          </div>
        )}
      </Async>

      <p className="text-[13px] leading-relaxed text-[#667484]">
        "Active today" = an account that spent a signal, credit or analyzer read today. "Expiring" = granted plans ending
        within seven days; the quota layer stops honouring them at the date itself and the hourly sweep only performs the
        visible downgrade. The expiry column is for <span className="text-[#aab5c4]">staff-granted</span> plans — paid
        orders carry their own billing dates.
      </p>
    </div>
  );
}
