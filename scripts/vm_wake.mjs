#!/usr/bin/env node
// Dibaca VM ML AI Code saat bangun: ambil antrean, status, agen, dan pesan grup baru dari ECS.
// Pakai: node scripts/ecs_wake.mjs [--after <seq>] [--limit <n>] [--no-messages] [--json]
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const STATE_DIR = path.join(ROOT, '.ecs');
const CURSOR_FILE = path.join(STATE_DIR, 'cursor.txt');
const ECS_HOST = process.env.ECS_SSH_HOST || 'root@8.215.10.212';

function parseArgs(argv) {
  const opts = { messages: true, limit: 100, json: false };
  for (let i = 0; i < argv.length; i += 1) {
    const a = argv[i];
    if (a === '--json') opts.json = true;
    else if (a === '--no-messages') opts.messages = false;
    else if (a === '--help' || a === '-h') opts.help = true;
    else if (a === '--after' || a === '--limit') {
      const val = argv[i + 1];
      if (val === undefined) throw new Error(`${a} butuh nilai`);
      opts[a.slice(2)] = Number.parseInt(val, 10);
      i += 1;
    } else throw new Error(`argumen tidak dikenal: ${a}`);
  }
  if (opts.after !== undefined && (!Number.isInteger(opts.after) || opts.after < 0)) {
    throw new Error('--after harus bilangan bulat >= 0');
  }
  if (!Number.isInteger(opts.limit) || opts.limit < 1 || opts.limit > 500) {
    throw new Error('--limit harus 1..500');
  }
  return opts;
}

function buildKeyFile() {
  const raw = process.env.ECS_SSH_KEY;
  if (!raw) throw new Error('ECS_SSH_KEY tidak tersedia di environment');
  const begin = '-----BEGIN ' + 'OPENSSH PRIVATE KEY-----';
  const end = '-----END ' + 'OPENSSH PRIVATE KEY-----';
  const body = raw.replace(begin, '\n').replace(end, '\n').replace(/\s+/g, '');
  if (!body) throw new Error('ECS_SSH_KEY kosong/tidak valid');
  const lines = [];
  for (let i = 0; i < body.length; i += 70) lines.push(body.slice(i, i + 70));
  const pem = `${begin}\n${lines.join('\n')}\n${end}\n`;
  const file = path.join(os.tmpdir(), `ecs-wake-${process.pid}.key`);
  fs.writeFileSync(file, pem, { mode: 0o600 });
  return file;
}

function proxyCommand() {
  const proxy = process.env.HTTPS_PROXY || process.env.https_proxy;
  if (!proxy) return null;
  const hostPort = proxy.replace(/^https?:\/\//, '').replace(/\/$/, '');
  return `nc -X connect -x ${hostPort} %h %p`;
}

const REMOTE_PY = `
import json, os, urllib.request, base64, pathlib, datetime
COORD = '/var/lib/aegis-quartet/coordination'
AFTER = __AFTER__
LIMIT = __LIMIT__
SHOW_MESSAGES = __SHOW__
env = {}
try:
    for line in open('/etc/aegis-quartet/credentials.env'):
        line = line.strip()
        if '=' in line and not line.startswith('#'):
            k, v = line.split('=', 1)
            env[k] = v
except Exception:
    pass
def get(p):
    try:
        auth = base64.b64encode(('diki:' + env.get('DIKI_PASSWORD', '')).encode()).decode()
        req = urllib.request.Request('http://127.0.0.1:3000' + p, headers={'Authorization': 'Basic ' + auth})
        return json.load(urllib.request.urlopen(req, timeout=8))
    except Exception as e:
        return {'error': str(e)}
qpath = pathlib.Path(COORD) / 'queue.json'
spath = pathlib.Path(COORD) / 'status.md'
queue = json.loads(qpath.read_text()) if qpath.exists() else {'version': 1, 'tasks': []}
status = spath.read_text() if spath.exists() else ''
agents = get('/api/agents')
health = get('/api/health')
messages = None
after_used = None
if SHOW_MESSAGES:
    if AFTER is None:
        info = get('/api/messages?after=0&limit=1')
        last_seq = int(info.get('lastSeq', 0) or 0) if isinstance(info, dict) else 0
        after_used = max(0, last_seq - 20)
    else:
        after_used = AFTER
    messages = get('/api/messages?after=%d&limit=%d' % (after_used, LIMIT))
out = {
    'ok': True,
    'fetchedAt': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    'coordDir': COORD,
    'queue': queue,
    'status': status,
    'agents': agents,
    'health': health,
    'messages': messages,
    'afterUsed': after_used,
}
print(json.dumps(out))
`;

function runRemote(opts) {
  const after = opts.after === undefined ? null : opts.after;
  const py = REMOTE_PY
    .replace('__AFTER__', after === null ? 'None' : String(after))
    .replace('__LIMIT__', String(opts.limit))
    .replace('__SHOW__', opts.messages ? 'True' : 'False');
  const pyB64 = Buffer.from(py, 'utf8').toString('base64');
  const remote = `python3 -c "import base64;exec(base64.b64decode('${pyB64}'))"`;
  const keyFile = buildKeyFile();
  try {
    const args = [
      '-i', keyFile,
      '-o', 'StrictHostKeyChecking=no',
      '-o', 'UserKnownHostsFile=/dev/null',
      '-o', 'BatchMode=yes',
      '-o', 'LogLevel=ERROR',
      '-o', 'ConnectTimeout=15',
    ];
    const proxy = proxyCommand();
    if (proxy) args.push('-o', `ProxyCommand=${proxy}`);
    args.push(ECS_HOST, remote);
    const res = spawnSync('ssh', args, { encoding: 'utf8', timeout: 60000 });
    if (res.status !== 0) {
      throw new Error(`ssh gagal (exit ${res.status}): ${(res.stderr || res.stdout || '').trim().slice(0, 400)}`);
    }
    const out = (res.stdout || '').trim();
    if (!out) throw new Error('output ssh kosong');
    return JSON.parse(out);
  } finally {
    try { fs.unlinkSync(keyFile); } catch {}
  }
}

function readCursor() {
  try {
    const n = Number.parseInt(fs.readFileSync(CURSOR_FILE, 'utf8').trim(), 10);
    return Number.isInteger(n) && n >= 0 ? n : undefined;
  } catch {
    return undefined;
  }
}

function saveState(data) {
  fs.mkdirSync(STATE_DIR, { recursive: true });
  fs.writeFileSync(path.join(STATE_DIR, 'queue.json'), JSON.stringify(data.queue, null, 2) + '\n');
  fs.writeFileSync(path.join(STATE_DIR, 'status.md'), data.status || '');
  fs.writeFileSync(path.join(STATE_DIR, 'agents.json'), JSON.stringify(data.agents, null, 2) + '\n');
  if (data.messages) fs.writeFileSync(path.join(STATE_DIR, 'messages.json'), JSON.stringify(data.messages, null, 2) + '\n');
  const msgs = Array.isArray(data.messages?.messages) ? data.messages.messages : [];
  const maxSeq = msgs.reduce((m, x) => Math.max(m, Number(x.seq) || 0), readCursor() || 0);
  fs.writeFileSync(CURSOR_FILE, `${maxSeq}\n`);
  return maxSeq;
}

function summarizeAgents(agents) {
  const list = Array.isArray(agents?.agents) ? agents.agents : [];
  if (!list.length) return `tidak tersedia${agents?.error ? ` (${agents.error})` : ''}`;
  return list.map((a) => `${a.id}:${a.ready ? 'ready' : 'not-ready'}${a.enabled ? '' : '/disabled'}`).join(', ');
}

function printSummary(data, cursor) {
  console.log('== ECS PUSAT AEGIS QUARTET ==');
  console.log(`Diambil: ${data.fetchedAt} | folder pusat: ${data.coordDir}`);
  console.log(`Kesehatan: ${data.health?.ok ?? data.health?.status ?? JSON.stringify(data.health)}`);
  console.log(`Agen ECS: ${summarizeAgents(data.agents)}`);

  const tasks = Array.isArray(data.queue?.tasks) ? data.queue.tasks : [];
  const count = (s) => tasks.filter((t) => t.status === s).length;
  console.log(`\n-- ANTREAN (pending=${count('pending')} in_progress=${count('in_progress')} blocked=${count('blocked')} done=${count('done')}) --`);
  const active = tasks.filter((t) => t.status !== 'done');
  if (!active.length) console.log('(tidak ada tugas aktif)');
  for (const t of active) {
    console.log(`${t.id} [${t.status}] ${t.title}${t.claimedBy ? ` (oleh ${t.claimedBy})` : ''}`);
    if (t.detail) console.log(`  detail: ${t.detail}`);
    if (t.note) console.log(`  catatan: ${t.note}`);
  }

  console.log('\n-- STATUS TERAKHIR --');
  const statusLines = String(data.status || '').trim().split('\n').filter((l) => l && !l.startsWith('#'));
  console.log(statusLines.slice(-12).join('\n') || '(kosong)');

  if (data.messages && Array.isArray(data.messages.messages)) {
    const msgs = data.messages.messages;
    console.log(`\n-- PESAN GRUP BARU (setelah seq ${data.afterUsed}, ${msgs.length} pesan; cursor lokal=${cursor}) --`);
    if (!msgs.length) console.log('(tidak ada pesan baru)');
    for (const m of msgs) {
      const text = String(m.text || '').replace(/\s+/g, ' ').slice(0, 220);
      console.log(`#${m.seq} ${m.createdAt || m.ts || ''} ${m.from}: ${text}`);
    }
    if (data.messages.lastSeq) console.log(`(lastSeq ECS: ${data.messages.lastSeq})`);
  } else if (data.messages?.error) {
    console.log(`\n-- PESAN GRUP: gagal dibaca (${data.messages.error}) --`);
  }
  console.log(`\nTersimpan di: ${STATE_DIR} (cursor ${cursor})`);
}

function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (opts.help) {
    console.log('Pakai: node scripts/ecs_wake.mjs [--after <seq>] [--limit <n>] [--no-messages] [--json]');
    return;
  }
  if (opts.after === undefined) {
    const cursor = readCursor();
    if (cursor !== undefined) opts.after = cursor;
  }
  const data = runRemote(opts);
  const cursor = saveState(data);
  if (opts.json) console.log(JSON.stringify({ ...data, localCursor: cursor }, null, 2));
  else printSummary(data, cursor);
}

try {
  main();
} catch (err) {
  console.error(`ERROR: ${err.message}`);
  process.exit(1);
}
