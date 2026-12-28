import test from "node:test";
import assert from "node:assert/strict";
import { webcrypto } from "node:crypto";
import { applyRequests, parseRequest, publishedPrincipalUrls, removeNewBlockEntry } from "../scripts/apply_app_requests.mjs";

if (!globalThis.crypto) globalThis.crypto = webcrypto;

function documents() {
  return {
    layout: {
      schemaVersion: 1,
      excludedM3u: [],
      channels: [
        { kind: "m3u", tvgId: "0104", name: "TVN", group: "Nacionales", sourceList: "1.m3u", order: 1, number: 1, state: "active" },
        { kind: "m3u", tvgId: "0105", name: "Mega", group: "Nacionales", sourceList: "1.m3u", order: 2, number: 2, state: "active" },
        { kind: "provider", sourceList: "1.m3u", provider: "tvvoo", catalogKey: "spain|vavoo_EUROSPORT%202%7Cgroup%3Aes",
          providerResourceId: "spain|vavoo_EUROSPORT%202%7Cgroup%3Aes", identityState: "canonical",
          name: "EUROSPORT 2", group: "España", order: 3, number: 3, state: "active" },
      ],
    },
    selection: { schemaVersion: 1, source: "vibem3u-android", sources: [] },
    presentation: { schema: 1, orders: { "m3u.m3u": ["0104", "0105"], "1.m3u": ["0104", "0105"] }, logos: {}, names: {} },
  };
}

const request = (rowKey, extra = {}) => JSON.stringify({ schema: 1, action: "trash", rowKey, name: "x", ...extra });

test("un pedido de papelera deja la fila en «deleted» igual que el editor", async () => {
  const result = await applyRequests(documents(), [{ file: "a.json", text: request("m3u:0104") }]);
  assert.equal(result.applied.length, 1);
  const tvn = result.layout.channels.find((row) => row.tvgId === "0104");
  assert.equal(tvn.state, "deleted");
  assert.equal(tvn.number, 1, "el número del canal no cambia");
  // Desde 2026-10-18 las filas TvVoo/Highfly también van en el orden de su lista.
  assert.deepEqual(result.presentation.orders["m3u.m3u"], ["0105", "spain|vavoo_EUROSPORT%202%7Cgroup%3Aes"]);
  assert.deepEqual(result.presentation.orders["1.m3u"], ["0105", "spain|vavoo_EUROSPORT%202%7Cgroup%3Aes"]);
  assert.ok(result.presentation.excluded_m3u.includes("0104"));
});

test("también sirve para filas TvVoo y Highfly por su catalogKey", async () => {
  const key = "provider:tvvoo:spain|vavoo_EUROSPORT%202%7Cgroup%3Aes";
  const result = await applyRequests(documents(), [{ file: "a.json", text: request(key) }]);
  assert.equal(result.layout.channels.find((row) => row.kind === "provider").state, "deleted");
  assert.equal(result.selection.sources.find((source) => source.provider === "tvvoo").channels.length, 0);
});

test("pedidos inválidos, repetidos o de filas inexistentes se omiten sin tocar nada", async () => {
  const result = await applyRequests(documents(), [
    { file: "a.json", text: "{no es json" },
    { file: "b.json", text: JSON.stringify({ schema: 1, action: "delete-forever", rowKey: "m3u:0104" }) },
    { file: "c.json", text: request("m3u:no-existe") },
    { file: "d.json", text: request("m3u:0105") },
    { file: "e.json", text: request("m3u:0105") },
  ]);
  assert.equal(result.applied.length, 1);
  assert.equal(result.skipped.length, 4);
  assert.equal(result.layout.channels.find((row) => row.tvgId === "0104").state, "active");
});

test("parseRequest rechaza claves con formato ajeno al editor", () => {
  assert.equal(typeof parseRequest(request("tvvoo:x")), "string");
  assert.equal(typeof parseRequest(request("provider:desconocido:x")), "string");
  assert.deepEqual(parseRequest(request("m3u:0104")), { rowKey: "m3u:0104", name: "x" });
});

test("publicar desde el editor conserva las bajas hechas en la app mientras estaba abierto", async () => {
  const { mergeRemoteDeletions } = await import("../site/editor-core.mjs");
  const original = documents().layout;
  const local = structuredClone(original);
  local.channels[1].displayName = "Mega HD"; // edición del editor en otra fila
  local.channels[2].state = "hidden"; // el editor decidió otra cosa para EUROSPORT 2
  local.channels.push({ kind: "m3u", tvgId: "0200", name: "Nuevo", group: "x", sourceList: "1.m3u",
    order: 4, number: 4, state: "active" });
  const { layout: remote } = await applyRequests(documents(), [
    { file: "a.json", text: request("m3u:0104") },
    { file: "b.json", text: request("provider:tvvoo:spain|vavoo_EUROSPORT%202%7Cgroup%3Aes") },
  ]);
  remote.channels.push({ ...local.channels[3], state: "deleted" });
  const { layout, applied } = mergeRemoteDeletions(original, local, remote);
  const state = (id) => layout.channels.find((row) => (row.tvgId ?? row.catalogKey).startsWith(id)).state;
  assert.deepEqual(applied, ["TVN"]);
  assert.equal(state("0104"), "deleted");
  assert.equal(state("spain"), "hidden", "lo decidido en esta sesión gana");
  assert.equal(state("0200"), "active", "una fila nueva del editor no se toca");
  assert.equal(layout.channels.find((row) => row.tvgId === "0105").displayName, "Mega HD");
  assert.equal(layout.channels.find((row) => row.tvgId === "0104").number, 1);
});

test("el sello del layout coincide con el de las pruebas Python y se renueva al publicar", async () => {
  const { approveLayout, layoutApprovalDigest } = await import("../site/editor-core.mjs");
  const fixture = {
    schemaVersion: 1,
    excludedM3u: ["PublicDirect.x"],
    channels: [{ kind: "m3u", tvgId: "0104", name: "TVN «HD» ñandú | 24/7", group: "Nacionales",
      sourceList: "1.m3u", order: 1, number: 1, state: "deleted" }],
  };
  const digest = "002cce3d08ee144e979dbb8bed8f1fe3959af44aaf0d6c60eb05574d2020bf4a";
  assert.equal(await layoutApprovalDigest(fixture), digest);
  const stale = { ...fixture, approval: { source: "app", sha256: "viejo" } };
  assert.deepEqual((await approveLayout(stale, "editor")).approval, { source: "editor", sha256: digest });
});

function promoteDocuments() {
  const base = documents();
  base.layout.channels = [
    { kind: "m3u", tvgId: "L1", name: "Fuente", displayName: "Cine", group: "Cine", sourceList: "1.m3u", order: 1, number: 1, state: "active" },
    { kind: "m3u", tvgId: "P", name: "Fuente P", displayName: "Canal", group: "Películas", sourceList: "2.m3u", logoPath: "logos/p.png", trial: true, order: 2, number: 2, state: "active" },
    { kind: "m3u", tvgId: "Z", name: "Otro", group: "Noticias", sourceList: "2.m3u", order: 3, number: 3, state: "active" },
    { kind: "m3u", tvgId: "B1", name: "Fuente B1", group: "Misceláneos", sourceList: "2.m3u", logoPath: "logos/b.png", order: 4, number: 4, state: "deleted" },
    { kind: "m3u", tvgId: "B2", name: "Fuente B2", group: "Misceláneos", sourceList: "2.m3u", order: 5, number: 5, state: "deleted" },
  ];
  base.presentation = { schema: 1, orders: {}, logos: {}, names: {}, info_lines: { P: '#EXTINF:-1 tvg-id="P",Canal' } };
  base.backups = { schema: 1, updated: "2026-01-01", channels: {
    A: { display_name: "A", backups: [] },
    P: { display_name: "Canal", list: "Lista 2", number: 2, source_name: "Fuente P", guide: { source: "g", source_id: "1" },
      principal_quality: { kbps: 100 }, backups: [
        { tvg_id: "B1", source_name: "Fuente B1", quality: { kbps: 300 } },
        { tvg_id: "B2", source_name: "Fuente B2", quality: { kbps: 200 } },
      ] },
    C: { display_name: "C", backups: [] },
  } };
  base.overrides = { channels: { P: { source: "g", source_id: "1" }, B1: { source: "vieja", source_id: "9" } } };
  base.l2Map = { count: 1, channels: { P: { source: "g", source_id: "1" } } };
  return base;
}
const promote = (rowKey, backupTvgId) => JSON.stringify({ schema: 1, action: "promote-backup", rowKey, name: "x", backupTvgId });

test("promover un respaldo: la señal va a la papelera y el respaldo toma su lugar", async () => {
  const result = await applyRequests(promoteDocuments(), [{ file: "a.json", text: promote("m3u:P", "B1") }]);
  assert.equal(result.skipped.length, 0);
  assert.equal(result.applied[0].promoted, "B1");
  const row = (id) => result.layout.channels.find((item) => item.tvgId === id);
  assert.equal(row("P").state, "deleted");
  assert.equal(row("B1").state, "active");
  assert.equal(row("B1").number, 2, "conserva el número");
  assert.equal(row("Z").number, 3, "los demás no se corren");
  assert.equal(row("B1").displayName, "Canal");
  assert.equal(row("B1").group, "Películas");
  assert.equal(row("B1").logoPath, "logos/p.png");
  assert.equal(row("B1").trial, true);
  assert.equal(row("B2").state, "deleted", "el otro respaldo sigue siendo respaldo");
  assert.deepEqual(Object.keys(result.backups.channels), ["A", "B1", "C"], "misma posición en el archivo");
  const entry = result.backups.channels.B1;
  assert.deepEqual(entry.backups.map((item) => item.tvg_id), ["B2"], "la señal anterior no queda de respaldo");
  assert.equal(entry.source_name, "Fuente B1");
  assert.equal(entry.principal_quality.kbps, 300);
  assert.deepEqual(entry.guide, { source: "g", source_id: "1" });
  assert.deepEqual(result.overrides.channels, { B1: { source: "g", source_id: "1" } }, "la guía sigue al canal");
  assert.deepEqual(result.l2Map.channels, { B1: { source: "g", source_id: "1" } });
  assert.equal(result.presentation.info_lines.B1, '#EXTINF:-1 tvg-id="B1",Canal');
  assert.ok(result.presentation.excluded_m3u.includes("P"));
  assert.ok(!result.presentation.excluded_m3u.includes("B1"));
});

test("promover el último respaldo deja el canal sin entrada de respaldos", async () => {
  const base = promoteDocuments();
  base.backups.channels.P.backups.pop();
  const result = await applyRequests(base, [{ file: "a.json", text: promote("m3u:P", "B1") }]);
  assert.equal(result.applied.length, 1);
  assert.deepEqual(Object.keys(result.backups.channels), ["A", "C"]);
});

test("un respaldo ajeno o sin fila se omite sin tocar nada", async () => {
  const base = promoteDocuments();
  base.backups.channels.P.backups.push({ tvg_id: "SIN-FILA", quality: {} });
  const result = await applyRequests(base, [
    { file: "a.json", text: promote("m3u:P", "Z") },
    { file: "b.json", text: promote("m3u:P", "SIN-FILA") },
    { file: "c.json", text: promote("m3u:Z", "B1") },
  ]);
  assert.equal(result.applied.length, 0);
  assert.equal(result.skipped.length, 3);
  assert.equal(result.layout.channels.find((item) => item.tvgId === "P").state, "active");
  assert.ok("P" in result.backups.channels);
});

test("parseRequest exige un respaldo válido para promover y solo en filas M3U", () => {
  assert.equal(parseRequest(promote("provider:tvvoo:x", "B1")), "respaldo inválido");
  assert.equal(parseRequest(promote("m3u:P", "con espacio")), "respaldo inválido");
  assert.equal(parseRequest(JSON.stringify({ schema: 1, action: "promote-backup", rowKey: "m3u:P" })), "respaldo inválido");
  assert.deepEqual(parseRequest(promote("m3u:P", "B1")), { rowKey: "m3u:P", name: "x", backupTvgId: "B1", keepOldMain: false });
});

test("la papelera de un canal del bloque TvVoo de Lista 2 lo anota sin tocar el layout", async () => {
  const key = "unitedkingdom|vavoo_4MUSIC%7Cgroup%3Auk";
  const docs = documents();
  docs.blockKeys = new Set([key]);
  docs.blockTrash = { canales: [] };
  const before = JSON.stringify(docs.layout);
  const result = await applyRequests(docs, [{ file: "a.json", text: request(`provider:tvvoo:${key}`) }]);
  assert.equal(result.applied.length, 1);
  assert.equal(result.applied[0].block, true);
  assert.deepEqual(result.blockTrash.canales, [key]);
  assert.equal(JSON.stringify(docs.layout), before);
  const again = await applyRequests({ ...docs, blockTrash: result.blockTrash },
    [{ file: "b.json", text: request(`provider:tvvoo:${key}`) }]);
  assert.equal(again.applied.length, 0);
  assert.match(again.skipped[0].reason, /papelera/);
});

test("respaldo con URL fija: el canal conserva su tvg-id y solo cambia la señal", async () => {
  const base = promoteDocuments();
  base.streams = { schema: 1, channels: { OTRO: { url: "http://x/y.m3u8" } } };
  base.backups.channels.P.backups[0].url = "http://45.0.0.1:8000/play/a06s/index.m3u8";
  const result = await applyRequests(base, [{ file: "a.json", text: promote("m3u:P", "B1") }]);
  assert.equal(result.applied[0].stream, "P");
  const row = (id) => result.layout.channels.find((item) => item.tvgId === id);
  assert.equal(row("P").state, "active", "la fila sigue siendo el canal");
  assert.equal(row("B1").state, "deleted");
  assert.equal(result.streams.channels.P.url, "http://45.0.0.1:8000/play/a06s/index.m3u8");
  assert.ok(result.streams.channels.OTRO, "no toca otras señales fijadas");
  assert.deepEqual(result.overrides.channels.P, { source: "g", source_id: "1" }, "la guía no se mueve");
  assert.deepEqual(Object.keys(result.backups.channels), ["A", "P", "C"]);
  assert.deepEqual(result.backups.channels.P.backups.map((item) => item.tvg_id), ["B2"]);
  assert.equal(result.backups.channels.P.principal_quality.kbps, 300);
});

test("respaldo con URL firmada: se usa el cambio de fila", async () => {
  const base = promoteDocuments();
  base.streams = { schema: 1, channels: {} };
  base.backups.channels.P.backups[0].url = "https://cdn/x.m3u8?token=abc";
  const result = await applyRequests(base, [{ file: "a.json", text: promote("m3u:P", "B1") }]);
  assert.equal(result.applied[0].stream, undefined);
  assert.equal(result.layout.channels.find((item) => item.tvgId === "B1").state, "active");
  assert.deepEqual(result.streams.channels, {});
});

test("la papelera de una señal nueva de Lista 2 la saca del bloque y la guarda recuperable", async () => {
  const block = [
    "#EXTM3U",
    '#EXTINF:-1 tvg-id="Nuevo.aaa" tvg-name="ZONA TV PLUS" group-title="Nuevas" x-vibem3u-block="nuevas",ZONA TV PLUS',
    "http://a.example/zona.m3u8",
    '#EXTINF:-1 tvg-id="Nuevo.bbb" tvg-name="Otra" group-title="Nuevas" x-vibem3u-block="nuevas",Otra',
    "http://b.example/otra.m3u8",
    "",
  ].join("\n");
  const docs = documents();
  docs.newBlock = block;
  docs.newBlockTrash = "";
  const before = JSON.stringify(docs.layout);
  const result = await applyRequests(docs, [{ file: "a.json", text: request("m3u:Nuevo.aaa") }]);
  assert.equal(result.applied.length, 1);
  assert.equal(result.applied[0].newBlock, true);
  assert.equal(result.applied[0].block, true, "no regenera layout ni selección");
  assert.ok(!result.newBlock.includes("Nuevo.aaa"));
  assert.ok(!result.newBlock.includes("zona.m3u8"));
  assert.ok(result.newBlock.includes("Nuevo.bbb") && result.newBlock.includes("otra.m3u8"));
  assert.equal(result.newBlockTrash,
    "#EXTM3U\n" + block.split("\n").slice(1, 3).join("\n") + "\n");
  assert.equal(JSON.stringify(result.layout.channels.map((row) => row.state)),
    JSON.stringify(JSON.parse(before).channels.map((row) => row.state)));
  const again = await applyRequests({ ...docs, newBlock: result.newBlock, newBlockTrash: result.newBlockTrash },
    [{ file: "b.json", text: request("m3u:Nuevo.aaa") }]);
  assert.equal(again.applied.length, 0);
  assert.match(again.skipped[0].reason, /papelera/);
});

test("removeNewBlockEntry no confunde un tvg-id con otro que lo contiene", () => {
  const text = '#EXTINF:-1 tvg-id="Nuevo.ab",X\nhttp://x\n#EXTINF:-1 tvg-id="Nuevo.a",Y\nhttp://y\n';
  const removed = removeNewBlockEntry(text, "Nuevo.a");
  assert.equal(removed.entry, '#EXTINF:-1 tvg-id="Nuevo.a",Y\nhttp://y');
  assert.ok(removed.block.includes("Nuevo.ab") && removed.block.includes("http://x"));
  assert.equal(removeNewBlockEntry(text, "Nuevo.zz"), null);
});

// «Promover a principal» desde el selector (2026-12-08): intercambio, sin papelera.
const promoteMainRequest = (rowKey, backupTvgId) =>
  JSON.stringify({ schema: 1, action: "promote-main", rowKey, name: "x", backupTvgId });
function promoteMainDocuments() {
  const base = promoteDocuments();
  base.backups.channels.P.backups[0].url = "http://45.0.0.1:8000/play/b1/index.m3u8";
  base.backups.channels.P.backups[1].url = "http://45.0.0.2:8000/play/b2/index.m3u8";
  base.backups.channels.P.candidata = { url: "http://45.0.0.2:8000/play/b2/index.m3u8", mediciones: 1 };
  base.principalUrls = { P: "http://45.0.0.9:8000/play/p/index.m3u8" };
  base.streams = { schema: 1, channels: { OTRO: { url: "http://x/y.m3u8" } } };
  return base;
}

test("promover a principal: intercambia, la principal de hoy queda de respaldo y se marca a mano", async () => {
  const result = await applyRequests(promoteMainDocuments(), [{ file: "a.json", text: promoteMainRequest("m3u:P", "B1") }]);
  assert.equal(result.skipped.length, 0);
  assert.deepEqual(result.applied[0], { rowKey: "m3u:P", name: "Canal", number: 2, promoted: "B1", stream: "P" });
  const row = (id) => result.layout.channels.find((item) => item.tvgId === id);
  assert.equal(row("P").state, "active", "el canal no va a la papelera");
  assert.equal(row("B1").state, "deleted");
  assert.equal(result.streams.channels.P.url, "http://45.0.0.1:8000/play/b1/index.m3u8");
  assert.ok(result.streams.channels.OTRO);
  const entry = result.backups.channels.P;
  assert.deepEqual(entry.backups.map((item) => [item.tvg_id, item.url]), [
    ["B1", "http://45.0.0.9:8000/play/p/index.m3u8"],
    ["B2", "http://45.0.0.2:8000/play/b2/index.m3u8"],
  ], "la principal anterior toma el lugar del respaldo");
  assert.equal(entry.principal_quality.kbps, 300);
  assert.equal(entry.backups[0].quality.kbps, 100);
  assert.equal(entry.source_name, "Fuente B1");
  assert.equal(entry.backups[0].source_name, "Fuente P");
  assert.equal(entry.principal_manual.url, "http://45.0.0.1:8000/play/b1/index.m3u8");
  assert.match(entry.principal_manual.desde, /^\d{4}-\d{2}-\d{2}$/);
  assert.equal(entry.candidata, undefined);
  assert.deepEqual(result.overrides.channels.P, { source: "g", source_id: "1" }, "la guía no se mueve");
});

test("promover a principal sin URL fija se omite sin tocar nada", async () => {
  const resolver = promoteMainDocuments();
  delete resolver.principalUrls.P;
  const token = promoteMainDocuments();
  token.backups.channels.P.backups[0].url = "http://x/a.m3u8?token=1";
  for (const [docs, reason] of [[resolver, /principal de P/], [token, /respaldo B1/]]) {
    const result = await applyRequests(docs, [{ file: "a.json", text: promoteMainRequest("m3u:P", "B1") }]);
    assert.equal(result.applied.length, 0);
    assert.match(result.skipped[0].reason, reason);
    assert.equal(result.backups.channels.P.principal_manual, undefined);
    assert.equal(result.streams.channels.P, undefined);
  }
});

// «Quitar este respaldo» desde el selector (2026-12-15): a la papelera del canal, no vuelve solo.
const trashBackupRequest = (rowKey, backupTvgId) =>
  JSON.stringify({ schema: 1, action: "trash-backup", rowKey, name: "x", backupTvgId });

test("quitar un respaldo: pasa a la papelera del canal con motivo y el canal sigue igual", async () => {
  const result = await applyRequests(promoteMainDocuments(), [{ file: "a.json", text: trashBackupRequest("m3u:P", "B1") }]);
  assert.equal(result.skipped.length, 0);
  assert.deepEqual(result.applied[0], { rowKey: "m3u:P", name: "Canal", number: 2, trashedBackup: "B1" });
  const entry = result.backups.channels.P;
  assert.deepEqual(entry.backups.map((item) => item.tvg_id), ["B2"]);
  assert.equal(entry.papelera.length, 1);
  assert.equal(entry.papelera[0].tvg_id, "B1");
  assert.equal(entry.papelera[0].papelera_motivo, "quitado en la app");
  assert.match(entry.papelera[0].papelera_desde, /^\d{4}-\d{2}-\d{2}$/);
  assert.equal(result.layout.channels.find((item) => item.tvgId === "P").state, "active");
  assert.equal(result.streams.channels.P, undefined, "la principal no cambia");
});

test("quitar un respaldo que no es del canal o ya está en la papelera se omite", async () => {
  const first = await applyRequests(promoteMainDocuments(), [{ file: "a.json", text: trashBackupRequest("m3u:P", "B1") }]);
  const docs = promoteMainDocuments();
  docs.backups = first.backups;
  for (const [id, reason] of [["B1", /ya estaba en la papelera/], ["NO", /no es respaldo/]]) {
    const result = await applyRequests(docs, [{ file: "a.json", text: trashBackupRequest("m3u:P", id) }]);
    assert.equal(result.applied.length, 0);
    assert.match(result.skipped[0].reason, reason);
  }
});

test("publishedPrincipalUrls: Lista 1 y Lista 2 sin resolutores y con la URL fijada encima", () => {
  const playlist = [
    "#EXTM3U",
    '#EXTINF:-1 tvg-id="A",A', "http://a/1.m3u8",
    '#EXTINF:-1 tvg-id="R" x-resolver="tvn",R', "http://r/1.m3u8",
    '#EXTINF:-1 tvg-id="F",F', "http://f/vieja.m3u8",
  ].join("\r\n");
  const external = [
    "#EXTM3U",
    '#EXTINF:-1 tvg-id="Nuevo.B" x-vibem3u-block="nuevas",B', "http://b/vieja.m3u8",
    '#EXTINF:-1 tvg-id="Nuevo.R" x-resolver="tvn",R2', "http://r2/1.m3u8",
  ].join("\n");
  assert.deepEqual(
    publishedPrincipalUrls(playlist, { channels: { F: { url: "http://f/nueva.m3u8" },
      "Nuevo.B": { url: "http://b/nueva.m3u8" } } }, external),
    { A: "http://a/1.m3u8", F: "http://f/nueva.m3u8", "Nuevo.B": "http://b/nueva.m3u8" },
  );
});
