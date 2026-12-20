#!/usr/bin/env node
// Antrean & status pusat Aegis Quartet di ECS.
// Data default: /var/lib/aegis-quartet/coordination (override: AEGIS_COORD_DIR)
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';

const COORD_DIR = process.env.AEGIS_COORD_DIR || '/var/lib/aegis-quartet/coordination';
const QUEUE_FILE = path.join(COORD_DIR, 'queue.json');
const STATUS_FILE = path.join(COORD_DIR, 'status.md');
const VALID_STATUS = ['pending', 'in_progress', 'blocked', 'done'];

function now() {
  return new Date().toISOString();
}

function ensureDir() {
  fs.mkdirSync(COORD_DIR, { recursive: true });
}

function atomicWrite(file, text) {
  ensureDir();
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, text);
  fs.renameSync(tmp, file);
}

function loadQueue() {
  if (!fs.existsSync(QUEUE_FILE)) {
    return { version: 1, updatedAt: now(), tasks: [] };
  }
  const data = JSON.parse(fs.readFileSync(QUEUE_FILE, 'utf8'));
  if (!Array.isArray(data.tasks)) data.tasks = [];
  return data;
}

function saveQueue(queue) {
  queue.updatedAt = now();
  atomicWrite(QUEUE_FILE, JSON.stringify(queue, null, 2) + '\n');
}

function appendStatus(text, by = 'unknown') {
  ensureDir();
  if (!fs.existsSync(STATUS_FILE)) {
    atomicWrite(STATUS_FILE, '# Status Pusat Aegis Quartet\n\n');
  }
  const clean = String(text || '').trim();
  if (!clean) throw new Error('teks status kosong');
  const line = `- ${now()} [${by}] ${clean}\n`;
  fs.appendFileSync(STATUS_FILE, line);
  return line.trim();
}

function newId() {
  const stamp = new Date().toISOString().replace(/[-:.TZ]/g, '').slice(0, 14);
  return `q_${stamp}_${crypto.randomBytes(3).toString('hex')}`;
}

function parseArgs(argv) {
  const args = [];
  const opts = {};
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--json') opts.json = true;
    else if (a === '--help' || a === '-h') opts.help = true;
    else if (a.startsWith('--')) {
      const key = a.slice(2);
      const val = argv[i + 1];
      if (val === undefined || val.startsWith('--')) throw new Error(`opsi --${key} butuh nilai`);
      opts[key] = val;
      i += 1;
    } else args.push(a);
  }
  return { args, opts };
}

function findTask(queue, id) {
  const task = queue.tasks.find((t) => t.id === id);
  if (!task) throw new Error(`tugas tidak ditemukan: ${id}`);
  return task;
}

function statusLine(t) {
  return `${t.id} [${t.status}] ${t.title}${t.claimedBy ? ` (oleh ${t.claimedBy})` : ''}`;
}

function printList(queue, opts) {
  const rows = opts.status
    ? queue.tasks.filter((t) => t.status === opts.status)
    : queue.tasks;
  if (opts.json) {
    console.log(JSON.stringify(rows, null, 2));
    return;
  }
  if (!rows.length) {
    console.log('(antrean kosong)');
    return;
  }
  for (const t of rows) {
    console.log(statusLine(t));
    if (t.detail) console.log(`  detail: ${t.detail}`);
    if (t.note) console.log(`  catatan: ${t.note}`);
  }
}

function usage() {
  console.log(`Pemakaian: aegis-vm-queue <perintah> [opsi]

Perintah:
  add "<judul>" [--detail "<teks>"] [--by <nama>] [--tag <tag>]
  list [--status pending|in_progress|blocked|done] [--json]
  claim <id> --by <nama>
  done <id> [--note "<teks>"] [--by <nama>]
  block <id> [--note "<teks>"] [--by <nama>]
  note "<teks>" [--by <nama>]
  status [--json]
  path

Lingkungan:
  AEGIS_COORD_DIR  folder data pusat (default: /var/lib/aegis-quartet/coordination)`);
}

function cmdStatus(opts) {
  const queue = loadQueue();
  const counts = Object.fromEntries(VALID_STATUS.map((s) => [s, 0]));
  for (const t of queue.tasks) counts[t.status] = (counts[t.status] || 0) + 1;
  const statusText = fs.existsSync(STATUS_FILE) ? fs.readFileSync(STATUS_FILE, 'utf8') : '';
  const pending = queue.tasks.filter((t) => t.status === 'pending' || t.status === 'in_progress');
  if (opts.json) {
    console.log(JSON.stringify({ coordDir: COORD_DIR, updatedAt: queue.updatedAt, counts, tasks: pending, status: statusText }, null, 2));
    return;
  }
  console.log(`Folder pusat: ${COORD_DIR}`);
  console.log(`Diperbarui: ${queue.updatedAt}`);
  console.log(`Jumlah: pending=${counts.pending} in_progress=${counts.in_progress} blocked=${counts.blocked} done=${counts.done}`);
  console.log('\nTugas aktif:');
  if (!pending.length) console.log('(tidak ada)');
  for (const t of pending) console.log(`  ${statusLine(t)}`);
  console.log('\nStatus terakhir:');
  const lines = statusText.trim().split('\n');
  console.log(lines.slice(-12).join('\n') || '(kosong)');
}

function main() {
  const { args, opts } = parseArgs(process.argv.slice(2));
  const [cmd, ...rest] = args;
  if (!cmd || opts.help || cmd === 'help') {
    usage();
    return;
  }
  const by = opts.by || process.env.AEGIS_ACTOR || process.env.USER || 'unknown';
  if (cmd === 'path') {
    console.log(COORD_DIR);
    return;
  }
  if (cmd === 'add') {
    const title = rest.join(' ').trim();
    if (!title) throw new Error('judul tugas wajib diisi');
    const queue = loadQueue();
    const task = {
      id: newId(),
      title,
      detail: opts.detail || '',
      tag: opts.tag || null,
      status: 'pending',
      createdAt: now(),
      createdBy: by,
      claimedBy: null,
      claimedAt: null,
      updatedAt: now(),
      note: null,
    };
    queue.tasks.push(task);
    saveQueue(queue);
    console.log(task.id);
    return;
  }
  if (cmd === 'list') {
    if (opts.status && !VALID_STATUS.includes(opts.status)) throw new Error(`status tidak dikenal: ${opts.status}`);
    printList(loadQueue(), opts);
    return;
  }
  if (cmd === 'claim') {
    const id = rest[0];
    if (!id) throw new Error('claim butuh <id>');
    if (!opts.by) throw new Error('claim butuh --by <nama>');
    const queue = loadQueue();
    const task = findTask(queue, id);
    if (task.status === 'done') throw new Error(`tugas sudah selesai: ${id}`);
    task.status = 'in_progress';
    task.claimedBy = opts.by;
    task.claimedAt = now();
    task.updatedAt = now();
    saveQueue(queue);
    console.log(statusLine(task));
    return;
  }
  if (cmd === 'done' || cmd === 'block') {
    const id = rest[0];
    if (!id) throw new Error(`${cmd} butuh <id>`);
    const queue = loadQueue();
    const task = findTask(queue, id);
    task.status = cmd === 'done' ? 'done' : 'blocked';
    if (opts.note) task.note = opts.note;
    if (cmd === 'done' && !task.claimedBy) task.claimedBy = by;
    task.updatedAt = now();
    saveQueue(queue);
    console.log(statusLine(task));
    return;
  }
  if (cmd === 'note') {
    const text = rest.join(' ').trim();
    console.log(appendStatus(text, by));
    return;
  }
  if (cmd === 'status') {
    cmdStatus(opts);
    return;
  }
  throw new Error(`perintah tidak dikenal: ${cmd}`);
}

try {
  main();
} catch (err) {
  console.error(`ERROR: ${err.message}`);
  process.exit(1);
}
