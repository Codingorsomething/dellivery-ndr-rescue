"use client";

import { useEffect, useState } from "react";

type Costs = {
  cost_per_rescued_inr: number | null;
  total_cost_inr: number;
  llm_calls: number;
  cost_inr: { llm: number; messaging: number; human_handoff: number };
  assumptions: Record<string, number>;
};
type Settings = { tone: string; allowed_actions: string[]; languages: string[] };
type Brands = { default: Settings; brands: Record<string, Partial<Settings>> };

export default function CostPanel({ apiUrl, apiKey, refresh }: {
  apiUrl: string; apiKey: string; refresh: unknown;
}) {
  const [costs, setCosts] = useState<Costs | null>(null);
  const [brands, setBrands] = useState<Brands | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    async function get(path: string) {
      const r = await fetch(`${apiUrl}${path}`, { headers: { "X-Ops-Key": apiKey } });
      if (!r.ok) throw new Error();
      return r.json();
    }
    Promise.all([get("/api/ops/costs"), get("/api/ops/brands")])
      .then(([c, b]) => { setCosts(c); setBrands(b); setError(""); })
      .catch(() => setError("Could not load cost and brand data."));
    // Reload only when the dashboard is refreshed, not on every key press.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refresh]);

  if (error) return <p className="text-sm text-red-600">{error}</p>;
  if (!costs || !brands) return null;

  const per = costs.cost_per_rescued_inr;
  const rows: [string, Partial<Settings>][] = [
    ["Default (all brands)", brands.default], ...Object.entries(brands.brands),
  ];

  return (
    <>
      <section className="rounded-2xl border bg-white p-6 shadow-sm">
        <h2 className="text-lg font-bold">Cost per rescued shipment (estimate)</h2>
        <p className="mt-2 text-4xl font-bold">{per === null ? "—" : `₹${per.toFixed(2)}`}</p>
        {per !== null && (
          <p className={`mt-1 text-sm font-semibold ${per <= 10 ? "text-emerald-600" : "text-red-600"}`}>
            {per <= 10 ? "Within the ₹10 target" : "Above the ₹10 target"}
          </p>
        )}
        <p className="mt-3 text-sm text-slate-600">
          LLM ₹{costs.cost_inr.llm} ({costs.llm_calls} calls) · Messaging ₹{costs.cost_inr.messaging} ·
          Human handoffs ₹{costs.cost_inr.human_handoff} · Total ₹{costs.total_cost_inr}
        </p>
        <p className="mt-1 text-xs text-slate-500">
          Assumes ₹{costs.assumptions.MESSAGE_INR} per message and ₹{costs.assumptions.HANDOFF_INR} per handoff.
        </p>
      </section>

      <section className="overflow-x-auto rounded-2xl border bg-white p-6 shadow-sm">
        <h2 className="text-lg font-bold">Brand configuration</h2>
        <table className="mt-3 w-full text-left text-sm">
          <thead className="text-slate-500">
            <tr><th className="py-2">Brand</th><th>Tone</th><th>Allowed actions</th><th>Languages</th></tr>
          </thead>
          <tbody>
            {rows.map(([name, o]) => {
              const s = { ...brands.default, ...o };
              return (
                <tr key={name} className="border-t">
                  <td className="py-2 font-medium">{name}</td><td>{s.tone}</td>
                  <td>{s.allowed_actions.join(", ")}</td><td>{s.languages.join(", ")}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </section>
    </>
  );
}
