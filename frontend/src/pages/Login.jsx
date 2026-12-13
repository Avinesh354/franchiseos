import { useState } from "react";
import { Store } from "lucide-react";
import api, { errorText, setAccessToken } from "../services/api";

const demo = import.meta.env.VITE_DEMO === "true";

export default function Login({ onLogin }) {
    const [registering, setRegistering] = useState(false);
    const [form, setForm] = useState({ business_name: "", username: "", password: "" });
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const set = (key) => (e) => setForm({ ...form, [key]: e.target.value });

    async function send(url, body) {
        setBusy(true);
        setError("");
        try {
            const { data } = await api.post(url, body);
            setAccessToken(data.access);
            await onLogin();
        } catch (err) {
            setError(errorText(err));
            setBusy(false);
        }
    }

    return (
        <div className="auth">
            <section className="auth-story">
                <div className="brand"><Store size={24} /> FranchiseOS</div>
                <h1>Every outlet,<br />one set of books.</h1>
                <p>GST billing, stock and staff across all your branches, with each person seeing only what their role allows.</p>
            </section>
            <form className="auth-form" onSubmit={(e) => { e.preventDefault(); send(registering ? "/auth/register/" : "/auth/login/", form); }}>
                <h2>{registering ? "Register your business" : "Sign in"}</h2>
                {registering && (
                    <label>Business name<input required value={form.business_name} onChange={set("business_name")} /></label>
                )}
                <label>Username<input required autoComplete="username" value={form.username} onChange={set("username")} /></label>
                <label>
                    Password
                    <input required type="password" autoComplete={registering ? "new-password" : "current-password"} value={form.password} onChange={set("password")} />
                </label>
                {error && <div className="notice error" role="alert">{error}</div>}
                <button className="button" disabled={busy}>{busy ? "Please wait…" : registering ? "Create account" : "Sign in"}</button>
                {demo && !registering && (
                    <div className="demo">
                        <small>Try the demo as</small>
                        {["owner", "manager", "staff"].map((role) => (
                            <button type="button" className="button ghost" disabled={busy} key={role}
                                onClick={() => send("/auth/login/", { username: `demo_${role}`, password: "Demo@12345" })}>
                                {role}
                            </button>
                        ))}
                    </div>
                )}
                <button type="button" className="link" onClick={() => { setRegistering(!registering); setError(""); }}>
                    {registering ? "I already have an account" : "New business? Register here"}
                </button>
            </form>
        </div>
    );
}
