import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "./auth";
import Layout from "./components/Layout";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Products from "./pages/Products";
import ProductDetail from "./pages/ProductDetail";
import Stock from "./pages/Stock";
import Sales from "./pages/Sales";
import NewSale from "./pages/NewSale";
import SaleDetail from "./pages/SaleDetail";
import Reports from "./pages/Reports";
import Users from "./pages/Users";
import Integration from "./pages/Integration";

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <div className="splash"><img src="/logo.png" alt="" /></div>;
  return user ? children : <Navigate to="/login" replace />;
}

// Page réservée à certains rôles (l'admin passe toujours). Le backend vérifie aussi.
function RoleRoute({ roles, children }) {
  const { hasRole } = useAuth();
  return hasRole(...roles) ? children : <Navigate to="/" replace />;
}

export default function App() {
  const { user } = useAuth();
  return (
    <Routes>
      <Route path="/login" element={user ? <Navigate to="/" replace /> : <Login />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<Dashboard />} />
        <Route path="produits" element={<Products />} />
        <Route path="produits/:id" element={<ProductDetail />} />
        <Route path="stock" element={<Stock />} />
        <Route path="ventes" element={<Sales />} />
        <Route path="ventes/nouvelle" element={<RoleRoute roles={["seller", "manager"]}><NewSale /></RoleRoute>} />
        <Route path="ventes/:id" element={<SaleDetail />} />
        <Route path="rapports" element={<RoleRoute roles={["manager"]}><Reports /></RoleRoute>} />
        <Route path="kamershoes" element={<RoleRoute roles={["manager"]}><Integration /></RoleRoute>} />
        <Route path="utilisateurs" element={<RoleRoute roles={[]}><Users /></RoleRoute>} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
