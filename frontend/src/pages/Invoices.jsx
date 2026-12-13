import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Ban, Printer } from "lucide-react";
import { PageHead, Pager, paise, Table, when } from "../components/ui";
import api, { errorText } from "../services/api";
import useFetch from "../services/useFetch";

const badge = (status) => <span className={`badge ${status === "paid" ? "good" : "warn"}`}>{status}</span>;

export default function Invoices() {
    const [page, setPage] = useState(1);
    const url = `/invoices/?page=${page}`;
    const list = useFetch(url);
    return (
        <>
            <PageHead title="Invoices" subtitle="Cancelled invoices stay on record." />
            <Table
                rows={list.url === url ? list.data?.results : null}
                error={list.error}
                columns={[
                    { label: "No.", render: (r) => <Link to={`/invoices/${r.id}`}>#{r.number}</Link> },
                    { label: "When", render: (r) => when(r.created_at) },
                    { label: "Branch", render: (r) => r.branch_name },
                    { label: "Customer", render: (r) => r.customer_name || "Walk-in" },
                    { label: "Total", render: (r) => paise(r.total) },
                    { label: "Status", render: (r) => badge(r.status) },
                ]}
            />
            <Pager page={page} setPage={setPage} data={list.data} />
        </>
    );
}

export function InvoiceView({ user }) {
    const { id } = useParams();
    const { data: invoice, error, reload } = useFetch(`/invoices/${id}/`);
    const [failure, setFailure] = useState("");
    if (error) return <div className="card notice error">{error}</div>;
    if (!invoice) return <div className="card notice">Loading…</div>;

    async function cancel() {
        if (!window.confirm(`Cancel invoice #${invoice.number} and return the items to stock?`)) return;
        try {
            await api.post(`/invoices/${id}/cancel/`);
            reload();
        } catch (err) {
            setFailure(errorText(err));
        }
    }

    return (
        <>
            <PageHead title={`Invoice #${invoice.number}`} subtitle={when(invoice.created_at)}>
                {user.role !== "staff" && invoice.status === "paid" && (
                    <button className="button ghost" onClick={cancel}><Ban size={15} /> Cancel invoice</button>
                )}
                <button className="button" onClick={() => window.print()}><Printer size={15} /> Print</button>
            </PageHead>
            {failure && <div className="notice error">{failure}</div>}
            <article className="card pad receipt">
                <div className="line">
                    <span><strong>{invoice.business}</strong><br /><small>{invoice.branch_name} · billed by {invoice.user}</small></span>
                    {badge(invoice.status)}
                </div>
                <p>Customer: {invoice.customer_name || "Walk-in"} · Paid by {invoice.payment_mode.toUpperCase()}</p>
                <div className="table-wrap">
                    <table>
                        <thead><tr><th>Item</th><th>HSN</th><th>Qty</th><th>Rate</th><th>GST</th><th>Amount</th></tr></thead>
                        <tbody>
                            {invoice.lines.map((l) => (
                                <tr key={l.id}>
                                    <td>{l.product_name}</td><td>{l.hsn_code || "—"}</td><td>{l.quantity}</td>
                                    <td>{paise(l.unit_price)}</td><td>{l.gst_rate}%</td><td>{paise(l.total)}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
                <dl className="totals">
                    <dt>Taxable value</dt><dd>{paise(invoice.taxable)}</dd>
                    <dt>CGST</dt><dd>{paise(invoice.cgst)}</dd>
                    <dt>SGST</dt><dd>{paise(invoice.sgst)}</dd>
                    <dt className="grand">Total</dt><dd className="grand">{paise(invoice.total)}</dd>
                </dl>
            </article>
        </>
    );
}
