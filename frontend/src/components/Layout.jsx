import { useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { ROLE_LABELS, useAuth } from "../auth";
import Icon from "./Icon";

const NAV = [
  { to: "/", label: "Tableau de bord", icon: "grid", end: true },
  { to: "/produits", label: "Produits", icon: "shoe" },
  { to: "/stock", label: "Stock", icon: "box" },
  { to: "/ventes", label: "Ventes", icon: "receipt" },
  { to: "/rapports", label: "Rapports", icon: "chart", roles: ["manager"] },
  { to: "/kamershoes", label: "Kamershoes", icon: "link", roles: ["manager"] },
  { to: "/utilisateurs", label: "Utilisateurs", icon: "users", roles: [] }, // [] = admin seulement
];

export default function Layout() {
  const { user, logout, hasRole, config } = useAuth();
  const [open, setOpen] = useState(false);
  const initials = user.full_name.split(" ").map((p) => p[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className={`shell ${open ? "nav-open" : ""}`}>
      <aside className="sidebar">
        <div className="brand">
          <img src="/logo.png" alt="Kamershoes" />
          <div>
            <strong>StockMaster</strong>
            <span>Kamershoes Canada</span>
          </div>
        </div>

        <nav onClick={() => setOpen(false)}>
          {NAV.filter((n) => !n.roles || hasRole(...n.roles)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end} className="nav-link">
              <Icon name={n.icon} />
              {n.label}
            </NavLink>
          ))}
        </nav>

        <div className="sidebar-user">
          <div className="avatar">{initials}</div>
          <div className="who">
            <strong>{user.full_name}</strong>
            <span>{ROLE_LABELS[user.role]}</span>
          </div>
          <button className="icon-btn" onClick={logout} title="Se déconnecter" aria-label="Se déconnecter">
            <Icon name="logout" />
          </button>
        </div>
      </aside>

      <div className="main">
        {config.demo && (
          <div className="demo-banner">
            Démo · données fictives remises à zéro chaque nuit ·{" "}
            <a href="https://github.com/fopa12/stockmaster" target="_blank" rel="noreferrer">voir le code sur GitHub</a>
          </div>
        )}
        <header className="topbar">
          <button className="icon-btn menu-btn" onClick={() => setOpen(!open)} aria-label="Menu">
            <Icon name="menu" />
          </button>
          <div className="topbar-right">
            <span className="location">
              <img src="/canada_flag.png" alt="" /> Douala → Winnipeg
            </span>
          </div>
        </header>
        <main className="content">
          <Outlet />
        </main>
      </div>
      <div className="backdrop" onClick={() => setOpen(false)} />
    </div>
  );
}
