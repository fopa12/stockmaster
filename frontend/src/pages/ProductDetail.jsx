import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { api, money, pct } from "../api";
import { useAuth } from "../auth";
import Modal from "../components/Modal";
import Notice from "../components/Notice";
import { systemOf } from "./Products";

function EditForm({ product, categories, onSaved, onCancel }) {
  const [f, setF] = useState({
    name: product.name, name_en: product.name_en || "", description: product.description || "",
    category_id: product.category.id, cost_price: product.cost_price, sale_price: product.sale_price,
  });
  const [error, setError] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    try {
      onSaved(await api(`/products/${product.id}`, {
        method: "PATCH",
        body: { ...f, category_id: Number(f.category_id), name_en: f.name_en || null, description: f.description || null },
      }));
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <form className="form" onSubmit={submit}>
      <div className="form-row">
        <label>Nom (français)<input value={f.name} onChange={set("name")} required /></label>
        <label>Nom (anglais)<input value={f.name_en} onChange={set("name_en")} /></label>
      </div>
      <label>Description<textarea rows={3} value={f.description} onChange={set("description")} /></label>
      <div className="form-row three">
        <label>Catégorie
          <select value={f.category_id} onChange={set("category_id")}>
            {categories.filter((c) => c.size_system === categories.find((x) => x.id === product.category.id)?.size_system)
              .map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
        <label>Coût de revient<input type="number" step="0.01" min="0" value={f.cost_price} onChange={set("cost_price")} required /></label>
        <label>Prix de vente<input type="number" step="0.01" min="0.01" value={f.sale_price} onChange={set("sale_price")} required /></label>
      </div>
      {error && <div className="form-error">{error}</div>}
      <div className="form-actions">
        <button type="button" className="btn-light" onClick={onCancel}>Annuler</button>
        <button className="btn-gold">Enregistrer</button>
      </div>
    </form>
  );
}

export default function ProductDetail() {
  const { id } = useParams();
  const { hasRole } = useAuth();
  const canEdit = hasRole("manager");
  const [p, setP] = useState(null);
  const [categories, setCategories] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [editing, setEditing] = useState(false);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => api(`/products/${id}`).then(setP).catch((e) => setError(e.message)), [id]);
  useEffect(() => {
    load();
    api("/categories").then(setCategories).catch(() => {});
    api("/warehouses").then(setWarehouses).catch(() => {});
  }, [load]);

  if (error) return <div className="form-error">{error}</div>;
  if (!p) return <div className="loading">Chargement…</div>;

  const system = systemOf(categories.find((c) => c.id === p.category.id));
  const missing = system.sizes.filter((s) => !p.variants.some((v) => v.size_eu === s));
  const stockAt = (v, code) => v.stock.find((s) => s.warehouse_code === code) || { quantity: 0, reserved: 0, available: 0 };

  const addSize = async (size) => {
    try {
      await api(`/products/${p.id}/variants`, { method: "POST", body: { size_eu: size, reorder_level: 2 } });
      setNotice({ type: "ok", text: `Taille ${size} ajoutée` });
      load();
    } catch (e) { setNotice({ type: "err", text: e.message }); }
  };

  const toggleActive = async () => {
    try {
      await api(`/products/${p.id}`, { method: "PATCH", body: { is_active: !p.is_active } });
      setNotice({ type: "ok", text: p.is_active ? "Produit désactivé (l'historique est conservé)" : "Produit réactivé" });
      load();
    } catch (e) { setNotice({ type: "err", text: e.message }); }
  };

  return (
    <div>
      <Link to="/produits" className="back">← Produits</Link>
      <div className="page-head">
        <div>
          <h1 className="page-title">{p.name} {!p.is_active && <span className="pill">Désactivé</span>}</h1>
          <p className="muted">{p.code} · {p.category.name}{p.name_en && ` · EN : ${p.name_en}`}</p>
        </div>
        {canEdit && (
          <div className="actions">
            <button className="btn-light" onClick={toggleActive}>{p.is_active ? "Désactiver" : "Réactiver"}</button>
            <button className="btn-gold" onClick={() => setEditing(true)}>Modifier</button>
          </div>
        )}
      </div>

      <Notice notice={notice} onDone={() => setNotice(null)} />

      <section className="kpis">
        <div className="card kpi-simple"><span>Prix de vente</span><strong>{money(p.sale_price)}</strong></div>
        {canEdit && <div className="card kpi-simple"><span>Coût de revient</span><strong>{money(p.cost_price)}</strong></div>}
        {canEdit && <div className="card kpi-simple"><span>Marge</span><strong>{pct(p.margin_percent)}</strong></div>}
        <div className="card kpi-simple"><span>Disponible au total</span><strong>{p.total_available}</strong></div>
      </section>

      {p.description && <div className="card description">{p.description}</div>}

      <div className="card no-pad">
        <div className="card-head padded">
          <h2>Stock par taille</h2>
          <Link to="/stock?onglet=reception" className="link">Réception ou transfert →</Link>
        </div>
        <table className="table">
          <thead>
            <tr>
              <th>SKU</th><th>{system.short}</th>{system.second && <th>{system.second}</th>}
              {warehouses.map((w) => <th key={w.code} className="r">{w.code}</th>)}
              <th className="r">Réservé</th><th className="r">Disponible</th>
            </tr>
          </thead>
          <tbody>
            {p.variants.map((v) => {
              const reserved = v.stock.reduce((s, x) => s + x.reserved, 0);
              return (
                <tr key={v.id}>
                  <td><code>{v.sku}</code></td>
                  <td>{v.size_eu || "Unique"}</td>
                  {system.second && <td>{v.size_us || "—"}</td>}
                  {warehouses.map((w) => <td key={w.code} className="r">{stockAt(v, w.code).quantity}</td>)}
                  <td className="r muted">{reserved || "—"}</td>
                  <td className="r">
                    <span className={`stock-badge ${v.total_available === 0 ? "out" : v.total_available <= v.reorder_level ? "low" : "ok"}`}>
                      {v.total_available}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
        {canEdit && missing.length > 0 && (
          <div className="add-sizes">
            <span className="muted small">Ajouter une taille :</span>
            {missing.map((s) => <button key={s} className="chip" onClick={() => addSize(s)}>+ {s}</button>)}
          </div>
        )}
      </div>

      {editing && (
        <Modal title={`Modifier ${p.name}`} onClose={() => setEditing(false)} wide>
          <EditForm product={p} categories={categories} onCancel={() => setEditing(false)}
                    onSaved={(np) => { setP(np); setEditing(false); setNotice({ type: "ok", text: "Modifications enregistrées" }); }} />
        </Modal>
      )}
    </div>
  );
}
