import { useState } from "react";
import { ArrowLeftRight, Download, Plus } from "lucide-react";
import { FormModal, PageHead, Pager, Table, when } from "../components/ui";
import api from "../services/api";
import useFetch from "../services/useFetch";

export default function Inventory({ user }) {
    const [tab, setTab] = useState("stock");
    const [page, setPage] = useState(1);
    const [search, setSearch] = useState("");
    const [low, setLow] = useState(false);
    const [modal, setModal] = useState(null);

    const url = tab === "stock"
        ? `/stock/?page=${page}&search=${encodeURIComponent(search)}&low=${low}`
        : `/movements/?page=${page}`;
    const list = useFetch(url);
    const rows = list.url === url ? list.data?.results : null;
    const branches = useFetch("/branches/?page_size=100").data?.results ?? [];
    const products = useFetch("/products/?page_size=100").data?.results ?? [];
    const staff = user.role === "staff";
    const suppliers = useFetch(staff ? "/dashboard/" : "/suppliers/?page_size=100").data?.results ?? [];

    const branchOptions = branches
        .filter((b) => b.is_active)
        .map((b) => [b.id, b.name]);
    const productField = { name: "product", label: "Product", options: products.map((p) => [p.id, `${p.name} (${p.sku})`]) };
    const quantity = { name: "quantity", label: "Quantity", type: "number" };
    const note = { name: "note", label: "Note (optional)", required: false };

    const forms = {
        movement: {
            title: "Purchase or stock correction",
            url: "/movements/",
            fields: [
                { name: "branch", label: "Branch", options: branchOptions },
                productField,
                { name: "kind", label: "Type", options: [["purchase", "Purchase"], ["adjustment", "Adjustment (+ or −)"]] },
                quantity,
                { name: "unit_cost", label: "Cost per unit (optional, purchases)", type: "number", required: false },
                { name: "supplier", label: "Supplier (purchases)", options: [["", "None"], ...suppliers.map((x) => [x.id, x.name])] },
                note,
            ],
        },
        transfer: {
            title: "Transfer between branches",
            url: "/movements/transfer/",
            fields: [
                { name: "source", label: "From", options: branchOptions },
                { name: "destination", label: "To", options: branchOptions, initial: branchOptions[1]?.[0] },
                productField,
                quantity,
                note,
            ],
        },
    };

    const columns = tab === "stock"
        ? [
            { label: "Product", render: (r) => <><strong>{r.product_name}</strong> <small>{r.sku}</small></> },
            { label: "Branch", render: (r) => r.branch_name },
            { label: "On hand", render: (r) => r.quantity },
            { label: "Status", render: (r) => <span className={`badge ${r.low ? "warn" : "good"}`}>{r.low ? "Low" : "OK"}</span> },
        ]
        : [
            { label: "When", render: (r) => when(r.created_at) },
            { label: "Product", render: (r) => r.product_name },
            { label: "Branch", render: (r) => r.branch_name },
            { label: "Type", render: (r) => r.kind.replace("_", " ") },
            { label: "Change", render: (r) => (r.change > 0 ? `+${r.change}` : r.change) },
            { label: "By", render: (r) => r.user },
        ];

    async function exportCsv() {
        const { data } = await api.get("/movements/export/", { responseType: "blob" });
        const link = document.createElement("a");
        link.href = URL.createObjectURL(data);
        link.download = "stock-movements.csv";
        link.click();
        URL.revokeObjectURL(link.href);
    }

    return (
        <>
            <PageHead title="Inventory" subtitle="Every change is logged with who made it.">
                {tab === "history" && <button className="button ghost" onClick={exportCsv}><Download size={15} /> Export CSV</button>}
                {!staff && (
                    <>
                        <button className="button ghost" onClick={() => setModal("transfer")}><ArrowLeftRight size={15} /> Transfer</button>
                        <button className="button" onClick={() => setModal("movement")}><Plus size={15} /> Purchase or correction</button>
                    </>
                )}
            </PageHead>
            <div className="toolbar">
                <div className="tabs">
                    {[["stock", "Current stock"], ["history", "History"]].map(([key, label]) => (
                        <button key={key} className={tab === key ? "active" : ""} onClick={() => { setTab(key); setPage(1); }}>{label}</button>
                    ))}
                </div>
                {tab === "stock" && (
                    <>
                        <input placeholder="Search product or branch" aria-label="Search stock" value={search} onChange={(e) => { setSearch(e.target.value); setPage(1); }} />
                        <label className="check"><input type="checkbox" checked={low} onChange={(e) => { setLow(e.target.checked); setPage(1); }} /> Low stock only</label>
                    </>
                )}
            </div>
            <Table columns={columns} rows={rows} error={list.error} />
            <Pager page={page} setPage={setPage} data={list.data} />
            {modal && (
                <FormModal
                    {...forms[modal]}
                    onClose={() => setModal(null)}
                    onSubmit={async (values) => {
                        const body = Object.fromEntries(Object.entries(values).filter(([, v]) => v !== ""));
                        await api.post(forms[modal].url, body);
                        list.reload();
                    }}
                />
            )}
        </>
    );
}
