
"use client";

import { useCallback, useState } from "react";
import CostPanel from "./CostPanel";
import CallPanel from "./CallPanel";

const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Metrics = {
  total_conversations: number;
  open_cases: number;
  unresolved_cases: number;
  human_handoffs: number;
  rescued_shipments: number;
  confirmed_rto: number;
};

type Conversation = {
  id: string;
  awb: string;
  brand: string;
  language: string;
  state: string;
  outcome: string | null;
  human_takeover: boolean;
  pending_action: string | null;
  started_at: string;
  resolved_at: string | null;
};

export default function OpsDashboard() {
  const [apiKey, setApiKey] = useState("");
  const [selected, setSelected] = useState<{ id: string; language: string | null } | null>(null);
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [takingOver, setTakingOver] = useState<string | null>(null);

  const loadDashboard = useCallback(async () => {
    if (!apiKey.trim()) {
      setError("Enter your Operations API key.");
      return;
    }

    setLoading(true);
    setError("");

    const headers = {
      "X-Ops-Key": apiKey,
      "Content-Type": "application/json",
    };

    try {
      const [m, c] = await Promise.all([
        fetch(`${API_URL}/api/ops/dashboard`, { headers }),
        fetch(`${API_URL}/api/ops/conversations`, { headers }),
      ]);

      if (!m.ok || !c.ok) {
        throw new Error(
          m.status === 401 || c.status === 401
            ? "Invalid Operations API key."
            : "Could not load dashboard data."
        );
      }

      setMetrics(await m.json());
      const data = await c.json();
      setConversations(data.conversations || []);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  }, [apiKey]);

  async function takeOver(id: string) {
    if (!window.confirm("Take over this conversation?")) return;

    setTakingOver(id);
    setError("");

    try {
      const response = await fetch(
        `${API_URL}/api/ops/conversations/${id}/takeover`,
        {
          method: "POST",
          headers: {
            "X-Ops-Key": apiKey,
            "Content-Type": "application/json",
          },
        }
      );

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Takeover failed.");
      }

      await loadDashboard();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Takeover failed.");
    } finally {
      setTakingOver(null);
    }
  }

  const cards = [
    ["Total conversations", metrics?.total_conversations ?? "—"],
    ["Open cases", metrics?.open_cases ?? "—"],
    ["Human handoffs", metrics?.human_handoffs ?? "—"],
    ["Rescued shipments", metrics?.rescued_shipments ?? "—"],
    ["Confirmed RTO", metrics?.confirmed_rto ?? "—"],
    ["Unresolved cases", metrics?.unresolved_cases ?? "—"],
  ];

  function statusClass(status: string) {
    if (status === "OPEN") return "bg-blue-100 text-blue-700";
    if (status === "HANDOFF") return "bg-amber-100 text-amber-700";
    if (status === "RESOLVED") return "bg-green-100 text-green-700";
    if (status === "OPTED_OUT") return "bg-gray-200 text-gray-700";
    return "bg-gray-100 text-gray-700";
  }

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900">
      <header className="bg-slate-950 px-6 py-7 text-white">
        <div className="mx-auto max-w-7xl">
          <p className="font-bold tracking-[0.25em] text-emerald-400">
            DELLIVERY
          </p>
          <h1 className="mt-2 text-3xl font-bold">Operations Console</h1>
          <p className="mt-1 text-sm text-slate-400">
            NDR Rescue · Delivery operations overview
          </p>
        </div>
      </header>

      <div className="mx-auto max-w-7xl space-y-8 px-6 py-8">
        <section className="rounded-2xl border bg-white p-6 shadow-sm">
          <h2 className="text-lg font-bold">Connect Operations API</h2>
          <p className="mt-1 text-sm text-slate-500">
            Enter your private Operations API key to load live data.
          </p>

          <div className="mt-4 flex flex-col gap-3 sm:flex-row">
            <input
              type="password"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder="Operations API key"
              className="flex-1 rounded-lg border px-4 py-3 outline-none focus:border-emerald-500"
            />
            <button
              onClick={loadDashboard}
              disabled={loading}
              className="rounded-lg bg-emerald-600 px-6 py-3 font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
            >
              {loading ? "Loading..." : "Load dashboard"}
            </button>
          </div>

          {error && (
            <p className="mt-3 text-sm text-red-600">{error}</p>
          )}
        </section>

        <section>
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h2 className="text-xl font-bold">Performance overview</h2>
              <p className="text-sm text-slate-500">
                Live metrics from the operations database
              </p>
            </div>
            <button
              onClick={loadDashboard}
              disabled={loading || !apiKey}
              className="rounded-lg border bg-white px-4 py-2 text-sm font-medium hover:bg-slate-100 disabled:opacity-50"
            >
              ↻ Refresh
            </button>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {cards.map(([label, value]) => (
              <div
                key={label}
                className="rounded-xl border bg-white p-5 shadow-sm"
              >
                <p className="text-sm text-slate-500">{label}</p>
                <p className="mt-3 text-3xl font-bold">{value}</p>
              </div>
            ))}
          </div>
        </section>

        {metrics && <CostPanel apiUrl={API_URL} apiKey={apiKey} refresh={metrics} />}

        {selected && (
          <CallPanel key={selected.id} apiUrl={API_URL} apiKey={apiKey} id={selected.id}
            language={selected.language} onClose={() => setSelected(null)} />
        )}

        <section className="overflow-hidden rounded-2xl border bg-white shadow-sm">
          <div className="border-b p-5">
            <h2 className="text-xl font-bold">Customer conversations</h2>
            <p className="mt-1 text-sm text-slate-500">
              Shipment status and operations handoff
            </p>
            <p className="mt-2 text-xs text-slate-400">
              {conversations.length} records loaded
            </p>
          </div>

          {conversations.length === 0 ? (
            <p className="p-10 text-center text-slate-500">
              Connect to the API to view conversations.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[900px] text-left text-sm">
                <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                  <tr>
                    <th className="px-5 py-4">Shipment</th>
                    <th className="px-5 py-4">Language</th>
                    <th className="px-5 py-4">Status</th>
                    <th className="px-5 py-4">Outcome</th>
                    <th className="px-5 py-4">Pending action</th>
                    <th className="px-5 py-4">Started</th>
                    <th className="px-5 py-4">Operations</th>
                  </tr>
                </thead>

                <tbody className="divide-y">
                  {conversations.map((c) => (
                    <tr key={c.id} className="hover:bg-slate-50">
                      <td className="px-5 py-4">
                        <p className="font-semibold">{c.brand}</p>
                        <p className="text-xs text-slate-500">{c.awb}</p>
                      </td>
                      <td className="px-5 py-4 uppercase">{c.language}</td>
                      <td className="px-5 py-4">
                        <span
                          className={`rounded-full px-3 py-1 text-xs font-semibold ${statusClass(c.state)}`}
                        >
                          {c.state}
                        </span>
                      </td>
                      <td className="px-5 py-4">{c.outcome || "—"}</td>
                      <td className="px-5 py-4">{c.pending_action || "—"}</td>
                      <td className="px-5 py-4 text-xs text-slate-500">
                        {new Date(c.started_at).toLocaleString("en-IN")}
                      </td>
                      <td className="px-5 py-4">
                        <button onClick={() => setSelected({ id: c.id, language: c.language })}
                          className="mr-3 text-sm font-semibold underline">
                          View / Call
                        </button>
                        {c.human_takeover ? (
                          <span className="font-semibold text-amber-700">
                            Human assigned
                          </span>
                        ) : c.state === "RESOLVED" ||
                          c.state === "OPTED_OUT" ? (
                          <span className="text-slate-400">Closed</span>
                        ) : (
                          <button
                            onClick={() => takeOver(c.id)}
                            disabled={takingOver === c.id}
                            className="rounded-lg bg-slate-900 px-3 py-2 text-xs font-semibold text-white hover:bg-slate-700 disabled:opacity-50"
                          >
                            {takingOver === c.id
                              ? "Taking over..."
                              : "Take over"}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        <footer className="pb-4 text-center text-xs text-slate-400">
          Dellivery NDR Rescue · Operations Console
        </footer>
      </div>
    </main>
  );
}
