import { useEffect, useMemo, useState } from "react";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, money, number, pct } from "../api";
import { CHANNELS } from "./Sales";

// Périodes prêtes à l'emploi (dates locales)
function period(key) {
  const now = new Date();
  const start = (y, m, d = 1) => new Date(y, m, d, 0, 0, 0);
  switch (key) {
    case "month": return [start(now.getFullYear(), now.getMonth()), null];
    case "last_month": return [start(now.getFullYear(), now.getMonth() - 1), start(now.getFullYear(), now.getMonth())];
    case "quarter": return [start(now.getFullYear(), now.getMonth() - 2), null];
    case "year": return [start(now.getFullYear(), 0), null];
    default: return [null, null];
  }
}

const PERIODS = [
  ["month", "Ce mois-ci"], ["last_month", "Mois dernier"], ["quarter", "3 derniers mois"], ["year", "Cette année"], ["all", "Depuis le début"],
];

function downloadCsv(filename, rows) {
  // Point-virgule, marque BOM et virgule décimale : s'ouvre correctement dans Excel en français
  // Nombres avec une virgule décimale, comme l'attend Excel en français
  const cell = (v) => {
    const s = String(v ?? "");
    return /^-?\d+(\.\d+)?$/.test(s) ? s.replace(".", ",") : `"${s.replace(/"/g, '""')}"`;
  };
  const csv = "\ufeff" + rows.map((r) => r.map(cell).join(";")).join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  a.download = filename;
  a.click();
}

export default function Reports() {
  const [key, setKey] = useState("month");
  const [r, setR] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const [from, to] = period(key);
    const params = new URLSearchParams();
    if (from) params.set("date_from", from.toISOString());
    if (to) params.set("date_to", to.toISOString());
    setR(null);
    api(`/reports/profit?${params}`).then(setR).catch((e) => setError(e.message));
  }, [key]);

  const channels = useMemo(() => r ? Object.entries(r.by_channel).map(([k, v]) => ({ name: CHANNELS[k] || k, value: Number(v) })) : [], [r]);
  const label = PERIODS.find(([k]) => k === key)[1];

  const exportCsv = () => downloadCsv(`rapport-stockmaster-${key}.csv`, [
    ["Rapport StockMaster", label],
    [],
    ["Nombre de ventes", r.sales_count],
    ["Chiffre d'affaires HT", r.revenue],
    ["Coût des marchandises vendues", r.cost],
    ["Bénéfice brut", r.gross_profit],
    ["Marge (%)", r.margin_percent],
    ["Taxes perçues (à reverser)", r.taxes_collected],
    [],
    ["Produit", "Quantité", "Chiffre d'affaires HT", "Bénéfice"],
    ...r.top_products.map((p) => [p.product_name, p.quantity, p.revenue, p.profit]),
  ]);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">Rapports</h1>
          <p className="muted">Ventes confirmées seulement. Les taxes sont à part : elles appartiennent à l'État.</p>
        </div>
        {r && <button className="btn-light" onClick={exportCsv}>Exporter pour Excel</button>}
      </div>

      <div className="chips periods">
        {PERIODS.map(([k, l]) => <button key={k} className={`chip ${key === k ? "on" : ""}`} onClick={() => setKey(k)}>{l}</button>)}
      </div>

      {error && <div className="form-error">{error}</div>}
      {!r ? <div className="loading">Calcul en cours…</div> : (
        <>
          <section className="kpis">
            <div className="card kpi-simple dark"><span>Chiffre d'affaires HT</span><strong>{money(r.revenue)}</strong><small>{number(r.sales_count)} vente(s)</small></div>
            <div className="card kpi-simple"><span>Coût des marchandises</span><strong>{money(r.cost)}</strong></div>
            <div className="card kpi-simple"><span>Bénéfice brut</span><strong className="pos">{money(r.gross_profit)}</strong><small>Marge {pct(r.margin_percent)}</small></div>
            <div className="card kpi-simple"><span>Taxes perçues</span><strong>{money(r.taxes_collected)}</strong><small>À reverser à l'ARC et aux provinces</small></div>
          </section>

          <section className="grid-2">
            <div className="card no-pad">
              <div className="card-head padded"><h2>Rentabilité par produit</h2></div>
              {r.top_products.length === 0 ? <p className="muted small padded-text">Aucune vente sur cette période.</p> : (
                <table className="table">
                  <thead><tr><th>Produit</th><th className="r">Vendus</th><th className="r">CA HT</th><th className="r">Bénéfice</th><th className="r">Marge</th></tr></thead>
                  <tbody>
                    {r.top_products.map((p) => (
                      <tr key={p.product_name}>
                        <td><strong>{p.product_name}</strong></td>
                        <td className="r">{p.quantity}</td>
                        <td className="r">{money(p.revenue)}</td>
                        <td className="r pos">{money(p.profit)}</td>
                        <td className="r">{pct((Number(p.profit) / Number(p.revenue)) * 100)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            <div className="card">
              <div className="card-head"><h2>Ventes par canal (HT)</h2></div>
              {channels.length === 0 ? <p className="muted small">Aucune vente.</p> : (
                <ResponsiveContainer width="100%" height={220}>
                  <BarChart data={channels} layout="vertical" margin={{ left: 10, right: 20 }}>
                    <XAxis type="number" hide />
                    <YAxis type="category" dataKey="name" width={130} tick={{ fontSize: 12, fill: "#5f584b" }} axisLine={false} tickLine={false} />
                    <Tooltip formatter={(v) => money(v)} cursor={{ fill: "#f8f4ea" }} />
                    <Bar dataKey="value" fill="#c49a3e" radius={[0, 6, 6, 0]} barSize={26} />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
