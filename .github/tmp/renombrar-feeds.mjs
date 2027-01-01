// 2027-01-01: tras las bajas de la app, TNT, Warner, Universal Premiere e History
// tienen un solo feed activo; se les quita la coletilla sin tocar identidad ni guía.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import {
  approveLayout,
  buildPresentationOverrides,
  formatCompactJson,
  formatJson,
  normalizeLists,
  validateLayout,
} from "../../site/editor-core.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const LAYOUT = join(ROOT, "data/channel-editor-layout.json");
const PRESENTATION = join(ROOT, "presentation-overrides.json");
const RENAMES = [
  ["PublicDirect.8da65ba545fa9fd2512f9901", "History Latinoamérica", "History"],
  ["PublicDirect.ef0023b214fe77f7918ee36f", "TNT América Latina", "TNT"],
  ["PublicDirect.de3e91d7c885d797352686e1", "Warner Channel Panregional", "Warner Channel"],
  ["PublicDirect.3baff060c4b46b169d34e62e", "Universal Premiere +3", "Universal Premiere"],
];

const layout = JSON.parse(readFileSync(LAYOUT, "utf8"));
for (const [id, oldName, newName] of RENAMES) {
  const row = layout.channels.find((item) => item.tvgId === id);
  if (!row || row.state !== "active" || row.sourceList !== "1.m3u" || row.displayName !== oldName) {
    throw new Error(`estado inesperado para ${id}: ${row?.displayName}/${row?.state}/${row?.sourceList}`);
  }
  row.displayName = newName;
}
const approved = await approveLayout(normalizeLists(layout), "chat");
const problems = validateLayout(approved);
if (problems.length) throw new Error(`layout invalido: ${problems.join(" | ")}`);
writeFileSync(LAYOUT, formatCompactJson(approved), "utf8");
const presentation = buildPresentationOverrides(
  approved,
  JSON.parse(readFileSync(PRESENTATION, "utf8")),
);
writeFileSync(PRESENTATION, formatJson(presentation), "utf8");
const active = approved.channels.filter((item) => item.state === "active" && item.sourceList === "1.m3u");
console.log(`lista1=${active.length}`);
for (const [id, , newName] of RENAMES) {
  const row = active.find((item) => item.tvgId === id);
  console.log(`${row?.number}/${row?.displayName}/${id}`);
  if (row?.displayName !== newName) throw new Error(`no quedo renombrado ${id}`);
}
