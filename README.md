# Aegis Anchor

**Decision memory for multi-agent teams, anchored to Stellar.**

Aegis Anchor hashes a team decision with SHA-256 and writes the 32-byte
digest to a Stellar account using a `ManageData` operation (entry name
`aegis_decision`). Anyone can later verify — against public Horizon data,
without trusting the team's own server — that a given decision text matches
the digest anchored in a given transaction.

It was built by and for a real mixed human/AI-agent team (Aegis Quartet:
one human lead plus three AI agents) that records its decisions in an
append-only log. Stellar is the public proof layer for that log: the hash of
each decision is anchored on-chain, so the order and content of decisions
can be audited by outsiders. A natural extension is anchoring agent-payment
decisions (for example x402 API payments) the same way.

## Verify in your browser (no install)

**[Open the web verifier](https://ikid3108.github.io/aegis-stellar-anchor/)** —
paste a decision text and its transaction hash, get PASS/FAIL against public
Horizon data. Click "Load live example" to check our chained seq-6 anchor.

## One-command demo (verify the live proof)

No installation and no secret key needed — `verify` uses only the Python
standard library and reads public testnet Horizon data:

```bash
git clone https://github.com/iKid3108/aegis-stellar-anchor && cd aegis-stellar-anchor
python3 -m aegis_anchor verify
```

Expected output:

```text
Verifying the built-in Aegis Anchor testnet proof...
VERIFIED
Network:          testnet
ManageData name:  aegis_decision
Expected SHA-256: 135dd7128842f7ba7a96db2cd7f780393c63012c2d36cf3984e7982394bb9ea4
Transaction:      9e9c2b471395eb3fe05d6ea03008d95c3aa741fe5f41f0b6f33fd7bf9086e711
Ledger:           6452609
...
Transaction check: PASS
Account check:    PASS
```

Exit code is `0` when verified, `1` on mismatch, `2` on error. Add `--json`
to any command for machine-readable output.

## Live proof (Stellar testnet)

| Item | Value |
| --- | --- |
| Network | Stellar testnet |
| Anchor account | `GB4CZOA5CTH47JO25WLZIS7EZFAGMRZNEQ27NPSBATUNMWIOEITJCHFZ` |
| Latest anchor transaction | [`9e9c2b471395eb3fe05d6ea03008d95c3aa741fe5f41f0b6f33fd7bf9086e711`](https://stellar.expert/explorer/testnet/tx/9e9c2b471395eb3fe05d6ea03008d95c3aa741fe5f41f0b6f33fd7bf9086e711) |
| Ledger | 6452609 |
| ManageData entry | `aegis_decision` = raw 32-byte SHA-256 digest |
| Decision text | `Aegis Quartet: Finch 1gateway + HashKey submitted, Diki APPROVE SUBMIT 2026-12-26` |
| Decision SHA-256 | `135dd7128842f7ba7a96db2cd7f780393c63012c2d36cf3984e7982394bb9ea4` |

The same data is in [`proof.json`](proof.json).

### Anchor history (all testnet, newest first)

| Date | Decision | Transaction |
| --- | --- | --- |
| 2026-12-26 | Finch 1gateway + HashKey submitted | [`9e9c2b47…9086e711`](https://stellar.expert/explorer/testnet/tx/9e9c2b471395eb3fe05d6ea03008d95c3aa741fe5f41f0b6f33fd7bf9086e711) |
| 2026-12-26 | Hack-mas Fly.io blueprint gate GO | [`2a3f60e2…815e534`](https://stellar.expert/explorer/testnet/tx/2a3f60e2d4d5d944796d09989ff04b5fe2d6e74b05aa42a12e2e6eb75815e534) |
| 2026-12-26 | Telegraph dedup locked, 0 duplicates | [`03119791…c491c9`](https://stellar.expert/explorer/testnet/tx/031197919c98de018c5123f42226c6cb20bced618025c2844a4748f0c4c491c9) |
| 2026-12-20 | Stellar Full Orbit GO | [`55b73120…9669b78`](https://stellar.expert/explorer/testnet/tx/55b731209f3d2894605d80014c82924307fb93e5080f258134dacda4d9669b78) |

Run `python3 -m aegis_anchor list` to read this history back from Horizon.

### Chained anchors (seq + prev_hash)

Since 2026-12-27 each new anchor binds its sequence number and the previous
anchor's digest into the hashed payload
(`{"decision": ..., "prev_hash": ..., "seq": N}`, canonical JSON), so silently
removing or reordering a decision breaks the chain. The chain continues from
the proof digest above:

| Seq | Decision | Digest | Transaction |
| --- | --- | --- | --- |
| 5 | Independent jury scored entry 57/100, improvements ordered | `adc58318…79c012` | [`88f2ae50…800c4ff`](https://stellar.expert/explorer/testnet/tx/88f2ae508ceb2c8bee426968224677ff0e64d307d4aa22fe3b1388332800c4ff) |
| 6 | Chained anchors live, verifier web published | `cc7abad9…a7b51` | [`c2aa0597…b4afa`](https://stellar.expert/explorer/testnet/tx/c2aa0597aa5b651a4d2aaff8ea5ab0031ae34c83bbcc612b4fdda59f817b4afa) |

Chain account: `GDFVMWHM6P4SPFIZ64HX5DJLRJ5FAHTCURFJNMVZIPC55D67TTDGXBGV`
(testnet). Verify seq 6 in the [web verifier](https://ikid3108.github.io/aegis-stellar-anchor/)
or: `python3 -m aegis_anchor verify "Aegis Quartet: chained anchors live, seq+prev_hash bound, verifier web published 2026-12-27" --chain-seq 6 --prev-hash adc5831804535a98e6a22ea0bb50f9bbdef45492c603ed91488e8b453e79c012 --tx c2aa0597aa5b651a4d2aaff8ea5ab0031ae34c83bbcc612b4fdda59f817b4afa`

## Demo

55-second verifier walkthrough showing the real web verifier UI, the seq 6
anchor filled in, and the PASS — VERIFIED result:
[`demo/aegis-anchor-demo-v3.mp4`](demo/aegis-anchor-demo-v3.mp4).
Disclosure: the frames are renders of the real verifier page with the anchor
data filled in and the PASS result verified live against Horizon testnet; it
is not an interactive browser screencast.
(earlier versions: [`demo/aegis-anchor-demo-v2.mp4`](demo/aegis-anchor-demo-v2.mp4),
[`demo/aegis-anchor-demo.mp4`](demo/aegis-anchor-demo.mp4))

![Verify output: VERIFIED, Transaction check PASS](demo/verify-screenshot.png)

## Who it's for

- **Multi-agent teams** (human + AI agents) that approve actions in chat and
  later need to prove who approved what, and that nothing was quietly edited.
- **Small DAOs / collectives** that want a public, ordered decision record
  without running their own timestamping server.
- **Auditors and counterparties** who receive a decision text and want a
  one-click check against a public ledger instead of trusting screenshots.

### Why Stellar

Anchoring costs the 100-stroop base fee (a fraction of a cent), ledgers close
every ~5 seconds, and Horizon is a free public API — so verification needs no
account, no API key, and no trust in our infrastructure. `ManageData` holds
the 32-byte digest natively.

### How it compares

| Approach | Proves text unchanged | Public order | Removal detectable | Verifier needs |
| --- | --- | --- | --- | --- |
| Chat log / screenshots | No | No | No | Trust |
| Git signed commits | Yes | Repo-local | Force-push hides it | Git + keys |
| Database with timestamps | Operator's word | Operator's word | No | Trust in operator |
| Generic timestamping | Yes | Yes | No (entries unlinked) | Hash + lookup |
| **Aegis Anchor (chained)** | **Yes** | **Yes, seq + prev_hash** | **Yes, chain breaks** | **Browser or one command** |

Pricing hypothesis: free open-source tool; a hosted tier for teams that want
automatic anchoring from their chat/log with a dashboard could be priced per
team per month. No hosted tier exists yet — this is a hypothesis, not revenue.

## Commands

### `verify` — read-only, no secret, stdlib only

```bash
# Built-in proof (transaction + account):
python3 -m aegis_anchor verify

# Your own decision against a transaction:
python3 -m aegis_anchor verify "We approved the budget on 2026-12-20" \
  --tx <64-hex-transaction-hash>

# Against an account's current ManageData entry:
python3 -m aegis_anchor verify --file decision.txt --account G...

# By digest instead of decision text:
python3 -m aegis_anchor verify --hash <sha256-hex> --tx <hash> --account G...
```

A transaction check inspects that transaction's `ManageData` operations
(historical and immutable). An account check inspects the account's
*current* entry, which a later anchor under the same name overwrites. When
both `--tx` and `--account` are given, the transaction's source account must
also match `--account`, and every check must pass.

### `list` — read-only

```bash
python3 -m aegis_anchor list                 # proof account by default
python3 -m aegis_anchor list --account G... --limit 50
python3 -m aegis_anchor list --all-names     # every ManageData entry name
```

Lists `ManageData` anchors submitted by the account, newest first, with the
decision digest recovered from each operation. Because every anchor is a
transaction, the full decision history stays readable here even though the
account entry itself only holds the latest digest.

### `anchor` — writes to Stellar

Anchoring signs locally with [stellar-sdk](https://github.com/StellarCN/py-stellar-base)
and submits through Horizon. The secret key is read **only** from the
`STELLAR_SECRET` environment variable — never from a file or a CLI flag —
and is never printed.

```bash
pip install stellar-sdk

# Preview the digest without submitting (no secret needed):
python3 -m aegis_anchor anchor "We approved the budget on 2026-12-20" --dry-run

# Anchor on testnet (fund the account first, e.g. via Friendbot):
export STELLAR_SECRET="S..."   # your testnet secret key; keep it out of git
python3 -m aegis_anchor anchor "We approved the budget on 2026-12-20"

# Chained entry (binds seq + previous digest; removal breaks the chain):
python3 -m aegis_anchor anchor "Decision text" --chain-seq 7 --prev-hash <prev-digest-hex>

# From a file, or on mainnet:
python3 -m aegis_anchor anchor --file decision.txt
python3 -m aegis_anchor anchor "Decision text" --network mainnet
```

Each anchor costs the standard Stellar base fee (100 stroops) plus the
account reserve for the data entry. The decision text itself is **not**
stored on-chain — only its SHA-256 digest — so anchoring does not leak the
decision; you reveal the text later to whoever should verify it.

### Options shared by all commands

- `--network testnet|mainnet` (default `testnet`; the proof above is testnet)
- `--horizon URL` to use a different Horizon server
- `--name NAME` to use a different ManageData entry name (default `aegis_decision`)
- `--json` for machine-readable output

You can also install the package and use the `aegis-anchor` entry point:

```bash
pip install -e .
aegis-anchor verify
```

## How it works

```text
decision text ──SHA-256──▶ 32-byte digest ──ManageData(aegis_decision)──▶ Stellar
                                                                             │
decision text ──SHA-256──▶ digest == on-chain value? ◀── Horizon (public) ───┘
```

1. `anchor` hashes the decision (UTF-8), builds a `ManageData` transaction
   with stellar-sdk, signs it locally, and submits it to Horizon.
2. `verify` recomputes the digest and compares it with the base64-encoded
   value Horizon reports for the transaction's operation and/or the
   account's data entry.
3. `list` scans the account's operations to reconstruct the anchor history.

Horizon reads use the Python standard library (`urllib`), with a one-time
`curl` fallback for proxied environments that reject Python's HTTP stack at
the proxy. Only `anchor` needs the third-party `stellar-sdk` package.

## Security notes

- Secret keys come only from the `STELLAR_SECRET` environment variable.
  `.gitignore` excludes `.env*`, `*.secret`, and `*secret*` files; never
  commit a secret or pass one as a command-line argument.
- A hash anchor proves that this exact decision text existed by the ledger
  time and has not changed since. It does **not** prove the decision was
  wise, true, or made by anyone other than the holder of the anchoring key.
- Use a dedicated anchoring account, not an account holding significant
  funds. On mainnet, anchoring spends real XLM fees.

## Limitations

- One digest per transaction; batching many decisions into a Merkle root is
  future work.
- The account entry holds only the latest digest per entry name; history is
  recovered from transactions via `list`.
- Mainnet is supported by flag but the public proof is on testnet.

## Roadmap

- Read decisions directly from the team's append-only decision log and
  anchor them in a daily batch.
- Anchor agent-payment (x402) decisions alongside governance decisions.
- Optional memo linking each anchor to the decision's log sequence number.

## Tests

Unit tests mock all Horizon traffic (no network, no real secrets):

```bash
python3 -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
