import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, date, money } from "../api";
import { useAuth } from "../auth";

export const CHANNELS = { store: "Boutique", kamershoes: "Kamershoes en ligne" };
export const STATUS = { confirmed: "Confirmée", cancelled: "Annulée", refunded: "Remboursée" };

export default function Sales() {
  const { hasRole } = useAuth();
  const canSell = hasRole("seller", "manager");
  const finance = hasRole("manager");
  const navigate = useNavigate();
  const [rows, setRows] = useState(null);
  const [q, setQ] = useState("");
  const [channel, setChannel] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const t = setTimeout(() => {
      const params = new URLSearchParams({ limit: 200 });
      if (q) params.set("q", q);
      if (channel) params.set("channel", channel);
      if (status) params.set("status", status);
      api(`/sales?${params}`).then(setRows).catch((e) => setError(e.message));
    }, 250);
    return () => clearTimeout(t);
  }, [q, channel, status]);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">Ventes</h1>
          <p className="muted">{rows ? `${rows.length} vente(s)` : "…"}</p>
        </div>
        {canSell && <Link to="/ventes/nouvelle" className="btn-gold as-link">+ Nouvelle vente</Link>}
      </div>

      <div className="toolbar">
        <input className="search" placeholder="N° de vente, commande ATK… ou nom du client" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={channel} onChange={(e) => setChannel(e.target.value)}>
          <option value="">Tous les canaux</option>
          {Object.entries(CHANNELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Tous les statuts</option>
          {Object.entries(STATUS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>
      </div>

      {error && <div className="form-error">{error}</div>}
      {!rows ? <div className="loading">Chargement…</div> : rows.length === 0 ? (
        <div className="card empty">Aucune vente.</div>
      ) : (
        <div className="card no-pad">
          <table className="table clickable">
            <thead>
              <tr><th>N°</th><th>Date</th><th>Client</th><th>Canal</th><th>Province</th><th>Statut</th>
                <th className="r">Total TTC</th>{finance && <th className="r">Bénéfice</th>}</tr>
            </thead>
            <tbody>
              {rows.map((s) => (
                <tr key={s.id} onClick={() => navigate(`/ventes/${s.id}`)} className={s.status !== "confirmed" ? "dim" : ""}>
                  <td><strong>{s.number}</strong></td>
                  <td className="nowrap">{date(s.created_at)}</td>
                  <td>{s.customer_name || "—"}</td>
                  <td><span className={`pill ${s.channel}`}>{CHANNELS[s.channel]}</span></td>
                  <td>{s.province || "Export"}</td>
                  <td><span className={`status ${s.status}`}>{STATUS[s.status]}</span></td>
                  <td className="r">{money(s.total)}</td>
                  {finance && <td className="r">{s.status === "confirmed" ? money(s.gross_profit) : "—"}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
