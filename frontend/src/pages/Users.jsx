import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { ROLE_LABELS, useAuth } from "../auth";
import Modal from "../components/Modal";
import Notice from "../components/Notice";

const ROLE_HELP = {
  admin: "Tout, y compris gérer les comptes",
  manager: "Catalogue, prix, stock, annulations, rapports",
  storekeeper: "Réceptions, transferts, inventaires",
  seller: "Ventes et consultation du stock",
};

function UserForm({ user, onSaved, onCancel }) {
  const editing = Boolean(user);
  const [f, setF] = useState({
    email: user?.email || "", full_name: user?.full_name || "", role: user?.role || "seller",
    language: user?.language || "fr", password: "",
  });
  const [error, setError] = useState("");
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    try {
      const body = editing
        ? { full_name: f.full_name, role: f.role, language: f.language, ...(f.password ? { new_password: f.password } : {}) }
        : f;
      onSaved(await api(editing ? `/users/${user.id}` : "/users", { method: editing ? "PATCH" : "POST", body }),
              editing ? "Compte mis à jour" : `Compte créé pour ${f.email}`);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <form className="form" onSubmit={submit}>
      <div className="form-row">
        <label>Nom complet<input value={f.full_name} onChange={set("full_name")} required minLength={2} /></label>
        <label>E-mail<input type="email" value={f.email} onChange={set("email")} required disabled={editing} /></label>
      </div>
      <div className="form-row">
        <label>Rôle
          <select value={f.role} onChange={set("role")}>
            {Object.entries(ROLE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          <small>{ROLE_HELP[f.role]}</small>
        </label>
        <label>Langue
          <select value={f.language} onChange={set("language")}>
            <option value="fr">Français</option><option value="en">English</option>
          </select>
        </label>
      </div>
      <label>{editing ? "Nouveau mot de passe (laisser vide pour ne pas changer)" : "Mot de passe provisoire"}
        <input type="password" value={f.password} onChange={set("password")} minLength={8} maxLength={72}
               required={!editing} autoComplete="new-password" />
        <small>8 caractères minimum. Communique-le à la personne de vive voix, pas par écrit.</small>
      </label>
      {error && <div className="form-error">{error}</div>}
      <div className="form-actions">
        <button type="button" className="btn-light" onClick={onCancel}>Annuler</button>
        <button className="btn-gold">{editing ? "Enregistrer" : "Créer le compte"}</button>
      </div>
    </form>
  );
}

export default function Users() {
  const { user: me, config } = useAuth();
  const [users, setUsers] = useState(null);
  const [editing, setEditing] = useState(undefined); // undefined = fermé, null = nouveau, objet = modification
  const [notice, setNotice] = useState(null);

  const load = useCallback(() => api("/users").then(setUsers).catch((e) => setNotice({ type: "err", text: e.message })), []);
  useEffect(() => { load(); }, [load]);

  const toggle = async (u) => {
    try {
      await api(`/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active } });
      setNotice({ type: "ok", text: u.is_active ? `${u.full_name} ne peut plus se connecter` : `${u.full_name} est réactivé` });
      load();
    } catch (e) { setNotice({ type: "err", text: e.message }); }
  };

  return (
    <div>
      <div className="page-head">
        <div>
          <h1 className="page-title">Utilisateurs</h1>
          <p className="muted">Qui peut se connecter à StockMaster, et avec quels droits.</p>
        </div>
        {!config.demo && <button className="btn-gold" onClick={() => setEditing(null)}>+ Nouveau compte</button>}
      </div>
      {config.demo && <div className="form-ok">Dans la démo, les comptes sont partagés par tous les visiteurs : ils ne peuvent pas être modifiés.</div>}
      <Notice notice={notice} onDone={() => setNotice(null)} />
      {!users ? <div className="loading">Chargement…</div> : (
        <div className="card no-pad">
          <table className="table">
            <thead><tr><th>Nom</th><th>Rôle</th><th>Langue</th><th>Statut</th><th /></tr></thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id} className={u.is_active ? "" : "dim"}>
                  <td><strong>{u.full_name}</strong>{u.id === me.id && <span className="pill you">vous</span>}<span className="sub">{u.email}</span></td>
                  <td>{ROLE_LABELS[u.role]}</td>
                  <td>{u.language.toUpperCase()}</td>
                  <td><span className={`status ${u.is_active ? "confirmed" : "cancelled"}`}>{u.is_active ? "Actif" : "Désactivé"}</span></td>
                  <td className="r nowrap">
                    {!config.demo && <button className="btn-light small-btn" onClick={() => setEditing(u)}>Modifier</button>}
                    {!config.demo && u.id !== me.id && (
                      <button className="btn-light small-btn" onClick={() => toggle(u)}>{u.is_active ? "Désactiver" : "Réactiver"}</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {editing !== undefined && (
        <Modal title={editing ? `Modifier ${editing.full_name}` : "Nouveau compte"} onClose={() => setEditing(undefined)} wide>
          <UserForm user={editing} onCancel={() => setEditing(undefined)}
                    onSaved={(_, text) => { setEditing(undefined); setNotice({ type: "ok", text }); load(); }} />
        </Modal>
      )}
    </div>
  );
}
