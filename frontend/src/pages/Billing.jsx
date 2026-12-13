import { useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Minus, Plus, Trash2 } from "lucide-react";
import { PageHead, paise } from "../components/ui";
import { billTotals } from "../lib/gst";
import api, { errorText } from "../services/api";
import useFetch from "../services/useFetch";

export default function Billing({ user }) {
    const [search, setSearch] = useState("");
    const [cart, setCart] = useState([]);
    const [branch, setBranch] = useState("");
    const [customer, setCustomer] = useState("");
    const [payment, setPayment] = useState("cash");
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const navigate = useNavigate();

    const found = useFetch(`/products/?page_size=12&search=${encodeURIComponent(search)}`).data?.results ?? [];
    const branches = (useFetch("/branches/?page_size=100").data?.results ?? []).filter((b) => b.is_active);
    const branchId = user.role === "staff" ? user.branch : Number(branch || branches[0]?.id);

    // A new reference whenever the bill changes; an unchanged retry reuses it,
    // so a lost response cannot create a second invoice.
    const signature = JSON.stringify([branchId, customer, payment, cart.map((i) => [i.id, i.quantity])]);
    const clientRef = useMemo(() => ({ signature, id: crypto.randomUUID() }), [signature]).id;
    const totals = billTotals(cart);

    function change(product, delta) {
        setError("");
        setCart((items) => {
            if (!items.some((i) => i.id === product.id)) return [...items, { ...product, quantity: 1 }];
            return items
                .map((i) => (i.id === product.id ? { ...i, quantity: i.quantity + delta } : i))
                .filter((i) => i.quantity > 0);
        });
    }

    async function submit() {
        setBusy(true);
        setError("");
        try {
            const { data } = await api.post("/invoices/", {
                branch: branchId,
                client_ref: clientRef,
                customer_name: customer,
                payment_mode: payment,
                items: cart.map((i) => ({ product: i.id, quantity: i.quantity })),
            });
            navigate(`/invoices/${data.id}`);
        } catch (err) {
            setError(errorText(err));
            setBusy(false);
        }
    }

    return (
        <>
            <PageHead title="New bill" subtitle="Tap a product to add it. Prices include GST." />
            <div className="split billing">
                <section>
                    <input className="wide" placeholder="Search by name or SKU" aria-label="Search products" value={search} onChange={(e) => setSearch(e.target.value)} />
                    <div className="tiles">
                        {found.map((p) => (
                            <button className="card tile" key={p.id} onClick={() => change(p, 1)}>
                                <strong>{p.name}</strong>
                                <small>{p.sku} · GST {p.gst_rate}%</small>
                                <span>{paise(p.price)}</span>
                            </button>
                        ))}
                    </div>
                </section>
                <aside className="card pad cart" aria-label="Current bill">
                    {user.role !== "staff" && (
                        <label>Branch
                            <select value={branchId || ""} onChange={(e) => setBranch(e.target.value)}>
                                {branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
                            </select>
                        </label>
                    )}
                    {cart.length === 0 && <p className="muted">No items yet.</p>}
                    {cart.map((item) => (
                        <div className="line" key={item.id}>
                            <span>{item.name}<br /><small>{paise(item.price)}</small></span>
                            <span className="qty">
                                <button className="button ghost" onClick={() => change(item, -1)} aria-label={`Remove one ${item.name}`}>
                                    {item.quantity === 1 ? <Trash2 size={13} /> : <Minus size={13} />}
                                </button>
                                <strong>{item.quantity}</strong>
                                <button className="button ghost" onClick={() => change(item, 1)} aria-label={`Add one ${item.name}`}><Plus size={13} /></button>
                            </span>
                        </div>
                    ))}
                    <dl className="totals">
                        <dt>Taxable value</dt><dd>{paise(totals.taxable)}</dd>
                        <dt>CGST</dt><dd>{paise(totals.cgst)}</dd>
                        <dt>SGST</dt><dd>{paise(totals.sgst)}</dd>
                        <dt className="grand">Total</dt><dd className="grand">{paise(totals.total)}</dd>
                    </dl>
                    <label>Customer name (optional)<input value={customer} maxLength={120} onChange={(e) => setCustomer(e.target.value)} /></label>
                    <label>Payment
                        <select value={payment} onChange={(e) => setPayment(e.target.value)}>
                            <option value="cash">Cash</option>
                            <option value="upi">UPI</option>
                            <option value="card">Card</option>
                        </select>
                    </label>
                    {error && <div className="notice error" role="alert">{error}</div>}
                    <button className="button" disabled={busy || !cart.length || !branchId} onClick={submit}>
                        {busy ? "Saving…" : "Create invoice"}
                    </button>
                </aside>
            </div>
        </>
    );
}
