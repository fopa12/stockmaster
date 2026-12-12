import { useState } from "react";
import { useAuth } from "../auth";

export default function Login() {
  const { login, config } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const enter = async (mail, pass) => {
    setError("");
    setBusy(true);
    try {
      await login(mail, pass);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };
  const submit = (e) => {
    e.preventDefault();
    enter(email, password);
  };

  return (
    <div className="login">
      <section className="login-brand">
        <img src="/logo.png" alt="Kamershoes" />
        <h1>StockMaster</h1>
        <p>Stocks, ventes et facturation de l'atelier de Douala à l'entrepôt de Winnipeg.</p>
      </section>

      <section className="login-panel">
        <form onSubmit={submit} className="login-form">
          <h2>Connexion</h2>
          <p className="muted">Entre tes identifiants StockMaster.</p>

          <label>
            E-mail
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)}
                   autoComplete="username" required autoFocus />
          </label>
          <label>
            Mot de passe
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)}
                   autoComplete="current-password" required />
          </label>

          {error && <div className="form-error" role="alert">{error}</div>}

          <button className="btn-gold" disabled={busy}>{busy ? "Connexion…" : "Se connecter"}</button>

          {config.demo && (
            <div className="demo-box">
              <strong>Version de démonstration</strong>
              <p>Données fictives, remises à zéro chaque nuit. Essaie tout librement : ventes, factures, transferts…</p>
              <div className="demo-buttons">
                {config.accounts.map((a) => (
                  <button key={a.email} type="button" className="btn-light" disabled={busy}
                          onClick={() => enter(a.email, a.password)}>
                    Entrer comme {a.label}
                  </button>
                ))}
              </div>
              <small>{config.accounts.map((a) => `${a.email} / ${a.password}`).join(" · ")}</small>
            </div>
          )}
        </form>
      </section>
    </div>
  );
}
