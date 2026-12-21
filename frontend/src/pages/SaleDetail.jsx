import { useEffect, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";
import { api, date, money, openPdf, pct } from "../api";
import { useAuth } from "../auth";
import Modal from "../components/Modal";
import Notice from "../components/Notice";
import { CHANNELS, STATUS } from "./Sales";

export default function SaleDetail() {
  const { id } = useParams();
  const { state } = useLocation();
  const { hasRole } = useAuth();
  const finance = hasRole("manager");
  const [s, setS] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState(state?.created ? { type: "ok", text: "Vente enregistrée, stock mis à jour." } : null);
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");

  useEffect(() => { api(`/sales/${id}`).then(setS).catch((e) => setError(e.message)); }, [id]);

  const pdf = (lang) => openPdf(`/sales/${id}/invoice.pdf?lang=${lang}`).catch((e) => setNotice({ type: "err", text: e.message }));

  const cancel = async (e) => {
    e.preventDefault();
    try {
      setS(await api(`/sales/${id}/cancel`, { method: "POST", body: { reason } }));
      setCancelling(false);
      setNotice({ type: "ok", text: "Vente annulée : les articles sont revenus en stock." });
    } catch (err) {
      setNotice({ type: "err", text: err.message });
      setCancelling(false);
    }
  };

  if (error) return <div className="form-error">{error}</div>;
  if (!s) return <div className="loading">Chargement…</div>;

  return (
    <div>
      <Link to="/ventes" className="back">← Ventes</Link>
      <div className="page-head">
        <div>
          <h1 className="page-title">{s.number} <span className={`status ${s.status}`}>{STATUS[s.status]}</span></h1>
          <p className="muted">
            {date(s.created_at)} · {CHANNELS[s.channel]}{s.external_ref && ` · ${s.external_ref}`}
            {s.seller_name ? ` · par ${s.seller_name}` : s.channel === "kamershoes" ? " · reçue automatiquement du site" : ""}
          </p>
        </div>
        <div className="actions">
          {finance && s.status === "confirmed" && <button className="btn-light danger" onClick={() => setCancelling(true)}>Annuler la vente</button>}
          <button className="btn-light" onClick={() => pdf("en")}>Invoice (EN)</button>
          <button className="btn-gold" onClick={() => pdf("fr")}>Facture PDF</button>
        </div>
      </div>

      <Notice notice={notice} onDone={() => setNotice(null)} />

      <div className="pos-layout">
        <div className="card no-pad">
          <table className="table">
            <thead>
              <tr><th>Article</th><th>Taille</th><th className="r">Qté</th><th className="r">Prix unit.</th><th className="r">Montant</th>
                {finance && <th className="r">Bénéfice</th>}</tr>
            </thead>
            <tbody>
              {s.items.map((it) => (
                <tr key={it.sku}>
                  <td><strong>{it.product_name}</strong><span className="sub">{it.sku}</span></td>
                  <td>{it.size_eu || "—"}</td>
                  <td className="r">{it.quantity}</td>
                  <td className="r">{money(it.unit_price)}</td>
                  <td className="r">{money(it.line_total)}</td>
                  {finance && <td className="r pos">{money(it.line_profit)}</td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <aside className="card summary">
          <h2>Client</h2>
          <p className="client">
            <strong>{s.customer_name || "Client non renseigné"}</strong>
            {s.customer_email && <span className="sub">{s.customer_email}</span>}
            <span className="sub">{s.province ? `Province : ${s.province}` : "Vente hors Canada"}</span>
          </p>
          <div className="totals">
            <div><span>Sous-total</span><span>{money(s.subtotal)}</span></div>
            {Number(s.gst) > 0 && <div><span>TPS</span><span>{money(s.gst)}</span></div>}
            {Number(s.pst) > 0 && <div><span>{s.province === "QC" ? "TVQ" : "TVP"}</span><span>{money(s.pst)}</span></div>}
            {Number(s.hst) > 0 && <div><span>TVH</span><span>{money(s.hst)}</span></div>}
            <div className="grand"><span>Total</span><span>{money(s.total)}</span></div>
          </div>
          {finance && (
            <div className="profit-box">
              <div><span>Coût des articles</span><span>{money(s.cost_total)}</span></div>
              <div><span>Bénéfice brut</span><strong>{money(s.gross_profit)}</strong></div>
              <div><span>Marge</span><span>{pct(s.margin_percent)}</span></div>
            </div>
          )}
        </aside>
      </div>

      {cancelling && (
        <Modal title={`Annuler ${s.number} ?`} onClose={() => setCancelling(false)}>
          <form className="form" onSubmit={cancel}>
            <p className="muted small no-margin">Les articles reviendront dans l'entrepôt d'origine. La facture sera marquée « ANNULÉE ». Cette action est définitive.</p>
            <label>Motif<input value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} required autoFocus placeholder="Le client a changé d'avis" /></label>
            <div className="form-actions">
              <button type="button" className="btn-light" onClick={() => setCancelling(false)}>Retour</button>
              <button className="btn-gold">Confirmer l'annulation</button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
