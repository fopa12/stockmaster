import { useState } from "react";
import { useAuth } from "../auth";

export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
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
        </form>
      </section>
    </div>
  );
}
