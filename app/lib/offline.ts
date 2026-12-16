/**
 * The offline copy's words on screen (app/src/components/OfflineStatus.tsx): the data date of the published runs
 * (__GLASSBOX_DATA_DATE__, set at build time by app/scripts/offline-plugin.ts dataDate) and the line shown with no network.
 */
import { longDate } from "./amend.ts";

declare const __GLASSBOX_DATA_DATE__: string | undefined;
export const DATA_DATE: string = typeof __GLASSBOX_DATA_DATE__ !== "undefined" ? __GLASSBOX_DATA_DATE__ : "";
export const OFFLINE_LINE = "No network: this is the copy saved on this device, with the same figures and run IDs as published.";
export const dataDateLine = (d: string): string => (d ? `Data as of ${longDate(d)}.` : "");
