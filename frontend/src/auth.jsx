import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { api, clearToken, getToken, setToken } from "./api";

const AuthContext = createContext(null);

export const ROLE_LABELS = {
  admin: "Administrateur",
  manager: "Gérant",
  seller: "Vendeur",
  storekeeper: "Magasinier",
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(Boolean(getToken()));
  const [config, setConfig] = useState({ demo: false, accounts: [] });

  // Version de démo ? (lu sans connexion, pour l'écran de connexion et le bandeau)
  useEffect(() => {
    api("/config").then((c) => setConfig({ accounts: [], ...c })).catch(() => {});
  }, []);

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
  }, []);

  // Au chargement : si un jeton existe, on vérifie qu'il est encore valide
  useEffect(() => {
    if (!getToken()) return;
    api("/auth/me")
      .then(setUser)
      .catch(logout)
      .finally(() => setLoading(false));
  }, [logout]);

  // Jeton expiré pendant l'utilisation -> retour à la connexion
  useEffect(() => {
    window.addEventListener("stockmaster:logout", logout);
    return () => window.removeEventListener("stockmaster:logout", logout);
  }, [logout]);

  const login = async (email, password) => {
    const { access_token } = await api("/auth/login", { method: "POST", form: { username: email, password } });
    setToken(access_token);
    setUser(await api("/auth/me"));
  };

  const hasRole = (...roles) => user && (user.role === "admin" || roles.includes(user.role));

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, hasRole, config }}>{children}</AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
