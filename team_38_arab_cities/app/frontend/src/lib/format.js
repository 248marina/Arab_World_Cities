// Formatting helpers: Arabic labels, Latin city names, Latin digits.

export const MONTHS_AR = [
  "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
  "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
];

export const MONTHS_SHORT_AR = [
  "ينا", "فبر", "مار", "أبر", "ماي", "يون",
  "يول", "أغس", "سبت", "أكت", "نوف", "ديس",
];

const EN_MONTHS = [
  "January", "February", "March", "April", "May", "June",
  "July", "August", "September", "October", "November", "December",
];

const regionNames = (() => {
  try {
    return new Intl.DisplayNames(["ar"], { type: "region" });
  } catch {
    return null;
  }
})();

export function countryName(code) {
  if (!code) return "—";
  try {
    return regionNames?.of(code) || code;
  } catch {
    return code;
  }
}

export const CLIMATE_AR = { arid: "جاف", "semi-arid": "شبه جاف", moist: "رطب" };
export const SIZE_AR = { "3M+": "أكثر من 3 م", "1.5-3M": "1.5 – 3 م", "1-1.5M": "1 – 1.5 م" };
export const MATCH_AR = { exact: "مطابقة تامة", alias: "اسم بديل", fuzzy: "تشابه" };

export function monthToAr(english) {
  const index = EN_MONTHS.indexOf(english);
  return index >= 0 ? MONTHS_AR[index] : english || "—";
}

export function climateLabel(value) {
  return CLIMATE_AR[value] || value || "—";
}

const cache = new Map();
function decimal(digits) {
  if (!cache.has(digits)) {
    cache.set(
      digits,
      new Intl.NumberFormat("en-US", {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      }),
    );
  }
  return cache.get(digits);
}

export function isNumber(value) {
  return typeof value === "number" && Number.isFinite(value);
}

export function num(value, digits = 0) {
  return isNumber(value) ? decimal(digits).format(value) : "—";
}

export function int(value) {
  return isNumber(value) ? new Intl.NumberFormat("en-US").format(Math.round(value)) : "—";
}

export function temp(value, digits = 1) {
  return isNumber(value) ? `${decimal(digits).format(value)}°` : "—";
}

export function precip(value) {
  if (!isNumber(value)) return "—";
  return `${decimal(value >= 100 ? 0 : 1).format(value)} مم`;
}

export function millions(value) {
  return isNumber(value) ? `${decimal(2).format(value)} مليون` : "—";
}

export function signed(value, digits = 1) {
  if (!isNumber(value)) return "—";
  const text = decimal(digits).format(Math.abs(value));
  return value > 0 ? `+${text}` : value < 0 ? `−${text}` : text;
}
