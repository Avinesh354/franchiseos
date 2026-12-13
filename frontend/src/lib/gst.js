/* Preview only; the server calculates the real invoice the same way.
   Prices include GST. Works in whole paise to avoid floating point drift. */
export function billTotals(items) {
    const sum = { taxable: 0, cgst: 0, sgst: 0, total: 0 };
    for (const { price, gst_rate: rate, quantity } of items) {
        const total = Math.round(Number(price) * 100) * quantity;
        const taxable = Math.round((total * 100) / (100 + rate));
        const cgst = Math.round((total - taxable) / 2);
        sum.total += total;
        sum.taxable += taxable;
        sum.cgst += cgst;
        sum.sgst += total - taxable - cgst;
    }
    return Object.fromEntries(Object.entries(sum).map(([key, paise]) => [key, paise / 100]));
}
