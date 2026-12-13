import { AlertTriangle, IndianRupee, Package, Store, TrendingUp } from "lucide-react";
import { money, PageHead } from "../components/ui";
import useFetch from "../services/useFetch";

const shortDate = (iso) => new Date(`${iso}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

function SalesChart({ days }) {
    const max = Math.max(...days.map((d) => d.total), 1);
    return (
        <div className="chart">
            {days.map((d) => (
                <div className="bar-slot" key={d.date} title={`${shortDate(d.date)}: ${money(d.total)}`}>
                    <div className="bar" style={{ height: `${(d.total / max) * 100}%` }} />
                    <span>{new Date(`${d.date}T00:00`).getDate()}</span>
                </div>
            ))}
        </div>
    );
}

export default function Dashboard() {
    const { data, error } = useFetch("/dashboard/");
    if (error) return <div className="card notice error">{error}</div>;
    if (!data) return <div className="card notice">Loading…</div>;

    const metrics = [
        ["Sales, last 14 days", money(data.revenue), IndianRupee],
        ...("gross_profit" in data
            ? [["Gross profit, 14 days", money(data.gross_profit), TrendingUp], ["Stock value (at cost)", money(data.stock_value), Package]]
            : [["Invoices, 14 days", data.invoices, Package]]),
        ["Active branches", data.branches, Store],
        ["Low-stock items", data.low_stock_count, AlertTriangle],
    ];
    const top = data.sales_by_branch[0]?.total || 1;

    return (
        <>
            <PageHead title="Dashboard" subtitle="How your outlets are doing right now." />
            <div className="metrics">
                {metrics.map(([label, value, Icon]) => (
                    <article className="card metric" key={label}>
                        <span>{label}<Icon size={16} /></span>
                        <strong>{value}</strong>
                    </article>
                ))}
            </div>
            <div className="split">
                <article className="card pad">
                    <h2>Daily sales</h2>
                    <SalesChart days={data.sales_by_day} />
                </article>
                <article className="card pad">
                    <h2>Sales by branch</h2>
                    {data.sales_by_branch.length === 0 && <p className="muted">No sales recorded yet.</p>}
                    {data.sales_by_branch.map((row) => (
                        <div className="rank" key={row.branch}>
                            <div><span>{row.branch}</span><strong>{money(row.total)}</strong></div>
                            <div className="track"><div style={{ width: `${(row.total / top) * 100}%` }} /></div>
                        </div>
                    ))}
                </article>
            </div>
            <article className="card pad">
                <h2>Restock soon</h2>
                {data.low_stock.length === 0 && <p className="muted">All items are above their reorder level.</p>}
                {data.low_stock.map((item) => (
                    <div className="line" key={item.id}>
                        <span>{item.product_name} <small>{item.branch_name}</small></span>
                        <span className="badge warn">{item.quantity} left</span>
                    </div>
                ))}
            </article>
        </>
    );
}
