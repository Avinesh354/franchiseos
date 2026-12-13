import { useCallback, useEffect, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes } from "react-router-dom";
import { Boxes, History, LayoutDashboard, LogOut, Receipt, ShoppingCart, Store, Tag, Truck, Users } from "lucide-react";
import api, { refreshSession, setAccessToken, setSessionEndHandler } from "./services/api";
import Billing from "./pages/Billing";
import Dashboard from "./pages/Dashboard";
import Inventory from "./pages/Inventory";
import Invoices, { InvoiceView } from "./pages/Invoices";
import Login from "./pages/Login";
import { Audit, Branches, Products, Suppliers, Team } from "./pages/Records";

const everyone = ["owner", "manager", "staff"];
const pages = [
    { path: "/", label: "Dashboard", icon: LayoutDashboard, page: Dashboard, roles: everyone },
    { path: "/billing", label: "New bill", icon: ShoppingCart, page: Billing, roles: everyone },
    { path: "/invoices", label: "Invoices", icon: Receipt, page: Invoices, roles: everyone },
    { path: "/inventory", label: "Inventory", icon: Boxes, page: Inventory, roles: everyone },
    { path: "/products", label: "Products", icon: Tag, page: Products, roles: everyone },
    { path: "/suppliers", label: "Suppliers", icon: Truck, page: Suppliers, roles: ["owner", "manager"] },
    { path: "/branches", label: "Branches", icon: Store, page: Branches, roles: everyone },
    { path: "/team", label: "Team", icon: Users, page: Team, roles: ["owner"] },
    { path: "/audit", label: "Audit log", icon: History, page: Audit, roles: ["owner"] },
];

export default function App() {
    const [user, setUser] = useState(null);
    const [loading, setLoading] = useState(true);

    const loadUser = useCallback(() => api.get("/auth/me/").then(({ data }) => setUser(data)), []);

    useEffect(() => {
        setSessionEndHandler(() => setUser(null));
        refreshSession().then(loadUser).catch(() => {}).finally(() => setLoading(false));
    }, [loadUser]);

    async function logout() {
        await api.post("/auth/logout/").catch(() => {});
        setAccessToken(null);
        setUser(null);
    }

    if (loading) return <div className="notice">Loading… a free server can take a minute to wake up.</div>;
    if (!user) return <Login onLogin={loadUser} />;

    const allowed = pages.filter((p) => p.roles.includes(user.role));

    return (
        <BrowserRouter>
            <div className="shell">
                <aside className="sidebar">
                    <div className="brand"><Store size={20} /> FranchiseOS</div>
                    <nav>
                        {allowed.map(({ path, label, icon: Icon }) => (
                            <NavLink key={path} to={path} end={path === "/"}>
                                <Icon size={17} /> <span>{label}</span>
                            </NavLink>
                        ))}
                    </nav>
                    <div className="who">
                        <strong>{user.username}</strong>
                        <span>{user.role}{user.branch_name ? ` · ${user.branch_name}` : ""}</span>
                        <span>{user.organization}</span>
                        <button onClick={logout}><LogOut size={14} /> Sign out</button>
                    </div>
                </aside>
                <main>
                    <Routes>
                        {allowed.map(({ path, page: Page }) => (
                            <Route key={path} path={path} element={<Page user={user} />} />
                        ))}
                        <Route path="/invoices/:id" element={<InvoiceView user={user} />} />
                        <Route path="*" element={<Navigate to="/" replace />} />
                    </Routes>
                </main>
            </div>
        </BrowserRouter>
    );
}
