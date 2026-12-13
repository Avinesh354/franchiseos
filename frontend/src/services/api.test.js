import { expect, test } from "vitest";
import api, { errorText } from "./api";

test("parallel expired requests share one refresh", async () => {
    let refreshes = 0;
    api.defaults.adapter = async (config) => {
        const ok = (data) => ({ data, status: 200, headers: {}, config });
        if (config.url === "/auth/refresh/") {
            refreshes += 1;
            return ok({ access: "new" });
        }
        if (config.headers.Authorization === "Bearer new") return ok("done");
        throw Object.assign(new Error("401"), { config, response: { status: 401 } });
    };
    const results = await Promise.all([api.get("/a/"), api.get("/b/"), api.get("/c/")]);
    expect(results.map((r) => r.data)).toEqual(["done", "done", "done"]);
    expect(refreshes).toBe(1);
});

test("explains a sleeping server", () => {
    expect(errorText({})).toContain("wake up");
});
