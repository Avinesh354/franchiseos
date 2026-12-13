import { expect, test } from "vitest";
import { billTotals } from "./gst";

test("splits a GST-inclusive price", () => {
    expect(billTotals([{ price: "105.00", gst_rate: 5, quantity: 2 }])).toEqual(
        { taxable: 200, cgst: 5, sgst: 5, total: 210 }
    );
});

test("parts always add back to the total", () => {
    for (let price = 1; price < 400; price += 1) {
        const t = billTotals([{ price: price / 100, gst_rate: 18, quantity: 1 }]);
        expect(Math.round((t.taxable + t.cgst + t.sgst) * 100)).toBe(price);
    }
});
