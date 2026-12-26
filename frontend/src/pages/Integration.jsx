import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, date, money } from "../api";
import Notice from "../components/Notice";

const STATUS = {
  applied: { label: "Appliquée", tone: "confirmed" },
  needs_mapping: { label: "À associer", tone: "refunded" },
  failed: { label: "En échec", tone: "cancelled" },
  received: { label: "Reçue", tone: "refunded" },
};

function Flow() {
  const steps = [
    ["Client", "commande sur kamershoes"],
    ["Stripe", "paiement confirmé"],
    ["Message signé", "HMAC-SHA256, horodaté"],
    ["StockMaster", "vérifie, associe, enregistre"],
    ["Stock WPG", "retiré, vente facturée"],
  ];
  return (
    <div className="flow" aria-label="Parcours d'une commande">
      {steps.map(([t, s], i) => (
        <div key={t} className="flow-step">
          <div className="flow-box"><strong>{t}</strong><span>{s}</span></div>
          {i < steps.length - 1 && <span className="flow-arrow" aria-hidden="true">→</span>}
        </div>
      ))}
    </div>
  );
}

function ToFix({ event, mappedIds, skuOptions, onDone, notify }) {
  const missing = event.payload.lines.filter((l) => !l.sku && !mappedIds.has(String(l.external_variant_id)));
  const [choice, setChoice] = useState({});
  const [busy, setBusy] = useState(false);

  const fix = async () => {
    setBusy(true);
    try {
      for (const l of missing) {
        if (choice[l.external_variant_id]) {
          await api("/integrations/kamershoes/mappings", {
            method: "POST",
            body: { external_variant_id: String(l.external_variant_id), label: l.label, sku: choice[l.external_variant_id] },
          });
        }
      }
      const r = await api(`/integrations/kamershoes/events/${event.id}/retry`, { method: "POST" });
      notify(r.status === "applied"
        ? { type: "ok", text: `${event.external_ref} appliquée : ${r.message}` }
        : { type: "err", text: `${event.external_ref} : ${r.message}` });
      onDone();
    } catch (e) {
      notify({ type: "err", text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const ready = event.status === "failed" || missing.every((l) => choice[l.external_variant_id]);
  return (
    <div className="card fix-card">
      <div className="fix-head">
        <div>
          <strong>{event.external_ref}</strong> <span className={`status ${STATUS[event.status].tone}`}>{STATUS[event.status].label}</span>
          <span className="sub">{event.payload.customer_name || "Client"} · {date(event.created_at)}</span>
        </div>
      </div>
      <p className="muted small no-margin">{event.message}</p>
      {missing.map((l) => (
        <div key={l.external_variant_id} className="fix-line">
          <span>Article du site <strong>{l.label}</strong> <code>#{l.external_variant_id}</code> correspond à</span>
          <select value={choice[l.external_variant_id] || ""} onChange={(e) => setChoice({ ...choice, [l.external_variant_id]: e.target.value })}>
            <option value="">Choisir un SKU…</option>
            {skuOptions.map((o) => <option key={o.sku} value={o.sku}>{o.label}</option>)}
          </select>
        </div>
      ))}
      <div className="form-actions">
        <button className="btn-gold" disabled={!ready || busy} onClick={fix}>
          {busy ? "Traitement…" : missing.length ? "Associer et appliquer" : "Réessayer"}
        </button>
      </div>
    </div>
  );
}

export default function Integration() {
  const [st, setSt] = useState(null);
  const [events, setEvents] = useState([]);
  const [mappings, setMappings] = useState([]);
  const [products, setProducts] = useState([]);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);
  const [showMappings, setShowMappings] = useState(false);

  const load = useCallback(() => {
    api("/integrations/kamershoes/status").then(setSt);
    api("/integrations/kamershoes/events?limit=200").then(setEvents);
    api("/integrations/kamershoes/mappings").then(setMappings);
  }, []);
  useEffect(() => {
    load();
    api("/products?limit=200").then((d) => setProducts(d.items));
  }, [load]);

  const mappedIds = useMemo(() => new Set(mappings.map((m) => m.external_variant_id)), [mappings]);
  const skuOptions = useMemo(() => products.flatMap((p) => p.variants.map((v) => ({
    sku: v.sku, label: `${p.name}${v.size_eu ? " · " + v.size_eu : ""} (${v.sku})`,
  }))), [products]);
  const toFix = events.filter((e) => e.status !== "applied");

  const simulate = async () => {
    setBusy(true);
    try {
      const r = await api("/integrations/kamershoes/simulate", { method: "POST" });
      setNotice(r.status === "applied"
        ? { type: "ok", text: `Commande ${r.external_ref} reçue du site, signature vérifiée : ${r.message}. Le stock de Winnipeg a été mis à jour.` }
        : { type: "err", text: `${r.external_ref} : ${r.message}` });
      load();
    } catch (e) {
      setNotice({ type: "err", text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const syncStock = async () => {
    setBusy(true);
    try {
      const r = await api("/integrations/kamershoes/stock-sync", { method: "POST" });
      setNotice({ type: "ok", text: `Stock du site synchronisé : ${r.sent} article(s) envoyés depuis ${st.warehouse} (${r.detail}).` });
    } catch (e) {
      setNotice({ type: "err", text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const removeMapping = async (m) => {
    await api(`/integrations/kamershoes/mappings/${m.id}`, { method: "DELETE" });
    load();
  };

  if (!st) return <div className="loading">Chargement…</div>;

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">Intégration Kamershoes</h1>
          <p className="muted">Chaque commande payée sur la boutique en ligne arrive ici et retire le stock de {st.warehouse}.
            {st.stock_sync && <> Dans l'autre sens, chaque changement du stock de {st.warehouse} est renvoyé automatiquement au site.</>}</p>
        </div>
        <div className="head-actions">
          {st.stock_sync && (
            <button className="btn-light" disabled={busy} onClick={syncStock}>
              {busy ? "Envoi…" : "↻ Synchroniser le stock du site"}
            </button>
          )}
          {st.demo && (
            <button className="btn-gold" disabled={busy} onClick={simulate}>
              {busy ? "Envoi…" : "⚡ Simuler une commande Kamershoes"}
            </button>
          )}
        </div>
      </div>

      <Notice notice={notice} onDone={() => setNotice(null)} />
      <Flow />

      <section className="kpis">
        <div className="card kpi-simple dark">
          <span>Connexion</span>
          <strong>{st.configured ? "Active" : st.demo ? "Démo" : "Non configurée"}</strong>
          <small>{st.configured ? "Secret partagé en place" : st.demo ? "Commandes simulées" : "Ajoute KAMERSHOES_WEBHOOK_SECRET"}</small>
        </div>
        <div className="card kpi-simple"><span>Commandes appliquées</span><strong className="pos">{st.counts.applied}</strong></div>
        <div className="card kpi-simple"><span>À associer</span><strong>{st.counts.needs_mapping}</strong></div>
        <div className="card kpi-simple"><span>En échec</span><strong className={st.counts.failed ? "neg" : ""}>{st.counts.failed}</strong>
          <small>{st.last_event_at ? `Dernière : ${date(st.last_event_at)}` : "Aucune commande reçue"}</small></div>
      </section>

      {toFix.length > 0 && (
        <section className="to-fix">
          <h2 className="section-title">À traiter</h2>
          {toFix.map((e) => (
            <ToFix key={e.id} event={e} mappedIds={mappedIds} skuOptions={skuOptions} onDone={load} notify={setNotice} />
          ))}
        </section>
      )}

      <div className="card no-pad">
        <div className="card-head padded"><h2>Commandes reçues du site</h2></div>
        {events.length === 0 ? <p className="muted small padded-text">Aucune commande reçue pour le moment.</p> : (
          <table className="table">
            <thead><tr><th>Commande</th><th>Client</th><th>Articles</th><th className="r">Montant HT</th><th>Statut</th><th>Vente</th></tr></thead>
            <tbody>
              {events.map((e) => (
                <tr key={e.id}>
                  <td><strong>{e.external_ref}</strong><span className="sub">{date(e.created_at)}</span></td>
                  <td>{e.payload.customer_name || "—"}<span className="sub">{e.payload.province || "Export"}</span></td>
                  <td className="small">{e.payload.lines.map((l) => `${l.quantity} × ${l.label}`).join(", ")}</td>
                  <td className="r">{money(e.payload.lines.reduce((s, l) => s + Number(l.unit_price) * l.quantity, 0))}</td>
                  <td><span className={`status ${STATUS[e.status]?.tone}`}>{STATUS[e.status]?.label || e.status}</span>
                    {e.attempts > 1 && <span className="sub">{e.attempts} tentatives</span>}</td>
                  <td>{e.sale_id ? <Link className="link" to={`/ventes/${e.sale_id}`}>{e.sale_number}</Link> : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card no-pad mt">
        <div className="card-head padded">
          <h2>Correspondance des articles ({mappings.length})</h2>
          <button className="link as-button" onClick={() => setShowMappings(!showMappings)}>{showMappings ? "Masquer" : "Afficher"}</button>
        </div>
        {showMappings && (
          <table className="table">
            <thead><tr><th>Article sur le site</th><th>N° du site</th><th>SKU StockMaster</th><th /></tr></thead>
            <tbody>
              {mappings.map((m) => (
                <tr key={m.id}>
                  <td>{m.label}</td><td><code>#{m.external_variant_id}</code></td>
                  <td><code>{m.sku}</code><span className="sub">{m.product_name}</span></td>
                  <td className="r"><button className="icon-btn" aria-label="Supprimer" onClick={() => removeMapping(m)}>✕</button></td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
