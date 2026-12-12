const inputPattern = /^(?:0|[1-9][0-9]{0,15})(?:[.,][0-9]{1,2})?$/;
const formatter = new Intl.NumberFormat("es-CO", { useGrouping: "always" });

export function moneyInput(value: string, positive = false) {
  if (!inputPattern.test(value)) throw new Error("Ingresa un importe con hasta dos decimales y sin separador de miles.");
  const [whole, fraction = ""] = value.replace(",", ".").split(".");
  const amount = whole + "." + fraction.padEnd(2, "0");
  if (positive && amount === "0.00") throw new Error("El importe debe ser mayor que cero.");
  return amount;
}

export function cents(amount: string): bigint {
  const [whole, fraction] = amount.replace(/^-/, "").split(".");
  const value = BigInt(whole + fraction);
  return amount.startsWith("-") ? -value : value;
}

export function formatMoney(amount: string) {
  const value = cents(amount);
  const magnitude = value < 0n ? -value : value;
  const units = formatter.format(magnitude / 100n);
  const fraction = magnitude % 100n;
  return (value < 0n ? "−" : "") + "COP " + units + (fraction ? "," + String(fraction).padStart(2, "0") : "");
}

export function visualRatio(amount: bigint, max: bigint) {
  return max > 0n ? Number(amount * 10000n / max) / 10000 : 0;
}

export function today() {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Bogota", year: "numeric", month: "2-digit", day: "2-digit",
  }).formatToParts(new Date());
  return ["year", "month", "day"].map((name) => parts.find((part) => part.type === name)?.value).join("-");
}
