// Pedidos de la app (VibeM3U 0.5.90+): la TV deja un JSON en data/app-requests/ y este script lo
// aplica con las mismas funciones del editor web, para que la TV y el editor no puedan divergir.
//
// «trash»: enviar una fila a la papelera (state = "deleted"), igual que el botón Papelera del
// editor. Desde la papelera del editor se recupera o se borra para siempre. Sus respaldos siguen en
// backups.json colgando de esa fila: al recuperarla vuelven con ella.
// «promote-backup» (VibeM3U 0.6.57): uno de sus respaldos pasa a ser la señal del canal.
// «promote-main» (2026-12-08, «si en la app yo elijo una señal a mano, que exista un botón de
// promover a principal»): intercambio, la principal de hoy queda como respaldo en el lugar del que
// sube (no va a la papelera) y `principal_manual` en backups.json hace que la medición diaria la
// respete mientras abra (scripts/backup_ranking.py). Solo con URL fija en ambas.
// «trash-backup» (2026-12-15, «como elimino un backup que es una señal que no corresponde?»): el
// respaldo pasa a `papelera` del canal en backups.json con motivo «quitado en la app»; la medición
// diaria no lo devuelve aunque abra (solo se recupera a mano) y sigue protegido
// (tests/test_respaldos_protegidos.py lo cuenta como respaldo).
// Desde 2026-11-23 el canal conserva su tvg-id y solo cambia la URL (stream-overrides.json): muchas
// guías y logos están amarrados al tvg-id en el runner (Mega «0105» perdió su guía oficial al tomar
// el id del respaldo). Si el respaldo no tiene URL fija (resolutor, token) se usa el método anterior:
// la fila va a la papelera y el respaldo toma su lugar con el mismo número, nombre, grupo, logo y guía.
// Canales del bloque TvVoo de Lista 2 (data/lista2-tvvoo-bloque.m3u, 2026-11-18): no tienen fila en
// el layout; la papelera los anota en data/lista2-tvvoo-papelera.json y
// tools/build_lista2_tvvoo_block.py los deja fuera del bloque.
// Señales nuevas de Lista 2 (data/lista2-nuevas.m3u, tvg-id «Nuevo.…», 2026-12-08): tampoco tienen
// fila; la papelera saca su entrada del bloque y la guarda tal cual en
// data/lista2-nuevas-papelera.m3u, desde donde se recupera copiándola de vuelta.
//
// Uso: node scripts/apply_app_requests.mjs [--root <repo>]
// Escribe los tres documentos del editor, borra los pedidos procesados (válidos o no) e imprime
// un resumen JSON en la última línea para el mensaje del commit.
import { readFileSync, writeFileSync, readdirSync, unlinkSync, existsSync } from "node:fs";
import { join } from "node:path";
import {
  buildPresentationOverrides,
  buildSelectionDocument,
  approveLayout,
  compareRows,
  formatCompactJson,
  formatJson,
  normalizeLists,
  rowKey,
  sanitizeRow,
  setRowState,
  validateLayout,
} from "../site/editor-core.mjs";

export const FILES = {
  layout: "data/channel-editor-layout.json",
  selection: "data/vibem3u-selection.json",
  presentation: "presentation-overrides.json",
};
export const BLOCK_FILES = {
  block: "data/lista2-tvvoo-bloque.m3u",
  trash: "data/lista2-tvvoo-papelera.json",
};
export const NEW_BLOCK_FILES = {
  block: "data/lista2-nuevas.m3u",
  trash: "data/lista2-nuevas-papelera.m3u",
};

/**
 * Saca del bloque de señales nuevas la entrada (#EXTINF + URL) con ese tvg-id.
 * Devuelve { block, entry } o null si no está.
 */
export function removeNewBlockEntry(text, tvgId) {
  const lines = String(text ?? "").split("\n");
  const marker = `tvg-id="${tvgId}"`;
  const index = lines.findIndex((line) => line.startsWith("#EXTINF") && line.includes(marker));
  if (index < 0) return null;
  let end = index + 1;
  while (end < lines.length && lines[end].startsWith("#") && !lines[end].startsWith("#EXTINF")) end++;
  if (end < lines.length && lines[end] && !lines[end].startsWith("#")) end++;
  const entry = lines.slice(index, end);
  return { block: [...lines.slice(0, index), ...lines.slice(end)].join("\n"), entry: entry.join("\n") };
}

/** catalogKey de cada canal del bloque TvVoo (tvg-id «<catalogKey>@TvVoo»). */
export function blockKeys(text) {
  const keys = new Set();
  for (const match of String(text ?? "").matchAll(/^#EXTINF[^\n]*tvg-id="([^"]+)@TvVoo"/gm)) keys.add(match[1]);
  return keys;
}

// Solo cambian al promover un respaldo.
export const PROMOTE_FILES = {
  backups: "backups.json",
  overrides: "epg-overrides.json",
  l2Map: "epg-l2-map.json",
  streams: "stream-overrides.json",
};
export const REQUESTS_DIR = "data/app-requests";
const PLAYLIST = "m3u.m3u";
const EXTERNAL_PLAYLIST = "m3u-externa.m3u";

function directPrincipalUrls(playlist, urls) {
  let pending = null;
  for (const raw of String(playlist ?? "").replace(/^\uFEFF/, "").split(/\r?\n/)) {
    const line = raw.trim();
    if (line.startsWith("#EXTINF")) {
      const head = line.split(",", 1)[0];
      pending = head.includes("x-resolver=") ? null : (head.match(/tvg-id="([^"]*)"/)?.[1] ?? "");
    } else if (line && !line.startsWith("#") && pending) {
      if (/^https?:\/\//.test(line) && !(pending in urls)) urls[pending] = line;
      pending = null;
    }
  }
}

/**
 * tvg-id → URL directa de Lista 1 y Lista 2 (sin resolutor); la fijada en
 * stream-overrides.json manda. Misma regla que `published_principal_urls` de
 * scripts/measure_backup_quality.py.
 */
export function publishedPrincipalUrls(playlist, streams, externalPlaylist = "") {
  const urls = {};
  directPrincipalUrls(playlist, urls);
  directPrincipalUrls(externalPlaylist, urls);
  const fixed = streams?.channels ?? {};
  for (const key of Object.keys(urls)) if (fixed[key]?.url) urls[key] = fixed[key].url;
  return urls;
}
const MAX_REQUEST_BYTES = 4096;

/** Valida un pedido; devuelve {rowKey, name} o un texto de error. */
export function parseRequest(text) {
  if (typeof text !== "string" || text.length > MAX_REQUEST_BYTES) return "pedido demasiado grande";
  let value;
  try {
    value = JSON.parse(text);
  } catch {
    return "JSON inválido";
  }
  if (!value || value.schema !== 1) return "esquema no soportado";
  if (!["trash", "promote-backup", "promote-main", "trash-backup"].includes(value.action)) return `acción no soportada: ${String(value.action)}`;
  const key = typeof value.rowKey === "string" ? value.rowKey.trim() : "";
  if (!/^(m3u:[^\s]{1,512}|provider:(tvvoo|highfly):[^\s]{1,512})$/.test(key)) return "rowKey inválida";
  const name = typeof value.name === "string" ? value.name.replace(/[\u0000-\u001f]/g, " ").trim().slice(0, 120) : "";
  if (value.action === "trash") return { rowKey: key, name };
  const backupTvgId = typeof value.backupTvgId === "string" ? value.backupTvgId.trim() : "";
  if (!key.startsWith("m3u:") || !/^[^\s]{1,512}$/.test(backupTvgId)) return "respaldo inválido";
  if (value.action === "trash-backup") return { rowKey: key, name, backupTvgId, trashBackup: true };
  return { rowKey: key, name, backupTvgId, keepOldMain: value.action === "promote-main" };
}

/** URL que se puede fijar en stream-overrides.json (misma regla que update_m3u.py). */
export function isPersistableStreamUrl(url) {
  let parsed;
  try {
    parsed = new URL(String(url ?? "").trim());
  } catch {
    return false;
  }
  if (!["http:", "https:"].includes(parsed.protocol) || !parsed.host || parsed.search || parsed.hash) return false;
  const lowered = parsed.href.toLowerCase();
  return !["/sunshine/", "access_token=", "token=", "serverkey", "sig=", "signature=", "hdnts=", "expires="]
    .some((marker) => lowered.includes(marker));
}

/** Respaldo sin su copia: el resto queda colgando del mismo canal (sin respaldos, sin entrada). */
function dropBackup(documents, channelId, entry, copy, newId = channelId) {
  const rest = entry.backups.filter((item) => item !== copy);
  // Misma posición en el archivo (diff mínimo); sin más respaldos el canal deja de tener entrada.
  documents.backups.channels = Object.fromEntries(Object.entries(documents.backups.channels).flatMap(([id, value]) => {
    if (id !== channelId) return [[id, value]];
    // Con copias en la papelera (sin señal 7 días, 2026-12-08) la entrada se conserva.
    return rest.length || entry.papelera?.length
      ? [[newId, { ...entry, source_name: copy.source_name, principal_quality: copy.quality, backups: rest }]] : [];
  }));
  documents.backups.updated = new Date().toISOString().slice(0, 10);
}

/**
 * Promueve el respaldo: fija su URL en el mismo canal o, sin URL fija, cambia la fila en `layout` y
 * mueve guía y respaldos en `documents`. Devuelve un texto si no se puede, sin haber tocado nada;
 * si no, {stream: tvg-id} cuando quedó fijada la URL.
 */
function promoteBackup(layout, documents, row, backupTvgId) {
  const oldId = row.tvgId;
  const entry = documents.backups?.channels?.[oldId];
  const copy = entry?.backups?.find((item) => item.tvg_id === backupTvgId);
  if (!copy) return `${backupTvgId} no es respaldo de ${oldId}`;
  if (documents.streams && isPersistableStreamUrl(copy.url)) {
    // Mismo canal, otra señal: guía, logo, número y favoritos no se mueven.
    const channels = (documents.streams.channels ??= {});
    channels[oldId] = { url: copy.url.trim(), reason: `respaldo promovido desde la app: ${backupTvgId}` };
    dropBackup(documents, oldId, entry, copy);
    return { stream: oldId };
  }
  const next = layout.channels.find((item) => item.kind === "m3u" && item.tvgId === backupTvgId);
  if (!next || next.state !== "deleted") return `el respaldo ${backupTvgId} no tiene fila disponible`;

  Object.assign(next, { state: "active", sourceList: row.sourceList, group: row.group,
    displayName: row.displayName ?? row.name, order: row.order - 0.5 });
  for (const field of ["logoPath", "logoOverride", "country"]) {
    if (row[field] !== undefined) next[field] = row[field];
  }
  if (row.trial) next.trial = true;
  else delete next.trial;
  row.state = "deleted";

  for (const table of [documents.overrides?.channels, documents.l2Map?.channels]) {
    if (table && oldId in table) {
      table[backupTvgId] = table[oldId];
      delete table[oldId];
    }
  }
  if (Number.isInteger(documents.l2Map?.count)) documents.l2Map.count = Object.keys(documents.l2Map.channels).length;

  const infoLine = documents.presentation.info_lines?.[oldId];
  if (infoLine) documents.presentation.info_lines[backupTvgId] = infoLine.replace(`tvg-id="${oldId}"`, `tvg-id="${backupTvgId}"`);

  dropBackup(documents, oldId, entry, copy, backupTvgId);
  return {};
}

/**
 * «Promover a principal» desde el selector de la app: intercambia la URL de la principal con la del
 * respaldo y marca `principal_manual`. Devuelve un texto si no se puede, sin haber tocado nada.
 */
export function promoteMain(documents, row, backupTvgId, today) {
  const id = row.tvgId;
  const entry = documents.backups?.channels?.[id];
  const copy = entry?.backups?.find((item) => item.tvg_id === backupTvgId);
  if (!copy) return `${backupTvgId} no es respaldo de ${id}`;
  const principalUrl = String(documents.principalUrls?.[id] ?? "").trim();
  if (!isPersistableStreamUrl(principalUrl)) return `la principal de ${id} no tiene URL fija`;
  if (!isPersistableStreamUrl(copy.url)) return `el respaldo ${backupTvgId} no tiene URL fija`;
  const newUrl = copy.url.trim();
  // Igual que _swap del ranking: la principal de hoy toma el lugar (y la medición) de la copia.
  copy.url = principalUrl;
  [copy.quality, entry.principal_quality] = [entry.principal_quality, copy.quality];
  if ("source_name" in entry && "source_name" in copy) {
    [copy.source_name, entry.source_name] = [entry.source_name, copy.source_name];
  }
  for (const field of ["quality", "source_name"]) if (copy[field] === undefined) delete copy[field];
  if (entry.principal_quality === undefined) delete entry.principal_quality;
  entry.principal_manual = { url: newUrl, desde: today };
  delete entry.candidata;
  documents.backups.updated = today;
  (documents.streams.channels ??= {})[id] = {
    url: newUrl, reason: `principal elegida en la app ${today} (antes en ${backupTvgId})`,
  };
  return { stream: id };
}

/** Motivo de papelera que la medición diaria no revierte (scripts/backup_ranking.py). */
export const TRASH_MANUAL = "quitado en la app";

/**
 * «Quitar este respaldo» desde el selector de la app: la copia pasa a `papelera` del canal.
 * Devuelve un texto si no se puede, sin haber tocado nada.
 */
export function trashBackup(documents, row, backupTvgId, today) {
  const id = row.tvgId;
  const entry = documents.backups?.channels?.[id];
  const copy = entry?.backups?.find((item) => item.tvg_id === backupTvgId);
  if (!copy) {
    return entry?.papelera?.some((item) => item.tvg_id === backupTvgId)
      ? `${backupTvgId} ya estaba en la papelera de ${id}` : `${backupTvgId} no es respaldo de ${id}`;
  }
  entry.backups = entry.backups.filter((item) => item !== copy);
  entry.papelera = [...(entry.papelera ?? []), { ...copy, papelera_desde: today, papelera_motivo: TRASH_MANUAL }];
  documents.backups.updated = today;
  return { trashedBackup: backupTvgId };
}

/** El mismo documento que publica el editor web (layoutDocument). */
export function editorLayoutDocument(layout) {
  // Igual que el editor: Lista 1 y luego Lista 2, numeradas sin huecos (2026-10-18).
  return normalizeLists({
    schemaVersion: 1,
    excludedM3u: [...new Set(layout.excludedM3u ?? [])].sort((a, b) => a.localeCompare(b)),
    channels: layout.channels.map(sanitizeRow).sort(compareRows),
  });
}

/** Aplica los pedidos a los documentos; no toca el disco. */
export async function applyRequests(documents, requests) {
  // Copias: un pedido omitido no deja nada a medias.
  documents = structuredClone(documents);
  let layout = documents.layout;
  const applied = [];
  const skipped = [];
  for (const request of requests) {
    const parsed = parseRequest(request.text);
    if (typeof parsed === "string") {
      skipped.push({ file: request.file, reason: parsed });
      continue;
    }
    const row = layout.channels.find((item) => rowKey(item) === parsed.rowKey);
    const blockKey = parsed.rowKey.startsWith("provider:tvvoo:") ? parsed.rowKey.slice("provider:tvvoo:".length) : "";
    if (!row && blockKey && !parsed.backupTvgId && documents.blockKeys?.has(blockKey)) {
      const trash = (documents.blockTrash ??= { canales: [] });
      if (trash.canales.includes(blockKey)) {
        skipped.push({ file: request.file, reason: `${parsed.name || blockKey} ya estaba en la papelera` });
        continue;
      }
      trash.canales = [...trash.canales, blockKey].sort();
      applied.push({ rowKey: parsed.rowKey, name: parsed.name || blockKey, number: null, block: true });
      continue;
    }
    const newBlockId = !row && !parsed.backupTvgId && parsed.rowKey.startsWith("m3u:")
      ? parsed.rowKey.slice("m3u:".length) : "";
    if (newBlockId && typeof documents.newBlock === "string") {
      const removed = removeNewBlockEntry(documents.newBlock, newBlockId);
      if (removed) {
        documents.newBlock = removed.block;
        const trash = String(documents.newBlockTrash ?? "").replace(/\n*$/, "");
        documents.newBlockTrash = `${trash || "#EXTM3U"}\n${removed.entry}\n`;
        applied.push({ rowKey: parsed.rowKey, name: parsed.name || newBlockId, number: null, block: true, newBlock: true });
        continue;
      }
      if (String(documents.newBlockTrash ?? "").includes(`tvg-id="${newBlockId}"`)) {
        skipped.push({ file: request.file, reason: `${parsed.name || newBlockId} ya estaba en la papelera` });
        continue;
      }
    }
    if (!row) {
      skipped.push({ file: request.file, reason: `no existe ${parsed.rowKey}` });
      continue;
    }
    if (row.state === "deleted") {
      skipped.push({ file: request.file, reason: `${row.name || parsed.rowKey} ya estaba en la papelera` });
      continue;
    }
    const name = row.displayName || row.name || parsed.name;
    if (parsed.backupTvgId) {
      const today = new Date().toISOString().slice(0, 10);
      const outcome = parsed.trashBackup
        ? trashBackup(documents, row, parsed.backupTvgId, today)
        : parsed.keepOldMain
        ? promoteMain(documents, row, parsed.backupTvgId, today)
        : promoteBackup(layout, documents, row, parsed.backupTvgId);
      if (typeof outcome === "string") {
        skipped.push({ file: request.file, reason: outcome });
        continue;
      }
      applied.push({ rowKey: parsed.rowKey, name, number: row.number,
        ...(parsed.trashBackup ? {} : { promoted: parsed.backupTvgId }), ...outcome });
      continue;
    }
    layout = setRowState(layout, parsed.rowKey, "deleted");
    applied.push({ rowKey: parsed.rowKey, name, number: row.number });
  }
  const finalLayout = editorLayoutDocument(layout);
  const problems = validateLayout(finalLayout);
  if (problems.length) throw new Error(`El catálogo quedaría inválido: ${problems.join(" | ")}`);
  return {
    applied,
    skipped,
    blockTrash: documents.blockTrash,
    newBlock: documents.newBlock,
    newBlockTrash: documents.newBlockTrash,
    layout: finalLayout,
    presentation: buildPresentationOverrides(finalLayout, documents.presentation),
    backups: documents.backups,
    overrides: documents.overrides,
    l2Map: documents.l2Map,
    streams: documents.streams,
    selection: applied.some((item) => !item.block)
      ? await buildSelectionDocument(finalLayout, documents.selection)
      : documents.selection,
  };
}

async function main() {
  const rootIndex = process.argv.indexOf("--root");
  const root = rootIndex > 0 ? process.argv[rootIndex + 1] : process.cwd();
  const dir = join(root, REQUESTS_DIR);
  const files = existsSync(dir)
    ? readdirSync(dir).filter((name) => name.endsWith(".json")).sort()
    : [];
  if (!files.length) {
    console.log(JSON.stringify({ applied: [], skipped: [], files: 0 }));
    return;
  }
  const read = (path) => JSON.parse(readFileSync(join(root, path), "utf8"));
  const documents = { layout: read(FILES.layout), selection: read(FILES.selection), presentation: read(FILES.presentation),
    backups: read(PROMOTE_FILES.backups), overrides: read(PROMOTE_FILES.overrides), l2Map: read(PROMOTE_FILES.l2Map),
    streams: existsSync(join(root, PROMOTE_FILES.streams)) ? read(PROMOTE_FILES.streams) : { schema: 1, channels: {} } };
  documents.principalUrls = publishedPrincipalUrls(
    existsSync(join(root, PLAYLIST)) ? readFileSync(join(root, PLAYLIST), "utf8") : "",
    documents.streams,
    existsSync(join(root, EXTERNAL_PLAYLIST)) ? readFileSync(join(root, EXTERNAL_PLAYLIST), "utf8") : "");
  const blockPath = join(root, BLOCK_FILES.block);
  documents.blockKeys = existsSync(blockPath) ? blockKeys(readFileSync(blockPath, "utf8")) : new Set();
  const trashPath = join(root, BLOCK_FILES.trash);
  documents.blockTrash = existsSync(trashPath) ? JSON.parse(readFileSync(trashPath, "utf8")) : { canales: [] };
  const newBlockPath = join(root, NEW_BLOCK_FILES.block);
  if (existsSync(newBlockPath)) documents.newBlock = readFileSync(newBlockPath, "utf8");
  const newTrashPath = join(root, NEW_BLOCK_FILES.trash);
  documents.newBlockTrash = existsSync(newTrashPath) ? readFileSync(newTrashPath, "utf8") : "";
  const requests = files.map((file) => ({ file, text: readFileSync(join(dir, file), "utf8") }));
  const result = await applyRequests(documents, requests);
  if (result.applied.some((item) => item.newBlock)) {
    writeFileSync(newBlockPath, result.newBlock);
    writeFileSync(newTrashPath, result.newBlockTrash);
  }
  if (result.applied.some((item) => item.block && !item.newBlock)) {
    writeFileSync(trashPath, formatJson({
      motivo: "Canales del bloque TvVoo de Lista 2 enviados a la papelera desde la app.",
      ...result.blockTrash,
    }));
  }
  if (result.applied.some((item) => !item.block)) {
    // Pedido del usuario desde su TV: se sella igual que una publicación del editor.
    // Layout compacto (VibeM3U rechaza más de 8 MB; ver formatCompactJson).
    writeFileSync(join(root, FILES.layout), formatCompactJson(await approveLayout(result.layout, "app")));
    writeFileSync(join(root, FILES.presentation), formatJson(result.presentation));
    writeFileSync(join(root, FILES.selection), formatJson(result.selection));
  }
  if (result.applied.some((item) => item.promoted || item.trashedBackup)) {
    const json = (value) => `${JSON.stringify(value, null, 2)}\n`;
    // backups.json va en CRLF (lo escriben así los scripts de Python).
    writeFileSync(join(root, PROMOTE_FILES.backups), json(result.backups).replace(/\n/g, "\r\n"));
    writeFileSync(join(root, PROMOTE_FILES.overrides), json(result.overrides));
    writeFileSync(join(root, PROMOTE_FILES.l2Map), json(result.l2Map));
    writeFileSync(join(root, PROMOTE_FILES.streams), json(result.streams));
  }
  for (const file of files) unlinkSync(join(dir, file));
  for (const item of result.applied) {
    const promoted = item.promoted ? ` → principal: ${item.promoted}`
      : item.trashedBackup ? ` → respaldo a la papelera: ${item.trashedBackup}` : "";
    console.error(`Papelera: ${item.number ?? "-"} ${item.name} (${item.rowKey})${promoted}`);
  }
  for (const item of result.skipped) console.error(`Omitido ${item.file}: ${item.reason}`);
  console.log(JSON.stringify({ applied: result.applied, skipped: result.skipped, files: files.length }));
}

if (import.meta.url === `file://${process.argv[1]}` || process.argv[1]?.endsWith("apply_app_requests.mjs")) {
  main().catch((error) => {
    console.error(error.message);
    process.exit(1);
  });
}
