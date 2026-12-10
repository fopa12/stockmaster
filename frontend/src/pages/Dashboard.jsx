import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, date, money, number } from "../api";
import { useAuth } from "../auth";
import Icon from "../components/Icon";

const CHANNEL = { store: "Boutique", kamershoes: "Kamershoes en ligne" };

function Kpi({ icon, label, value, hint, tone }) {
  return (
    <div className={`card kpi ${tone || ""}`}>
      <div className="kpi-icon"><Icon name={icon} size={20} /></div>
      <div>
        <span className="kpi-label">{label}</span>
        <strong className="kpi-value">{value}</strong>
        {hint && <span className="kpi-hint">{hint}</span>}
      </div>
    </div>
  );
}

export default function Dashboard() {
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/dashboard").then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="card form-error">{error}</div>;
  if (!data) return <div className="loading">Chargement du tableau de bord…</div>;

  const month = new Date().toLocaleDateString("fr-CA", { month: "long" });
  const chart = data.revenue_30_days.map((d) => ({
    label: new Date(d.day + "T12:00").toLocaleDateString("fr-CA", { day: "numeric", month: "short" }),
    revenue: Number(d.revenue),
  }));
  const totalUnits = data.by_warehouse.reduce((s, w) => s + w.units, 0) || 1;

  return (
    <div className="dashboard">
      <div className="page-head">
        <div>
          <h1 className="page-title">Bonjour {user.full_name.split(" ")[0]}</h1>
          <p className="muted">Voici l'état de Kamershoes aujourd'hui.</p>
        </div>
      </div>

      <section className="kpis">
        <Kpi icon="dollar" label={`Ventes de ${month}`} value={money(data.month_revenue)}
             hint={`${data.month_sales_count} vente(s), hors taxes`} tone="gold" />
        {data.can_see_finance && (
          <Kpi icon="trend" label={`Bénéfice de ${month}`} value={money(data.month_profit)}
               hint={Number(data.month_revenue) > 0
                 ? `Marge ${Math.round((Number(data.month_profit) / Number(data.month_revenue)) * 100)} %` : "—"} />
        )}
        <Kpi icon="box" label="Paires et articles en stock" value={number(data.stock_units)}
             hint={`Valeur de vente ${money(data.stock_value_sale)}`} />
        <Kpi icon="alert" label="Alertes de stock" value={data.low_stock_count}
             hint="Pointures au seuil ou en rupture" tone={data.low_stock_count ? "warn" : ""} />
      </section>

      <section className="grid-2">
        <div className="card">
          <div className="card-head">
            <h2>Chiffre d'affaires · 30 derniers jours</h2>
          </div>
          <div className="chart">
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={chart} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
                <defs>
                  <linearGradient id="gold" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#c49a3e" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#c49a3e" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="#eee8dc" vertical={false} />
                <XAxis dataKey="label" tick={{ fontSize: 11, fill: "#8a8172" }} tickLine={false} axisLine={false} interval={4} />
                <YAxis tick={{ fontSize: 11, fill: "#8a8172" }} tickLine={false} axisLine={false} width={56}
                       tickFormatter={(v) => `${v} $`} />
                <Tooltip formatter={(v) => [money(v), "Ventes HT"]} />
                <Area type="monotone" dataKey="revenue" stroke="#b08a3a" strokeWidth={2} fill="url(#gold)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="card">
          <div className="card-head"><h2>Stock par entrepôt</h2></div>
          <ul className="warehouses">
            {data.by_warehouse.map((w) => (
              <li key={w.code}>
                <div className="wh-line">
                  <span><strong>{w.code}</strong> {w.name}</span>
                  <strong>{number(w.units)}</strong>
                </div>
                <div className="bar"><div style={{ width: `${(w.units / totalUnits) * 100}%` }} /></div>
              </li>
            ))}
          </ul>
          {data.can_see_finance && (
            <p className="muted small">Valeur au coût de revient : <strong>{money(data.stock_value_cost)}</strong></p>
          )}

          <div className="card-head spaced"><h2>Meilleures ventes · 30 jours</h2></div>
          {data.top_products.length ? (
            <ol className="top">
              {data.top_products.map((p) => (
                <li key={p.name}><span>{p.name}</span><strong>{p.quantity}</strong></li>
              ))}
            </ol>
          ) : <p className="muted small">Pas encore de vente.</p>}
        </div>
      </section>

      <section className="grid-2">
        <div className="card">
          <div className="card-head">
            <h2>Dernières ventes</h2>
            <Link to="/ventes" className="link">Tout voir</Link>
          </div>
          {data.recent_sales.length ? (
            <table className="table">
              <thead><tr><th>N°</th><th>Client</th><th>Canal</th><th className="r">Total</th></tr></thead>
              <tbody>
                {data.recent_sales.map((s) => (
                  <tr key={s.id}>
                    <td><strong>{s.number}</strong><span className="sub">{date(s.created_at)}</span></td>
                    <td>{s.customer_name || "—"}</td>
                    <td><span className={`pill ${s.channel}`}>{CHANNEL[s.channel]}</span></td>
                    <td className="r">{money(s.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <p className="muted small">Aucune vente pour le moment.</p>}
        </div>

        <div className="card">
          <div className="card-head">
            <h2>Alertes de stock</h2>
            <Link to="/stock" className="link">Gérer</Link>
          </div>
          {data.low_stock.length ? (
            <ul className="alerts">
              {data.low_stock.map((a) => (
                <li key={a.sku + a.warehouse_code}>
                  <div>
                    <strong>{a.name}</strong>
                    <span className="sub">{a.sku} · {a.warehouse_code}</span>
                  </div>
                  <span className={`stock-badge ${a.available === 0 ? "out" : "low"}`}>
                    {a.available === 0 ? "Rupture" : `${a.available} restant(s)`}
                  </span>
                </li>
              ))}
            </ul>
          ) : <p className="muted small">Tout est bien approvisionné.</p>}
        </div>
      </section>
    </div>
  );
}
