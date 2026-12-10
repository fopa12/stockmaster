// Caisse : composer une vente, voir les taxes en direct, valider.
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, money } from "../api";
import { useAuth } from "../auth";

const round2 = (x) => Math.round((x + Number.EPSILON) * 100) / 100;

export default function NewSale() {
  const { hasRole } = useAuth();
  const canChangePrice = hasRole("manager");
  const navigate = useNavigate();

  const [warehouses, setWarehouses] = useState([]);
  const [provinces, setProvinces] = useState([]);
  const [products, setProducts] = useState([]);
  const [wh, setWh] = useState("WPG");
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState({});
  const [lines, setLines] = useState([]);
  const [c, setC] = useState({ customer_name: "", customer_email: "", province: "MB", channel: "store", external_ref: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/warehouses").then(setWarehouses);
    api("/provinces").then(setProvinces);
    api("/products?limit=200").then((d) => setProducts(d.items));
  }, []);

  const product = products.find((p) => String(p.id) === String(productId));
  const availableAt = (v) => v.stock.find((s) => s.warehouse_code === wh)?.available ?? 0;
  const inCart = (sku) => lines.filter((l) => l.sku === sku).reduce((s, l) => s + l.quantity, 0);

  const add = () => {
    const added = product.variants.filter((v) => Number(qty[v.sku]) > 0).map((v) => ({
      sku: v.sku, label: product.name, size: v.size_eu, quantity: Number(qty[v.sku]),
      catalog_price: Number(product.sale_price), unit_price: Number(product.sale_price),
    }));
    const merged = [...lines];
    for (const a of added) {
      const i = merged.findIndex((l) => l.sku === a.sku);
      if (i >= 0) merged[i] = { ...merged[i], quantity: merged[i].quantity + a.quantity };
      else merged.push(a);
    }
    setLines(merged);
    setQty({});
  };

  const changeWarehouse = (code) => { setWh(code); setLines([]); setQty({}); };
  const updateLine = (sku, field, value) => setLines(lines.map((l) => (l.sku === sku ? { ...l, [field]: value } : l)));

  // Aperçu des taxes (le serveur refait le calcul officiel à la validation)
  const totals = useMemo(() => {
    const subtotal = round2(lines.reduce((s, l) => s + round2(Number(l.unit_price || 0) * l.quantity), 0));
    const prov = provinces.find((p) => p.code === c.province);
    const rows = [];
    let taxes = 0;
    if (prov) {
      for (const k of ["gst", "pst", "hst"]) {
        const rate = Number(prov[k]);
        if (rate > 0) {
          const amount = round2(subtotal * rate);
          taxes += amount;
          rows.push([prov.labels[k], amount]);
        }
      }
    }
    return { subtotal, rows, total: round2(subtotal + taxes) };
  }, [lines, provinces, c.province]);

  const submit = async () => {
    setError("");
    setBusy(true);
    try {
      const sale = await api("/sales", {
        method: "POST",
        body: {
          warehouse_code: wh,
          channel: c.channel,
          province: c.province || null,
          customer_name: c.customer_name || null,
          customer_email: c.customer_email || null,
          external_ref: c.external_ref || null,
          lines: lines.map((l) => ({
            sku: l.sku, quantity: l.quantity,
            ...(Number(l.unit_price) !== l.catalog_price ? { unit_price: Number(l.unit_price).toFixed(2) } : {}),
          })),
        },
      });
      navigate(`/ventes/${sale.id}`, { state: { created: true } });
    } catch (e) {
      setError(e.message);
      api("/products?limit=200").then((d) => setProducts(d.items)); // stock peut-être changé entre-temps
    } finally {
      setBusy(false);
    }
  };

  const set = (k) => (e) => setC({ ...c, [k]: e.target.value });

  return (
    <div>
      <Link to="/ventes" className="back">← Ventes</Link>
      <h1 className="page-title">Nouvelle vente</h1>

      <div className="pos-layout">
        <div className="card form">
          <div className="form-row">
            <label>Vendu depuis
              <select value={wh} onChange={(e) => changeWarehouse(e.target.value)}>
                {warehouses.map((w) => <option key={w.code} value={w.code}>{w.code} · {w.name}</option>)}
              </select>
            </label>
            <label>Article
              <select value={productId} onChange={(e) => { setProductId(e.target.value); setQty({}); }}>
                <option value="">Choisir un article…</option>
                {products.map((p) => <option key={p.id} value={p.id}>{p.name} · {money(p.sale_price)}</option>)}
              </select>
            </label>
          </div>

          {product && (
            <>
              <div className="size-grid">
                {product.variants.filter((v) => v.is_active).map((v) => {
                  const max = availableAt(v) - inCart(v.sku);
                  return (
                    <label key={v.sku} className={`size-cell ${max <= 0 ? "empty" : ""}`}>
                      <span className="size">{v.size_eu || "Unique"}</span>
                      <input type="number" min="0" max={max} placeholder="0" disabled={max <= 0}
                             value={qty[v.sku] || ""} onChange={(e) => setQty({ ...qty, [v.sku]: e.target.value })} />
                      <span className="avail">{Math.max(max, 0)} dispo</span>
                    </label>
                  );
                })}
              </div>
              <div><button type="button" className="btn-light" onClick={add}>Ajouter au panier</button></div>
            </>
          )}

          {lines.length > 0 && (
            <table className="table">
              <thead><tr><th>Article</th><th>Taille</th><th className="r">Qté</th><th className="r">Prix unit.</th><th className="r">Montant</th><th /></tr></thead>
              <tbody>
                {lines.map((l) => (
                  <tr key={l.sku}>
                    <td>{l.label}</td>
                    <td>{l.size || "—"}</td>
                    <td className="r">{l.quantity}</td>
                    <td className="r">
                      {canChangePrice ? (
                        <input className="price-input" type="number" step="0.01" min="0.01" value={l.unit_price}
                               onChange={(e) => updateLine(l.sku, "unit_price", e.target.value)}
                               title="Prix modifiable par un gérant (remise)" />
                      ) : money(l.unit_price)}
                    </td>
                    <td className="r">{money(round2(Number(l.unit_price || 0) * l.quantity))}</td>
                    <td className="r">
                      <button className="icon-btn" aria-label="Retirer" onClick={() => setLines(lines.filter((x) => x.sku !== l.sku))}>✕</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <aside className="card form summary">
          <h2>Client</h2>
          <label>Nom<input value={c.customer_name} onChange={set("customer_name")} placeholder="Facultatif" /></label>
          <label>E-mail<input type="email" value={c.customer_email} onChange={set("customer_email")} placeholder="Facultatif" /></label>
          <label>Province de livraison
            <select value={c.province} onChange={set("province")}>
              {provinces.map((p) => <option key={p.code} value={p.code}>{p.name}</option>)}
              <option value="">Hors Canada (sans taxe)</option>
            </select>
          </label>
          <div className="form-row">
            <label>Canal
              <select value={c.channel} onChange={set("channel")}>
                <option value="store">Boutique</option>
                <option value="kamershoes">Kamershoes en ligne</option>
              </select>
            </label>
            {c.channel === "kamershoes" && (
              <label>N° commande<input value={c.external_ref} onChange={set("external_ref")} placeholder="ATK-0042" /></label>
            )}
          </div>

          <div className="totals">
            <div><span>Sous-total</span><span>{money(totals.subtotal)}</span></div>
            {totals.rows.map(([label, amount]) => <div key={label}><span>{label}</span><span>{money(amount)}</span></div>)}
            <div className="grand"><span>Total</span><span>{money(totals.total)}</span></div>
          </div>

          {error && <div className="form-error">{error}</div>}
          <button className="btn-gold" disabled={!lines.length || busy} onClick={submit}>
            {busy ? "Enregistrement…" : "Valider la vente"}
          </button>
        </aside>
      </div>
    </div>
  );
}
