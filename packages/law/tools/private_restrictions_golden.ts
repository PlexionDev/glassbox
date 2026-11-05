/**
 * Writes fixtures/private_restrictions/pa_private_restrictions_golden.json from the committed clause fixture
 * (Part A, E-185, D-317), and the same findings as a document for the eligible-lot stack outside the package
 * (validation/parta/private_restrictions_override.json; the model side reads documents, never the package).
 * Usage: node packages/law/tools/private_restrictions_golden.ts
 */
import { readFileSync, writeFileSync } from "node:fs";
import { checkPaBills, SPEC } from "../src/private_restrictions.ts";

const dir = new URL("../fixtures/private_restrictions/", import.meta.url);
const fx = JSON.parse(readFileSync(new URL("pa_bill_clauses.json", dir), "utf8"));
const golden = { category: SPEC.id, snapshot_date: fx.snapshot_date, source: "fixtures/private_restrictions/pa_bill_clauses.json", findings: checkPaBills(fx.clauses) };
writeFileSync(new URL("pa_private_restrictions_golden.json", dir), JSON.stringify(golden, null, 1) + "\n");
writeFileSync(new URL("../../../validation/parta/private_restrictions_override.json", import.meta.url), JSON.stringify(golden, null, 1) + "\n");
