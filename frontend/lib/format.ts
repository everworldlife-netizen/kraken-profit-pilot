export const money = (value = 0) => new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(value);
export const pct = (value = 0) => `${value.toFixed(2)}%`;
