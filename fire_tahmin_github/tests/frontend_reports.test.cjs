const fs = require('fs');
const vm = require('vm');
const assert = require('assert');

// The real report functions run against a small browser-like test surface.
const html = fs.readFileSync('index.html', 'utf8');
for (const script of [...html.matchAll(/<script(?:\s[^>]*)?>([\s\S]*?)<\/script>/g)].map(m => m[1]).filter(s => s.trim())) {
  new Function(script);
}
const start = html.indexOf('    async function loadReportTable()');
const end = html.indexOf('    async function loadTelemetryData()', start);
assert(start >= 0 && end > start);
const code = 'let currentTelemetryLogs = [];\n' + html.slice(start, end);
const row = {timestamp: '2026-10-15 10:00:00', machine: 'INJ-01 (150T)', lot_no: 'LOT-A-901', temp_c: 182, pred_scrap: 1.4, status: 'OPTİMAL'};
const table = {innerHTML: ''};
const machine = {value: 'ALL'};
const downloads = [];
let lastBlob;
const context = {
  document: {
    getElementById: id => ({telemetryTableBody: table, machineSelect: machine}[id] || null),
    createElement: () => ({href: '', setAttribute(k,v){this[k] = v;}, click(){downloads.push({...this});}}),
    body: {appendChild(){}, removeChild(){}},
    addEventListener(){}
  },
  fetch: async () => ({ok: true, json: async () => [row]}),
  getSelectedLot: () => 'LOT-A-901',
  URL: {createObjectURL(blob){lastBlob=blob;return 'blob:test';}},
  Blob, Date, Number, String, encodeURIComponent, console,
  setInterval(){}, alert(message){throw Error(message);}
};
vm.createContext(context);
vm.runInContext(code, context);
(async () => {
  await context.loadReportTable();
  assert(table.innerHTML.includes('LOT-A-901'));
  assert.strictEqual((table.innerHTML.match(/<td /g) || []).length, 6);
  context.exportTelemetryToCSV();
  const csv = await lastBlob.text();
  assert(csv.includes('LOT-A-901') && csv.includes('INJ-01 (150T)'));
  assert(downloads[0].download.endsWith('.csv'));
  context.exportTelemetryToExcel();
  assert(downloads[1].href.includes('format=xlsx'));
  assert(downloads[1].href.includes('lot=LOT-A-901'));
  assert(downloads[1].download.endsWith('.xlsx'));
  console.log('PASS: telemetri tablosu, CSV içeriği ve filtreli XLSX bağlantısı');
})().catch(err => {console.error(err); process.exitCode = 1;});
