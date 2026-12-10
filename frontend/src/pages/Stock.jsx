import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, date } from "../api";
import { useAuth } from "../auth";
import LinesBuilder from "../components/LinesBuilder";
import Notice from "../components/Notice";

const TYPES = {
  purchase_in: { label: "Réception", tone: "in" },
  sale_out: { label: "Vente", tone: "out" },
  return_in: { label: "Retour", tone: "in" },
  transfer_out: { label: "Transfert sortant", tone: "xfer" },
  transfer_in: { label: "Transfert entrant", tone: "xfer" },
  adjustment: { label: "Inventaire", tone: "adj" },
};

function useProducts() {
  const [products, setProducts] = useState([]);
  const reload = useCallback(() => api("/products?limit=200").then((d) => setProducts(d.items)), []);
  useEffect(() => { reload(); }, [reload]);
  return [products, reload];
}

function Receive({ warehouses, products, reload, notify }) {
  const [wh, setWh] = useState("DLA");
  const [reference, setReference] = useState("");
  const [note, setNote] = useState("");
  const [lines, setLines] = useState([]);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      const r = await api("/stock/receive", {
        method: "POST",
        body: { warehouse_code: wh, reference: reference || null, note: note || null,
                lines: lines.map(({ sku, quantity, unit_cost }) => ({ sku, quantity, unit_cost: unit_cost || null })) },
      });
      notify({ type: "ok", text: r.message });
      setLines([]); setReference(""); setNote("");
      reload();
    } catch (e) { notify({ type: "err", text: e.message }); }
    finally { setBusy(false); }
  };

  return (
    <div className="card form">
      <p className="muted small">Production terminée à l'atelier ou livraison d'un fournisseur.</p>
      <div className="form-row three">
        <label>Entrepôt
          <select value={wh} onChange={(e) => setWh(e.target.value)}>
            {warehouses.map((w) => <option key={w.code} value={w.code}>{w.code} · {w.name}</option>)}
          </select>
        </label>
        <label>Référence<input value={reference} onChange={(e) => setReference(e.target.value)} placeholder="PROD-2026-12" /></label>
        <label>Note<input value={note} onChange={(e) => setNote(e.target.value)} /></label>
      </div>
      <LinesBuilder products={products} lines={lines} setLines={setLines} withCost />
      <div className="form-actions">
        <button className="btn-gold" disabled={!lines.length || busy} onClick={submit}>
          Enregistrer la réception ({lines.reduce((s, l) => s + l.quantity, 0)} article(s))
        </button>
      </div>
    </div>
  );
}

function Transfer({ warehouses, products, reload, notify }) {
  const [from, setFrom] = useState("DLA");
  const [to, setTo] = useState("WPG");
  const [reference, setReference] = useState("");
  const [lines, setLines] = useState([]);
  const [busy, setBusy] = useState(false);

  const changeFrom = (v) => { setFrom(v); setLines([]); if (v === to) setTo(warehouses.find((w) => w.code !== v)?.code); };

  const submit = async () => {
    setBusy(true);
    try {
      const r = await api("/stock/transfer", {
        method: "POST",
        body: { from_warehouse: from, to_warehouse: to, reference: reference || null,
                lines: lines.map(({ sku, quantity }) => ({ sku, quantity })) },
      });
      notify({ type: "ok", text: r.message });
      setLines([]); setReference("");
      reload();
    } catch (e) { notify({ type: "err", text: e.message }); }
    finally { setBusy(false); }
  };

  return (
    <div className="card form">
      <p className="muted small">Envoi d'un entrepôt à l'autre, par exemple de l'atelier de Douala vers Winnipeg.</p>
      <div className="form-row three">
        <label>Depuis
          <select value={from} onChange={(e) => changeFrom(e.target.value)}>
            {warehouses.map((w) => <option key={w.code} value={w.code}>{w.code} · {w.name}</option>)}
          </select>
        </label>
        <label>Vers
          <select value={to} onChange={(e) => setTo(e.target.value)}>
            {warehouses.filter((w) => w.code !== from).map((w) => <option key={w.code} value={w.code}>{w.code} · {w.name}</option>)}
          </select>
        </label>
        <label>Référence<input value={reference} onChange={(e) => setReference(e.target.value)} placeholder="ENVOI-01" /></label>
      </div>
      <LinesBuilder products={products} lines={lines} setLines={setLines} sourceCode={from} />
      <div className="form-actions">
        <button className="btn-gold" disabled={!lines.length || busy} onClick={submit}>
          Transférer {lines.reduce((s, l) => s + l.quantity, 0)} article(s) de {from} vers {to}
        </button>
      </div>
    </div>
  );
}

function Adjust({ warehouses, products, reload, notify }) {
  const [wh, setWh] = useState("WPG");
  const [productId, setProductId] = useState("");
  const [counts, setCounts] = useState({});
  const [reason, setReason] = useState("Inventaire");
  const product = products.find((p) => String(p.id) === String(productId));
  const current = (v) => v.stock.find((s) => s.warehouse_code === wh)?.quantity ?? 0;

  const submit = async () => {
    const changed = product.variants.filter((v) => counts[v.sku] !== undefined && counts[v.sku] !== "" && Number(counts[v.sku]) !== current(v));
    if (!changed.length) return notify({ type: "ok", text: "Aucun écart à enregistrer" });
    try {
      const msgs = [];
      for (const v of changed) {
        const r = await api("/stock/adjust", {
          method: "POST",
          body: { warehouse_code: wh, sku: v.sku, counted_quantity: Number(counts[v.sku]), reason },
        });
        msgs.push(r.message);
      }
      notify({ type: "ok", text: msgs.join(" · ") });
      setCounts({});
      reload();
    } catch (e) { notify({ type: "err", text: e.message }); reload(); }
  };

  return (
    <div className="card form">
      <p className="muted small">Saisis la quantité réellement comptée : StockMaster calcule et enregistre l'écart.</p>
      <div className="form-row three">
        <label>Entrepôt
          <select value={wh} onChange={(e) => { setWh(e.target.value); setCounts({}); }}>
            {warehouses.map((w) => <option key={w.code} value={w.code}>{w.code} · {w.name}</option>)}
          </select>
        </label>
        <label>Modèle
          <select value={productId} onChange={(e) => { setProductId(e.target.value); setCounts({}); }}>
            <option value="">Choisir un modèle…</option>
            {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.code})</option>)}
          </select>
        </label>
        <label>Motif<input value={reason} onChange={(e) => setReason(e.target.value)} minLength={3} required /></label>
      </div>
      {product && (
        <>
          <div className="size-grid">
            {product.variants.map((v) => (
              <label key={v.sku} className="size-cell">
                <span className="size">{v.size_eu || "TU"}</span>
                <input type="number" min="0" placeholder={String(current(v))} value={counts[v.sku] ?? ""}
                       onChange={(e) => setCounts({ ...counts, [v.sku]: e.target.value })} />
                <span className="avail">système : {current(v)}</span>
              </label>
            ))}
          </div>
          <div className="form-actions">
            <button className="btn-gold" onClick={submit} disabled={reason.trim().length < 3}>Enregistrer l'inventaire</button>
          </div>
        </>
      )}
    </div>
  );
}

function Journal({ warehouses }) {
  const [rows, setRows] = useState(null);
  const [wh, setWh] = useState("");
  const [type, setType] = useState("");
  const [sku, setSku] = useState("");

  useEffect(() => {
    const t = setTimeout(() => {
      const params = new URLSearchParams({ limit: 200 });
      if (wh) params.set("warehouse_code", wh);
      if (type) params.set("type", type);
      if (sku) params.set("sku", sku);
      api(`/stock/movements?${params}`).then(setRows).catch(() => setRows([]));
    }, 250);
    return () => clearTimeout(t);
  }, [wh, type, sku]);

  return (
    <div>
      <div className="toolbar">
        <input className="search" placeholder="SKU exact, ex. BONANJO-42" value={sku} onChange={(e) => setSku(e.target.value)} />
        <select value={wh} onChange={(e) => setWh(e.target.value)}>
          <option value="">Tous les entrepôts</option>
          {warehouses.map((w) => <option key={w.code} value={w.code}>{w.code}</option>)}
        </select>
        <select value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">Tous les types</option>
          {Object.entries(TYPES).map(([k, t]) => <option key={k} value={k}>{t.label}</option>)}
        </select>
      </div>
      {!rows ? <div className="loading">Chargement…</div> : rows.length === 0 ? <div className="card empty">Aucun mouvement.</div> : (
        <div className="card no-pad">
          <table className="table">
            <thead><tr><th>Date</th><th>Type</th><th>SKU</th><th>Entrepôt</th><th className="r">Qté</th><th>Référence</th><th>Par</th></tr></thead>
            <tbody>
              {rows.map((m) => (
                <tr key={m.id}>
                  <td className="nowrap">{date(m.created_at)}</td>
                  <td><span className={`move ${TYPES[m.type].tone}`}>{TYPES[m.type].label}</span></td>
                  <td><code>{m.sku}</code></td>
                  <td>{m.warehouse_code}</td>
                  <td className={`r strong ${m.quantity > 0 ? "pos" : "neg"}`}>{m.quantity > 0 ? `+${m.quantity}` : m.quantity}</td>
                  <td>{m.reference || "—"}{m.note && <span className="sub">{m.note}</span>}</td>
                  <td>{m.user_name || "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export default function Stock() {
  const { hasRole } = useAuth();
  const canMove = hasRole("manager", "storekeeper");
  const [params, setParams] = useSearchParams();
  const tab = params.get("onglet") || (canMove ? "reception" : "journal");
  const [warehouses, setWarehouses] = useState([]);
  const [products, reload] = useProducts();
  const [notice, setNotice] = useState(null);

  useEffect(() => { api("/warehouses").then(setWarehouses); }, []);

  const tabs = [
    ...(canMove ? [["reception", "Réception"], ["transfert", "Transfert"], ["inventaire", "Inventaire"]] : []),
    ["journal", "Journal"],
  ];
  const props = { warehouses, products, reload, notify: setNotice };

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">Stock</h1>
          <p className="muted">Entrées, transferts Douala → Winnipeg, inventaires et historique.</p>
        </div>
      </div>
      <div className="tabs" role="tablist">
        {tabs.map(([k, label]) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "on" : ""}
                  onClick={() => { setNotice(null); setParams({ onglet: k }); }}>{label}</button>
        ))}
      </div>
      <Notice notice={notice} onDone={() => setNotice(null)} />
      {!products.length && tab !== "journal" ? (
        <div className="card empty">Crée d'abord un produit dans l'écran Produits.</div>
      ) : (
        <>
          {tab === "reception" && <Receive {...props} />}
          {tab === "transfert" && <Transfer {...props} />}
          {tab === "inventaire" && <Adjust {...props} />}
          {tab === "journal" && <Journal warehouses={warehouses} />}
        </>
      )}
    </div>
  );
}
