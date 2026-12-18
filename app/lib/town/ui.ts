/**
 * The town page's controls and messages in English and Spanish (D-540), and the page address it shares. The address
 * keeps the town, bill and language after "#", the part of an address a browser never sends to a server.
 */
import type { Lang } from "./text.ts";
import { TOWN_BILLS, type TownBill } from "./data.ts";

export const UI = {
  en: {
    pageTitle: "What it means for my town",
    intro: "See what a Pennsylvania housing bill would mean for your town. Type your town or your address.",
    searchLabel: "Your town or address",
    placeholder: "For example: Ambler, or your full address",
    find: "Find my town",
    billLegend: "Bill",
    statewide: "Show all of Pennsylvania",
    notFound: "We could not find a Pennsylvania town in what you typed. Try the town name, or pick it below.",
    zipCounties: (names: string) => `Your ZIP code is in ${names}. Pick your town:`,
    pickOne: "More than one town has that name. Pick yours:",
    pick: "Pick your town",
    mailTown: "The town in a mailing address is not always the town you live in. Check your tax bill. If it names a different township or borough, pick it here:",
    zipNote: "We match ZIP codes to Census ZIP code areas, which are close to, but not the same as, ZIP codes.",
    readAloud: "Read aloud",
    stop: "Stop",
    noVoice: "This device has no reading voice for this language, so read aloud is off. Glassbox uses only voices on your device, so nothing is sent.",
    print: "Print the handout",
    seeHandout: "See the handout",
    hideHandout: "Hide the handout",
    qrLabel: "QR code for this page",
    qrCaption: "Scan to open this page:",
    other: "En español",
    otherHref: "es" as Lang,
    sources: "Where these numbers come from",
    loading: "Loading the town data on this device...",
    error: "The town data did not load:",
    handoutTitle: "Housing bill handout",
    handoutFoot: "Glassbox Housing. An open model of housing bills. Every number can be traced to its source.",
    pennsylvaniaOnly: "Town handouts are for Pennsylvania bills.",
    otherStates: "For a town in any other state, use Find on the front page, which works in every state and DC.",
    otherStatesLink: "Open the front page",
    otherStateLine: (name: string) => `Town handouts are for Pennsylvania bills, so this page does not answer for ${name}. To find your town in ${name}, open the front page for ${name} and use its Find button: it finds every county, city and town in ${name}, with its district's figure.`,
    otherStateLink: (name: string) => `Find your town in ${name}`,
    paLink: "Pennsylvania town handouts",
  },
  es: {
    pageTitle: "Qué significa para mi pueblo",
    intro: "Vea lo que un proyecto de ley de vivienda de Pennsylvania significaría para su pueblo. Escriba su pueblo o su dirección.",
    searchLabel: "Su pueblo o dirección",
    placeholder: "Por ejemplo: Ambler, o su dirección completa",
    find: "Buscar mi pueblo",
    billLegend: "Proyecto de ley",
    statewide: "Ver todo Pennsylvania",
    notFound: "No encontramos un pueblo de Pennsylvania en lo que escribió. Escriba el nombre del pueblo o elíjalo abajo.",
    zipCounties: (names: string) => `Su código postal está en ${names}. Elija su pueblo:`,
    pickOne: "Hay más de un pueblo con ese nombre. Elija el suyo:",
    pick: "Elija su pueblo",
    mailTown: "El pueblo de una dirección postal no siempre es el pueblo donde usted vive. Revise su factura de impuestos. Si dice otro municipio, elíjalo aquí:",
    zipNote: "Comparamos los códigos postales con las áreas de código postal del Censo, que se parecen, pero no son iguales, a los códigos postales.",
    readAloud: "Leer en voz alta",
    stop: "Parar",
    noVoice: "Este aparato no tiene una voz de lectura para este idioma, así que leer en voz alta no está disponible. Glassbox solo usa voces de su aparato, así que no se envía nada.",
    print: "Imprimir la hoja",
    seeHandout: "Ver la hoja",
    hideHandout: "Ocultar la hoja",
    qrLabel: "Código QR de esta página",
    qrCaption: "Escanee para abrir esta página:",
    other: "In English",
    otherHref: "en" as Lang,
    sources: "De dónde vienen estas cifras",
    loading: "Cargando los datos de los pueblos en este aparato...",
    error: "Los datos de los pueblos no se cargaron:",
    handoutTitle: "Hoja informativa sobre un proyecto de ley de vivienda",
    handoutFoot: "Glassbox Housing. Un modelo abierto de proyectos de ley de vivienda. Cada cifra se puede rastrear hasta su fuente.",
    pennsylvaniaOnly: "Las hojas informativas son para proyectos de ley de Pennsylvania.",
    otherStates: "Para un pueblo de otro estado, use Buscar en la página principal, que funciona en todos los estados y en DC.",
    otherStatesLink: "Abrir la página principal",
    otherStateLine: (name: string) => `Las hojas informativas son para proyectos de ley de Pennsylvania, así que esta página no responde para ${name}. Para buscar su pueblo en ${name}, abra la página principal de ${name} y use su botón de búsqueda: encuentra cada condado, ciudad y pueblo de ${name}, con la cifra de su distrito.`,
    otherStateLink: (name: string) => `Buscar su pueblo en ${name}`,
    paLink: "Hojas informativas de Pennsylvania",
  },
} as const;

export interface TownState { town: string | null; bill: TownBill; lang: Lang }
export const DEFAULT_STATE: TownState = { town: null, bill: "hb2186", lang: "en" };

/** Reads "#town=4209100156&bill=hb2186&lang=es" (any part may be missing). */
export function parseTownHash(hash: string): TownState {
  const p = new URLSearchParams(hash.replace(/^#/, ""));
  const town = p.get("town");
  const bill = p.get("bill") as TownBill | null;
  return {
    town: town && /^\d{10}$/.test(town) ? town : null,
    bill: bill && TOWN_BILLS.includes(bill) ? bill : DEFAULT_STATE.bill,
    lang: p.get("lang") === "es" ? "es" : "en",
  };
}
export function townHash(s: TownState): string {
  const p = new URLSearchParams();
  if (s.town) p.set("town", s.town);
  p.set("bill", s.bill);
  if (s.lang !== "en") p.set("lang", s.lang);
  return `#${p.toString()}`;
}
