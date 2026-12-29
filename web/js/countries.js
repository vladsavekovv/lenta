// The countries Out Now fetches (1.32.0: the USA, Canada and Europe), by their ISO code, in English.
// Written out rather than asked of Intl.DisplayNames, which the 2017–2022 televisions have not got.
export const COUNTRY_NAMES = {
  US: 'USA', CA: 'Canada', AD: 'Andorra', AL: 'Albania', AT: 'Austria', BA: 'Bosnia and Herzegovina',
  BE: 'Belgium', BG: 'Bulgaria', CH: 'Switzerland', CY: 'Cyprus', CZ: 'Czechia', DE: 'Germany', DK: 'Denmark',
  EE: 'Estonia', ES: 'Spain', FI: 'Finland', FR: 'France', GB: 'United Kingdom', GR: 'Greece', HR: 'Croatia',
  HU: 'Hungary', IE: 'Ireland', IS: 'Iceland', IT: 'Italy', LI: 'Liechtenstein', LT: 'Lithuania',
  LU: 'Luxembourg', LV: 'Latvia', MC: 'Monaco', ME: 'Montenegro', MK: 'North Macedonia', MT: 'Malta',
  NL: 'Netherlands', NO: 'Norway', PL: 'Poland', PT: 'Portugal', RO: 'Romania', RS: 'Serbia', SE: 'Sweden',
  SI: 'Slovenia', SK: 'Slovakia', SM: 'San Marino', VA: 'Vatican', XK: 'Kosovo',
};
export const countryName = (code) => COUNTRY_NAMES[code] || code;
