// Choisir un modèle, saisir une quantité par pointure, ajouter au panier d'opération.
import { useMemo, useState } from "react";

export default function LinesBuilder({ products, lines, setLines, sourceCode, withCost }) {
  const [productId, setProductId] = useState("");
  const [qty, setQty] = useState({});
  const [cost, setCost] = useState("");

  const product = useMemo(() => products.find((p) => String(p.id) === String(productId)), [products, productId]);
  const availableAt = (v) => {
    if (!sourceCode) return null;
    const s = v.stock.find((x) => x.warehouse_code === sourceCode);
    return s ? s.available : 0;
  };

  const choose = (id) => {
    setProductId(id);
    setQty({});
    const p = products.find((x) => String(x.id) === String(id));
    setCost(p?.cost_price ?? "");  // coût masqué (null) pour le magasinier : champ vide
  };

  const add = () => {
    const added = product.variants
      .filter((v) => Number(qty[v.sku]) > 0)
      .map((v) => ({
        sku: v.sku, label: `${product.name} ${v.size_eu ? "· " + v.size_eu : ""}`,
        quantity: Number(qty[v.sku]), ...(withCost && cost !== "" ? { unit_cost: cost } : {}),
      }));
    if (!added.length) return;
    const merged = [...lines];
    for (const a of added) {
      const i = merged.findIndex((l) => l.sku === a.sku);
      if (i >= 0) merged[i] = { ...merged[i], quantity: merged[i].quantity + a.quantity };
      else merged.push(a);
    }
    setLines(merged);
    setQty({});
  };

  return (
    <div className="lines-builder">
      <div className="form-row">
        <label>Modèle
          <select value={productId} onChange={(e) => choose(e.target.value)}>
            <option value="">Choisir un modèle…</option>
            {products.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.code})</option>)}
          </select>
        </label>
        {withCost && product && (
          <label>Coût unitaire ($ CAD)
            <input type="number" step="0.01" min="0" value={cost} onChange={(e) => setCost(e.target.value)} />
          </label>
        )}
      </div>

      {product && (
        <>
          <div className="size-grid">
            {product.variants.filter((v) => v.is_active).map((v) => {
              const max = availableAt(v);
              return (
                <label key={v.sku} className={`size-cell ${max === 0 ? "empty" : ""}`}>
                  <span className="size">{v.size_eu || "TU"}</span>
                  <input type="number" min="0" max={max ?? undefined} placeholder="0" value={qty[v.sku] || ""}
                         disabled={max === 0}
                         onChange={(e) => setQty({ ...qty, [v.sku]: e.target.value })} />
                  {max !== null && <span className="avail">{max} dispo</span>}
                </label>
              );
            })}
          </div>
          <button type="button" className="btn-light" onClick={add}>Ajouter à la liste</button>
        </>
      )}

      {lines.length > 0 && (
        <table className="table lines">
          <thead><tr><th>Article</th><th>SKU</th><th className="r">Quantité</th>{withCost && <th className="r">Coût</th>}<th /></tr></thead>
          <tbody>
            {lines.map((l) => (
              <tr key={l.sku}>
                <td>{l.label}</td><td><code>{l.sku}</code></td>
                <td className="r"><strong>{l.quantity}</strong></td>
                {withCost && <td className="r">{l.unit_cost ?? "—"}</td>}
                <td className="r">
                  <button type="button" className="icon-btn" aria-label="Retirer"
                          onClick={() => setLines(lines.filter((x) => x.sku !== l.sku))}>✕</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
