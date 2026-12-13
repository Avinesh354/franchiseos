import axios from "axios";

// The access token lives only in memory. The refresh token is an HttpOnly cookie.
let accessToken = null;
let refreshing = null;
let onSessionEnd = () => {};

const api = axios.create({
    baseURL: "/api",
    timeout: 30000,
    headers: { "X-Requested-With": "FranchiseOS" },
});

export const setSessionEndHandler = (handler) => { onSessionEnd = handler; };
export const setAccessToken = (token) => { accessToken = token; };

/* Refresh tokens rotate, so only one refresh may run at a time,
   both within this tab (shared promise) and across tabs (web lock). */
export function refreshSession() {
    refreshing ??= (async () => {
        const call = () => api.post("/auth/refresh/");
        const { data } = await (navigator.locks ? navigator.locks.request("refresh", call) : call());
        accessToken = data.access;
    })().finally(() => { refreshing = null; });
    return refreshing;
}

api.interceptors.request.use((config) => {
    if (accessToken) config.headers.Authorization = `Bearer ${accessToken}`;
    return config;
});

api.interceptors.response.use(undefined, async (error) => {
    const { config, response } = error;
    if (response?.status !== 401 || config.retried || /\/auth\/(login|register|refresh|logout)\//.test(config.url)) {
        throw error;
    }
    try {
        await refreshSession();
    } catch (refreshError) {
        accessToken = null;
        onSessionEnd();
        throw refreshError;
    }
    return api({ ...config, retried: true });
});

export function errorText(error) {
    const { response } = error;
    if (!response || [502, 503, 504].includes(response.status)) {
        return "The server is not responding. A free server can take about a minute to wake up, so please try again.";
    }
    const data = response.data;
    if (typeof data !== "object") return "Something went wrong.";
    return Object.entries(data)
        .map(([key, value]) => {
            const text = [].concat(value).map((v) => (typeof v === "object" ? Object.values(v).flat().join(" ") : v)).join(" ");
            return ["detail", "non_field_errors"].includes(key) || /^\d+$/.test(key) ? text : `${key.replace("_", " ")}: ${text}`;
        })
        .join(" · ");
}

export default api;
