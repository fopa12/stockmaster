// Petit client pour l'API StockMaster : ajoute le jeton et traduit les erreurs.
const TOKEN_KEY = "stockmaster_token";

// Vide = même adresse que l'interface (proxy Vite en local, rewrite Vercel en ligne).
// Renseigné (VITE_API_URL) pour une interface qui appelle une autre API, comme la démo.
export const API_BASE = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");

export const getToken = () => localStorage.getItem(TOKEN_KEY);
export const setToken = (t) => localStorage.setItem(TOKEN_KEY, t);
export const clearToken = () => localStorage.removeItem(TOKEN_KEY);

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function readDetail(body) {
  if (!body) return "Erreur inconnue";
  if (typeof body.detail === "string") return body.detail;
  // Erreurs de validation FastAPI : liste de messages
  if (Array.isArray(body.detail)) return body.detail.map((d) => d.msg).join(" · ");
  return "Erreur inconnue";
}

export async function api(path, { method = "GET", body, form } = {}) {
  const headers = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;

  let payload;
  if (form) {
    payload = new URLSearchParams(form);
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }

  let res;
  try {
    res = await fetch(`${API_BASE}/api${path}`, { method, headers, body: payload });
  } catch {
    throw new ApiError(0, "Serveur injoignable. Le backend est-il démarré ?");
  }

  if (res.status === 401 && token) {
    clearToken();
    window.dispatchEvent(new Event("stockmaster:logout"));
  }
  if (res.status === 204) return null;

  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, readDetail(data));
  return data;
}

// Ouvre un PDF protégé (facture) dans un nouvel onglet
export async function openPdf(path) {
  const win = window.open("", "_blank"); // ouvert tout de suite, sinon le navigateur le bloque
  const res = await fetch(`${API_BASE}/api${path}`, { headers: { Authorization: `Bearer ${getToken()}` } });
  if (!res.ok) {
    win?.close();
    throw new ApiError(res.status, "Impossible d'ouvrir la facture");
  }
  const url = URL.createObjectURL(await res.blob());
  if (win) win.location.href = url;
  else window.location.href = url;
}

// Formats canadiens
const cad = new Intl.NumberFormat("fr-CA", { style: "currency", currency: "CAD" });
export const money = (v) => (v === null || v === undefined ? "—" : cad.format(Number(v)));
export const pct = (v) => `${Number(v || 0).toLocaleString("fr-CA", { maximumFractionDigits: 1 })} %`;
export const number = (v) => new Intl.NumberFormat("fr-CA").format(Number(v || 0));
export const date = (v) =>
  new Date(v).toLocaleDateString("fr-CA", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
