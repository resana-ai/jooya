/** The Resana products whose names Jooya shows as a source. */
const PRODUCTS: Record<string, readonly [fa: string, en: string]> = {
  core: ["رسانا", "Resana"],
  fori: ["فوری", "Fori"],
  jaryan: ["جریان", "Jaryan"],
  kadr: ["کادر", "Kadr"],
  niroo: ["نیرو", "Niroo"],
  vitrin: ["ویترین", "Vitrin"],
};

export function productName(id: unknown, locale: string): string {
  return (PRODUCTS[String(id)] ?? PRODUCTS.core!)[locale === "fa" ? 0 : 1];
}
