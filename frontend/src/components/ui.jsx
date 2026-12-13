import { useState } from "react";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { errorText } from "../services/api";

const format = (digits) =>
    new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: digits, minimumFractionDigits: digits });
const whole = format(0);
const exact = format(2);
export const money = (value) => whole.format(value);
export const paise = (value) => exact.format(value);
export const when = (value) => new Date(value).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });

export function PageHead({ title, subtitle, children }) {
    return (
        <div className="page-head">
            <div>
                <h1>{title}</h1>
                <p>{subtitle}</p>
            </div>
            <div className="actions">{children}</div>
        </div>
    );
}

export function Table({ columns, rows, error, empty = "Nothing here yet." }) {
    if (error) return <div className="card notice error">{error}</div>;
    if (!rows) return <div className="card notice">Loading…</div>;
    if (!rows.length) return <div className="card notice">{empty}</div>;
    return (
        <div className="card table-wrap">
            <table>
                <thead>
                    <tr>{columns.map((c) => <th key={c.label}>{c.label}</th>)}</tr>
                </thead>
                <tbody>
                    {rows.map((row) => (
                        <tr key={row.id}>
                            {columns.map((c) => <td key={c.label}>{c.render(row)}</td>)}
                        </tr>
                    ))}
                </tbody>
            </table>
        </div>
    );
}

export function Pager({ page, setPage, data }) {
    if (!data || (!data.next && !data.previous)) return null;
    return (
        <div className="pager">
            <button className="button ghost" disabled={!data.previous} onClick={() => setPage(page - 1)} aria-label="Previous page">
                <ChevronLeft size={16} />
            </button>
            <span>Page {page} · {data.count} records</span>
            <button className="button ghost" disabled={!data.next} onClick={() => setPage(page + 1)} aria-label="Next page">
                <ChevronRight size={16} />
            </button>
        </div>
    );
}

/* fields: {name, label, type, options: [[value, label]], required, initial} */
export function FormModal({ title, fields, onSubmit, onClose }) {
    const [values, setValues] = useState({});
    // Defaults are resolved on each render, so options that load late are still picked up.
    const valueOf = (f) => values[f.name] ?? f.initial ?? f.options?.[0]?.[0] ?? "";
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);

    async function submit(event) {
        event.preventDefault();
        setBusy(true);
        setError("");
        try {
            await onSubmit(Object.fromEntries(fields.map((f) => [f.name, valueOf(f)])));
            onClose();
        } catch (err) {
            setError(errorText(err));
            setBusy(false);
        }
    }

    return (
        <div className="overlay">
            <form className="modal" onSubmit={submit} role="dialog" aria-label={title}>
                <div className="modal-head">
                    <h2>{title}</h2>
                    <button type="button" className="button ghost" onClick={onClose} aria-label="Close">
                        <X size={16} />
                    </button>
                </div>
                {fields.map((f) => (
                    <label key={f.name}>
                        {f.label}
                        {f.options ? (
                            <select value={valueOf(f)} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}>
                                {f.options.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                            </select>
                        ) : (
                            <input
                                type={f.type || "text"}
                                step={f.type === "number" ? "any" : undefined}
                                required={f.required !== false}
                                value={valueOf(f)}
                                onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                            />
                        )}
                    </label>
                ))}
                {error && <div className="notice error" role="alert">{error}</div>}
                <button className="button" disabled={busy}>{busy ? "Saving…" : "Save"}</button>
            </form>
        </div>
    );
}
