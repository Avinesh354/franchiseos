import { useState } from "react";
import { Pencil, Plus } from "lucide-react";
import { FormModal, money, PageHead, Pager, Table, when } from "../components/ui";
import api from "../services/api";
import useFetch from "../services/useFetch";

/* One list-and-form screen, configured per resource. */
function Records({ title, subtitle, endpoint, addLabel, canEdit, columns, fields }) {
    const [page, setPage] = useState(1);
    const [editing, setEditing] = useState(null);
    const url = `${endpoint}?page=${page}`;
    const list = useFetch(url);

    const allColumns = canEdit
        ? [...columns, { label: "", render: (row) => <button className="button ghost" onClick={() => setEditing(row)} aria-label="Edit"><Pencil size={14} /></button> }]
        : columns;

    async function save(values) {
        const body = { ...values };
        if (body.password === "") delete body.password;
        if (body.branch === "") body.branch = null;
        if (editing.id) await api.patch(`${endpoint}${editing.id}/`, body);
        else await api.post(endpoint, body);
        list.reload();
    }

    return (
        <>
            <PageHead title={title} subtitle={subtitle}>
                {canEdit && <button className="button" onClick={() => setEditing({})}><Plus size={15} /> {addLabel}</button>}
            </PageHead>
            <Table columns={allColumns} rows={list.url === url ? list.data?.results : null} error={list.error} />
            <Pager page={page} setPage={setPage} data={list.data} />
            {editing && (
                <FormModal
                    title={editing.id ? "Edit" : addLabel}
                    fields={fields(editing).map((f) => ({ ...f, initial: f.name === "password" ? "" : editing[f.name] ?? f.initial }))}
                    onClose={() => setEditing(null)}
                    onSubmit={save}
                />
            )}
        </>
    );
}

const activeOptions = [[true, "Active"], [false, "Inactive"]];
const status = (row) => <span className={`badge ${row.is_active ? "good" : "warn"}`}>{row.is_active ? "Active" : "Inactive"}</span>;

export function Branches({ user }) {
    return (
        <Records
            title="Branches" subtitle="Your outlets." endpoint="/branches/" addLabel="Add branch"
            canEdit={user.role === "owner"}
            columns={[
                { label: "Name", render: (r) => <strong>{r.name}</strong> },
                { label: "City", render: (r) => r.city },
                { label: "Status", render: status },
            ]}
            fields={() => [
                { name: "name", label: "Branch name" },
                { name: "city", label: "City" },
                { name: "is_active", label: "Status", options: activeOptions },
            ]}
        />
    );
}

export function Products({ user }) {
    return (
        <Records
            title="Products" subtitle="The catalogue shared by all branches." endpoint="/products/" addLabel="Add product"
            canEdit={user.role !== "staff"}
            columns={[
                { label: "SKU", render: (r) => r.sku },
                { label: "Name", render: (r) => <strong>{r.name}</strong> },
                { label: "Price (incl. GST)", render: (r) => money(r.price) },
                { label: "GST", render: (r) => `${r.gst_rate}%` },
                ...(user.role === "staff" ? [] : [{ label: "Avg. cost", render: (r) => money(r.cost_price) }]),
                { label: "Reorder at", render: (r) => r.reorder_level },
            ]}
            fields={() => [
                { name: "sku", label: "SKU" },
                { name: "name", label: "Product name" },
                { name: "price", label: "Price (₹, including GST)", type: "number" },
                { name: "gst_rate", label: "GST rate", options: [[5, "5%"], [0, "0%"], [18, "18%"], [40, "40%"]] },
                { name: "hsn_code", label: "HSN code (optional)", required: false },
                { name: "reorder_level", label: "Reorder level", type: "number", initial: 10 },
            ]}
        />
    );
}

export function Suppliers() {
    return (
        <Records
            title="Suppliers" subtitle="Who you buy stock from." endpoint="/suppliers/" addLabel="Add supplier" canEdit
            columns={[
                { label: "Name", render: (r) => <strong>{r.name}</strong> },
                { label: "Phone", render: (r) => r.phone || "—" },
                { label: "GSTIN", render: (r) => r.gstin || "—" },
            ]}
            fields={() => [
                { name: "name", label: "Supplier name" },
                { name: "phone", label: "Phone", required: false },
                { name: "gstin", label: "GSTIN (optional)", required: false },
            ]}
        />
    );
}

export function Team() {
    const branches = useFetch("/branches/?page_size=100").data?.results ?? [];
    return (
        <Records
            title="Team" subtitle="Managers and branch staff." endpoint="/auth/team/" addLabel="Add member" canEdit
            columns={[
                { label: "Username", render: (r) => <strong>{r.username}</strong> },
                { label: "Role", render: (r) => r.role },
                { label: "Branch", render: (r) => r.branch_name ?? "All" },
                { label: "Status", render: status },
            ]}
            fields={(row) => [
                { name: "username", label: "Username" },
                { name: "password", label: row.id ? "New password (optional)" : "Password", type: "password", required: !row.id },
                { name: "role", label: "Role", options: [["staff", "Staff"], ["manager", "Manager"]] },
                { name: "branch", label: "Branch", options: [["", "All branches"], ...branches.map((b) => [b.id, b.name])] },
                { name: "is_active", label: "Status", options: activeOptions },
            ]}
        />
    );
}

export function Audit() {
    return (
        <Records
            title="Audit log" subtitle="Who changed what, and when." endpoint="/audit/" canEdit={false}
            columns={[
                { label: "When", render: (r) => when(r.created_at) },
                { label: "User", render: (r) => r.user },
                { label: "Action", render: (r) => r.action },
                { label: "Details", render: (r) => r.target },
            ]}
        />
    );
}
