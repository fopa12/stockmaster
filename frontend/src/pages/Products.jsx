import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, money, number, pct } from "../api";
import { useAuth } from "../auth";
import Modal from "../components/Modal";

export const EU_SIZES = ["38", "39", "40", "41", "42", "43", "44", "45", "46", "47"];
export const BELT_SIZES = ["80", "85", "90", "95", "100", "105", "110", "115", "120"];

// Chaque catégorie a son système de tailles (défini dans StockMaster)
export const SIZE_SYSTEMS = {
  shoe: { sizes: EU_SIZES, defaults: ["41", "42", "43", "44", "45"], label: "Pointures (EU)", short: "EU", second: "US/CA" },
  belt: { sizes: BELT_SIZES, defaults: ["85", "90", "95", "100", "105"], label: "Tailles de ceinture (cm)", short: "cm", second: "pouces" },
  none: { sizes: [], defaults: [], label: "Taille unique", short: "Taille", second: null },
};
export const systemOf = (category) => SIZE_SYSTEMS[category?.size_system] || SIZE_SYSTEMS.none;

function NewProductForm({ categories, onCreated, onCancel }) {
  const first = categories.find((c) => c.name === "Mocassins") || categories[0];
  const [f, setF] = useState({
    code: "", name: "", name_en: "", description: "",
    category_id: first?.id || "", cost_price: "", sale_price: "",
    sizes_eu: systemOf(first).defaults, reorder_level: 2,
  });
  const category = categories.find((c) => String(c.id) === String(f.category_id));
  const system = systemOf(category);
  const oneSize = system.sizes.length === 0;

  // Changer de catégorie remet les tailles par défaut de son système
  const changeCategory = (e) => {
    const c = categories.find((x) => String(x.id) === e.target.value);
    setF({ ...f, category_id: e.target.value, sizes_eu: systemOf(c).defaults });
  };
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const toggleSize = (s) =>
    setF({ ...f, sizes_eu: f.sizes_eu.includes(s) ? f.sizes_eu.filter((x) => x !== s) : [...f.sizes_eu, s].sort((a, b) => a - b) });

  const cost = Number(f.cost_price), price = Number(f.sale_price);
  const margin = price > 0 && f.cost_price !== "" ? Math.round(((price - cost) / price) * 100) : null;

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (!oneSize && f.sizes_eu.length === 0) return setError("Choisis au moins une taille.");
    setBusy(true);
    try {
      const product = await api("/products", {
        method: "POST",
        body: {
          ...f,
          code: f.code.trim().toUpperCase(),
          name_en: f.name_en || null,
          description: f.description || null,
          category_id: Number(f.category_id),
          reorder_level: Number(f.reorder_level),
          sizes_eu: oneSize ? [] : f.sizes_eu,
        },
      });
      onCreated(product);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="form" onSubmit={submit}>
      <div className="form-row">
        <label>Code du modèle
          <input value={f.code} onChange={set("code")} placeholder="BONANJO" required
                 pattern="[A-Za-z0-9\-]+" title="Lettres, chiffres et tirets seulement" />
          <small>Sert à créer les SKU : {(f.code || "BONANJO").toUpperCase()}-{oneSize ? "TU" : f.sizes_eu[0] || system.sizes[0]}…</small>
        </label>
        <label>Catégorie
          <select value={f.category_id} onChange={changeCategory}>
            {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
        </label>
      </div>
      <div className="form-row">
        <label>Nom (français)<input value={f.name} onChange={set("name")} placeholder="Bonanjo" required /></label>
        <label>Nom (anglais)<input value={f.name_en} onChange={set("name_en")} placeholder="Bonanjo" /></label>
      </div>
      <label>Description<textarea rows={2} value={f.description} onChange={set("description")} /></label>
      <div className="form-row three">
        <label>Coût de revient ($ CAD)
          <input type="number" step="0.01" min="0" value={f.cost_price} onChange={set("cost_price")} required />
        </label>
        <label>Prix de vente ($ CAD)
          <input type="number" step="0.01" min="0.01" value={f.sale_price} onChange={set("sale_price")} required />
        </label>
        <div className="margin-box">
          <span>Marge</span>
          <strong className={margin !== null && margin < 0 ? "neg" : ""}>{margin === null ? "—" : `${margin} %`}</strong>
        </div>
      </div>

      <fieldset>
        <legend>{system.label}</legend>
        {oneSize ? (
          <p className="muted small no-margin">{category?.name} : un seul article par modèle, sans taille à choisir.</p>
        ) : (
          <div className="chips">
            {system.sizes.map((s) => (
              <button type="button" key={s} className={`chip ${f.sizes_eu.includes(s) ? "on" : ""}`}
                      onClick={() => toggleSize(s)} aria-pressed={f.sizes_eu.includes(s)}>{s}</button>
            ))}
          </div>
        )}
        <label className="inline">Seuil d'alerte {oneSize ? "" : "par taille"}
          <input type="number" min="0" value={f.reorder_level} onChange={set("reorder_level")} />
        </label>
      </fieldset>

      {error && <div className="form-error">{error}</div>}
      <div className="form-actions">
        <button type="button" className="btn-light" onClick={onCancel}>Annuler</button>
        <button className="btn-gold" disabled={busy}>{busy ? "Création…" : "Créer le produit"}</button>
      </div>
    </form>
  );
}

export default function Products() {
  const { hasRole } = useAuth();
  const navigate = useNavigate();
  const canEdit = hasRole("manager");
  const [categories, setCategories] = useState([]);
  const [q, setQ] = useState("");
  const [cat, setCat] = useState("");
  const [showInactive, setShowInactive] = useState(false);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [creating, setCreating] = useState(false);

  useEffect(() => { api("/categories").then(setCategories).catch(() => {}); }, []);

  const load = useCallback(() => {
    const params = new URLSearchParams({ limit: 200, active_only: !showInactive });
    if (q) params.set("q", q);
    if (cat) params.set("category_id", cat);
    api(`/products?${params}`).then(setData).catch((e) => setError(e.message));
  }, [q, cat, showInactive]);

  useEffect(() => {
    const t = setTimeout(load, 250); // attend que l'utilisateur ait fini de taper
    return () => clearTimeout(t);
  }, [load]);

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">Produits</h1>
          <p className="muted">{data ? `${data.total} modèle(s)` : "…"}</p>
        </div>
        {canEdit && <button className="btn-gold" onClick={() => setCreating(true)}>+ Nouveau produit</button>}
      </div>

      <div className="toolbar">
        <input className="search" placeholder="Rechercher un nom ou un code…" value={q} onChange={(e) => setQ(e.target.value)} />
        <select value={cat} onChange={(e) => setCat(e.target.value)}>
          <option value="">Toutes les catégories</option>
          {categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </select>
        <label className="check">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
          Afficher les désactivés
        </label>
      </div>

      {error && <div className="form-error">{error}</div>}
      {!data ? <div className="loading">Chargement…</div> : data.items.length === 0 ? (
        <div className="card empty">
          Aucun produit pour le moment.
          {canEdit && <div><button className="btn-gold mt" onClick={() => setCreating(true)}>Créer mon premier produit</button></div>}
        </div>
      ) : (
        <div className="card no-pad">
          <table className="table clickable">
            <thead>
              <tr>
                <th>Modèle</th><th>Catégorie</th><th>Tailles</th>
                <th className="r">Prix</th>{canEdit && <th className="r">Marge</th>}<th className="r">Disponible</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((p) => (
                <tr key={p.id} onClick={() => navigate(`/produits/${p.id}`)}>
                  <td>
                    <Link to={`/produits/${p.id}`} className="strong-link">{p.name}</Link>
                    <span className="sub">{p.code}{!p.is_active && " · désactivé"}</span>
                  </td>
                  <td>{p.category.name}</td>
                  <td>
                    <div className="size-dots">
                      {p.variants.map((v) => (
                        <span key={v.id} title={`${v.sku} : ${v.total_available} disponible(s)`}
                              className={`dot ${v.total_available === 0 ? "out" : v.total_available <= v.reorder_level ? "low" : "ok"}`}>
                          {v.size_eu || "TU"}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="r">{money(p.sale_price)}</td>
                  {canEdit && <td className="r">{pct(p.margin_percent)}</td>}
                  <td className="r"><strong>{number(p.total_available)}</strong></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {creating && (
        <Modal title="Nouveau produit" onClose={() => setCreating(false)} wide>
          <NewProductForm categories={categories} onCancel={() => setCreating(false)}
                          onCreated={(p) => navigate(`/produits/${p.id}`)} />
        </Modal>
      )}
    </div>
  );
}
