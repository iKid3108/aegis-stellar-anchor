"""Aegis Anchor: anchor multi-agent decision hashes to Stellar.

A decision made by a team (humans and/or AI agents) is hashed with SHA-256
and the 32-byte digest is written to a Stellar account with a ManageData
operation (default entry name: ``aegis_decision``). Anyone can later verify,
against public Horizon data and without trusting the team's server, that a
given decision text matches the digest anchored in a given transaction or
currently held by a given account.

Commands:
    anchor  Hash a decision and submit it as ManageData (needs STELLAR_SECRET).
    verify  Check a decision against Horizon transaction/account data.
    list    List ManageData decision anchors for an account.

The secret key is read only from the ``STELLAR_SECRET`` environment variable.
It is never read from a file, never printed, and never sent anywhere; signing
happens locally via stellar-sdk. ``verify`` and ``list`` are read-only and
need no secret and no third-party packages.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

__version__ = "0.1.0"

DEFAULT_DATA_NAME = "aegis_decision"
NETWORKS = {
    "testnet": {
        "horizon": "https://horizon-testnet.stellar.org",
        "passphrase": "Test SDF Network ; September 2015",
        "explorer": "https://stellar.expert/explorer/testnet",
    },
    "mainnet": {
        "horizon": "https://horizon.stellar.org",
        "passphrase": "Public Global Stellar Network ; September 2015",
        "explorer": "https://stellar.expert/explorer/public",
    },
}

# Public proof anchored on Stellar testnet on 2026-12-26. Running
# ``python3 -m aegis_anchor verify`` with no arguments checks this proof.
PROOF = {
    "network": "testnet",
    "account": "GB4CZOA5CTH47JO25WLZIS7EZFAGMRZNEQ27NPSBATUNMWIOEITJCHFZ",
    "tx_hash": "9e9c2b471395eb3fe05d6ea03008d95c3aa741fe5f41f0b6f33fd7bf9086e711",
    "ledger": 6452609,
    "decision": (
        "Aegis Quartet: Finch 1gateway + HashKey submitted, "
        "Diki APPROVE SUBMIT 2026-12-26"
    ),
    "decision_sha256": "135dd7128842f7ba7a96db2cd7f780393c63012c2d36cf3984e7982394bb9ea4",
}


class AnchorError(Exception):
    """User-facing error; message is safe to print (never contains secrets)."""


class HorizonError(AnchorError):
    def __init__(self, status: int | None, detail: str):
        self.status = status
        super().__init__(f"Horizon request failed (HTTP {status}): {detail}")


# --------------------------------------------------------------------------
# Hashing helpers
# --------------------------------------------------------------------------

def decision_digest(decision: str) -> bytes:
    """SHA-256 digest (32 raw bytes) of a decision text, UTF-8 encoded."""
    if not decision:
        raise AnchorError("Decision text must not be empty.")
    return hashlib.sha256(decision.encode("utf-8")).digest()


def decision_sha256(decision: str) -> str:
    return decision_digest(decision).hex()


GENESIS_PREV_HASH = "0" * 64


def chain_payload(decision: str, seq: int, prev_hash: str) -> str:
    """Canonical payload for a chained decision anchor.

    Binding each decision to its sequence number and the previous anchor's
    digest makes silent removal or reordering detectable: dropping entry N
    breaks the prev_hash link expected by entry N+1.
    """
    if not decision:
        raise AnchorError("Decision text must not be empty.")
    if not isinstance(seq, int) or seq < 1:
        raise AnchorError("Chain sequence must be a positive integer.")
    prev_hash = validate_expected_hash(prev_hash)
    return json.dumps(
        {"decision": decision, "prev_hash": prev_hash, "seq": seq},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )


def chain_sha256(decision: str, seq: int, prev_hash: str) -> str:
    return hashlib.sha256(chain_payload(decision, seq, prev_hash).encode("utf-8")).hexdigest()


def normalize_onchain_value(value_b64: str | None) -> str | None:
    """Normalize a Horizon ManageData value to a lowercase hex digest.

    Horizon returns ManageData values base64-encoded. This tool anchors the
    raw 32-byte digest, so decoding yields 32 bytes. For robustness a value
    holding the 64-character hex text is also accepted.
    """
    if not value_b64:
        return None
    try:
        raw = base64.b64decode(value_b64, validate=True)
    except (ValueError, base64.binascii.Error):
        return None
    if len(raw) == 32:
        return raw.hex()
    try:
        text = raw.decode("ascii").strip().lower()
    except UnicodeDecodeError:
        return None
    if len(text) == 64 and all(c in "0123456789abcdef" for c in text):
        return text
    return None


def validate_tx_hash(tx_hash: str) -> str:
    tx_hash = tx_hash.strip().lower()
    if len(tx_hash) != 64 or any(c not in "0123456789abcdef" for c in tx_hash):
        raise AnchorError("Transaction hash must be 64 hexadecimal characters.")
    return tx_hash


def validate_account(account: str) -> str:
    account = account.strip()
    if len(account) != 56 or not account.startswith("G"):
        raise AnchorError("Account must be a 56-character Stellar public key starting with 'G'.")
    return account


def validate_data_name(name: str) -> str:
    if not name or len(name.encode("utf-8")) > 64:
        raise AnchorError("ManageData entry name must be 1-64 bytes.")
    return name


def validate_expected_hash(expected: str) -> str:
    expected = expected.strip().lower()
    if len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
        raise AnchorError("Expected hash must be a 64-character SHA-256 hex digest.")
    return expected


# --------------------------------------------------------------------------
# Horizon client (stdlib urllib, curl fallback for restricted proxies)
# --------------------------------------------------------------------------

class HorizonClient:
    """Minimal Horizon REST client.

    Uses urllib from the standard library. Some sandboxed/proxied
    environments reject Python's HTTP stack at the proxy while allowing
    curl; if urllib fails at the connection level and curl is available,
    the request is retried once through curl. HTTP error responses from
    Horizon itself are never retried through the fallback.
    """

    def __init__(self, base_url: str, timeout: float = 20.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def get_json(self, path: str) -> dict:
        return self._request("GET", path)

    def post_form(self, path: str, fields: dict[str, str]) -> dict:
        return self._request("POST", path, fields)

    def _request(self, method: str, path: str, fields: dict[str, str] | None = None) -> dict:
        url = self.base_url + path
        data = urllib.parse.urlencode(fields).encode() if fields else None
        request = urllib.request.Request(
            url,
            data=data,
            method=method,
            headers={
                "User-Agent": f"aegis-anchor/{__version__}",
                "Accept": "application/json",
                **({"Content-Type": "application/x-www-form-urlencoded"} if data else {}),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:500]
            raise HorizonError(exc.code, _horizon_detail(body)) from exc
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            if shutil.which("curl"):
                return self._curl_request(method, url, fields)
            raise AnchorError(f"Could not reach Horizon at {self.base_url}: {exc}") from exc

    def _curl_request(self, method: str, url: str, fields: dict[str, str] | None) -> dict:
        cmd = [
            "curl", "-sS", "-m", str(int(self.timeout) + 10),
            "-A", f"aegis-anchor/{__version__}",
            "-H", "Accept: application/json",
            "-w", "\n%{http_code}",
        ]
        if method == "POST":
            for key, value in (fields or {}).items():
                cmd += ["--data-urlencode", f"{key}={value}"]
        cmd.append(url)
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout + 15)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise AnchorError(f"Could not reach Horizon at {self.base_url}: {exc}") from exc
        body, _, status_text = proc.stdout.rpartition("\n")
        try:
            status = int(status_text.strip())
        except ValueError:
            status = None
        if proc.returncode != 0 or status is None:
            raise AnchorError(
                f"Could not reach Horizon at {self.base_url}: {proc.stderr.strip()[:300]}"
            )
        if status >= 400:
            raise HorizonError(status, _horizon_detail(body[:500]))
        return json.loads(body)


def _horizon_detail(body: str) -> str:
    try:
        parsed = json.loads(body)
    except (ValueError, TypeError):
        return body.strip()[:300] or "no detail"
    parts = [str(parsed.get(k)) for k in ("title", "detail") if parsed.get(k)]
    extras = parsed.get("extras") or {}
    if extras.get("result_codes"):
        parts.append(f"result_codes={extras['result_codes']}")
    return "; ".join(parts) or body.strip()[:300]


# --------------------------------------------------------------------------
# Verify / list (read-only)
# --------------------------------------------------------------------------

def verify_decision(
    client: HorizonClient,
    *,
    expected_sha256: str,
    tx_hash: str | None = None,
    account: str | None = None,
    data_name: str = DEFAULT_DATA_NAME,
) -> dict:
    """Check an expected digest against a transaction and/or an account.

    A transaction check inspects that transaction's ManageData operations
    (historical, immutable). An account check inspects the account's current
    ManageData entry, which a later anchor under the same name overwrites.
    Every requested check must pass for ``verified`` to be true.
    """
    expected_sha256 = validate_expected_hash(expected_sha256)
    data_name = validate_data_name(data_name)
    if not tx_hash and not account:
        raise AnchorError("Provide --tx and/or --account to verify against.")

    result: dict = {
        "verified": False,
        "data_name": data_name,
        "expected_sha256": expected_sha256,
        "checks": [],
    }

    tx_source = None
    if tx_hash:
        tx_hash = validate_tx_hash(tx_hash)
        tx = client.get_json(f"/transactions/{tx_hash}")
        tx_source = tx.get("source_account")
        ops = client.get_json(f"/transactions/{tx_hash}/operations?limit=200")
        records = ops.get("_embedded", {}).get("records", [])
        anchors = [
            op for op in records
            if op.get("type") == "manage_data" and op.get("name") == data_name
        ]
        onchain = [normalize_onchain_value(op.get("value")) for op in anchors]
        matched = expected_sha256 in onchain
        successful = bool(tx.get("successful"))
        result["checks"].append({
            "kind": "transaction",
            "tx_hash": tx_hash,
            "ledger": tx.get("ledger"),
            "created_at": tx.get("created_at"),
            "source_account": tx_source,
            "successful": successful,
            "onchain_sha256": onchain,
            "matched": matched,
            "passed": bool(successful and matched),
        })

    if account:
        account = validate_account(account)
        acct = client.get_json(f"/accounts/{account}")
        onchain = normalize_onchain_value((acct.get("data") or {}).get(data_name))
        matched = onchain == expected_sha256
        check = {
            "kind": "account",
            "account": account,
            "onchain_sha256": onchain,
            "matched": matched,
            "passed": matched,
        }
        if tx_source is not None:
            check["tx_source_matches_account"] = tx_source == account
            check["passed"] = bool(matched and tx_source == account)
        result["checks"].append(check)

    result["verified"] = all(c["passed"] for c in result["checks"])
    return result


def list_decisions(
    client: HorizonClient,
    *,
    account: str,
    data_name: str | None = DEFAULT_DATA_NAME,
    limit: int = 20,
) -> list[dict]:
    """List ManageData anchors submitted by an account, newest first."""
    account = validate_account(account)
    limit = max(1, min(limit, 200))
    page = client.get_json(
        f"/accounts/{account}/operations?order=desc&limit={limit}"
    )
    records = page.get("_embedded", {}).get("records", [])
    rows = []
    for op in records:
        if op.get("type") != "manage_data":
            continue
        if data_name and op.get("name") != data_name:
            continue
        rows.append({
            "created_at": op.get("created_at"),
            "tx_hash": op.get("transaction_hash"),
            "source_account": op.get("source_account"),
            "data_name": op.get("name"),
            "decision_sha256": normalize_onchain_value(op.get("value")),
            "successful": op.get("transaction_successful"),
        })
    return rows


# --------------------------------------------------------------------------
# Anchor (writes; secret from environment only)
# --------------------------------------------------------------------------

def build_signed_xdr(
    *,
    secret: str,
    sequence: int,
    digest: bytes,
    network: str,
    data_name: str = DEFAULT_DATA_NAME,
) -> tuple[str, str]:
    """Build and locally sign a ManageData transaction. Returns (xdr, public_key)."""
    try:
        from stellar_sdk import Account, Keypair, TransactionBuilder
    except ImportError as exc:
        raise AnchorError(
            "stellar-sdk is required to anchor. Install it with: pip install stellar-sdk"
        ) from exc
    try:
        keypair = Keypair.from_secret(secret)
    except Exception as exc:  # invalid secret format; never echo the value
        raise AnchorError("STELLAR_SECRET is not a valid Stellar secret key.") from exc
    source = Account(keypair.public_key, sequence)
    tx = (
        TransactionBuilder(
            source_account=source,
            network_passphrase=NETWORKS[network]["passphrase"],
            base_fee=100,
        )
        .append_manage_data_op(data_name=data_name, data_value=digest)
        .set_timeout(30)
        .build()
    )
    tx.sign(keypair)
    return tx.to_xdr(), keypair.public_key


def anchor_decision(
    client: HorizonClient,
    *,
    decision: str,
    network: str = "testnet",
    data_name: str = DEFAULT_DATA_NAME,
    secret: str | None = None,
    dry_run: bool = False,
    chain_seq: int | None = None,
    prev_hash: str | None = None,
) -> dict:
    """Anchor a decision digest on Stellar, or describe it with dry_run."""
    data_name = validate_data_name(data_name)
    if chain_seq is not None:
        prev_hash = prev_hash or GENESIS_PREV_HASH
        digest = bytes.fromhex(chain_sha256(decision, chain_seq, prev_hash))
    else:
        digest = decision_digest(decision)
    result: dict = {
        "network": network,
        "data_name": data_name,
        "decision_sha256": digest.hex(),
        "chain_seq": chain_seq,
        "prev_hash": prev_hash if chain_seq is not None else None,
        "manage_data_value_base64": base64.b64encode(digest).decode("ascii"),
        "dry_run": dry_run,
        "submitted": False,
    }
    if dry_run:
        if secret:
            # Derive the public key locally to preview the source account.
            try:
                from stellar_sdk import Keypair

                result["public_key"] = Keypair.from_secret(secret).public_key
            except ImportError:
                result["public_key"] = None
            except Exception as exc:
                raise AnchorError("STELLAR_SECRET is not a valid Stellar secret key.") from exc
        return result

    if not secret:
        raise AnchorError(
            "STELLAR_SECRET environment variable is not set. "
            "Export your Stellar secret key there first; it is never read from a file."
        )
    # Resolve the public key first so a malformed secret fails before any
    # network call, then fetch the sequence number from Horizon.
    try:
        from stellar_sdk import Keypair
    except ImportError as exc:
        raise AnchorError(
            "stellar-sdk is required to anchor. Install it with: pip install stellar-sdk"
        ) from exc
    try:
        public_key = Keypair.from_secret(secret).public_key
    except Exception as exc:
        raise AnchorError("STELLAR_SECRET is not a valid Stellar secret key.") from exc

    account = client.get_json(f"/accounts/{public_key}")
    sequence = int(account["sequence"])
    xdr, public_key = build_signed_xdr(
        secret=secret, sequence=sequence, digest=digest,
        network=network, data_name=data_name,
    )
    response = client.post_form("/transactions", {"tx": xdr})
    result.update({
        "submitted": True,
        "public_key": public_key,
        "tx_hash": response.get("hash"),
        "ledger": response.get("ledger"),
        "successful": response.get("successful"),
        "explorer": f"{NETWORKS[network]['explorer']}/tx/{response.get('hash')}",
    })
    return result


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def _read_decision(args: argparse.Namespace) -> str | None:
    if getattr(args, "file", None):
        with open(args.file, encoding="utf-8") as handle:
            return handle.read().rstrip("\r\n")
    return getattr(args, "decision", None)


def _client(args: argparse.Namespace) -> HorizonClient:
    horizon = args.horizon or NETWORKS[args.network]["horizon"]
    return HorizonClient(horizon)


def _print_result(result: object, as_json: bool, human_lines: list[str]) -> None:
    if as_json:
        print(json.dumps(result, indent=2))
    else:
        print("\n".join(human_lines))


def cmd_anchor(args: argparse.Namespace) -> int:
    decision = _read_decision(args)
    if not decision:
        raise AnchorError("Provide a decision text or --file PATH.")
    result = anchor_decision(
        _client(args),
        decision=decision,
        network=args.network,
        data_name=args.name,
        secret=os.environ.get("STELLAR_SECRET"),
        dry_run=args.dry_run,
        chain_seq=args.chain_seq,
        prev_hash=args.prev_hash,
    )
    if result["dry_run"]:
        lines = [
            "DRY RUN - nothing submitted.",
            f"Network:          {result['network']}",
            f"ManageData name:  {result['data_name']}",
            f"Decision SHA-256: {result['decision_sha256']}",
        ]
        if result.get("public_key"):
            lines.append(f"Source account:   {result['public_key']}")
    else:
        lines = [
            "ANCHORED" if result.get("successful") else "SUBMITTED (check status)",
            f"Network:          {result['network']}",
            f"Source account:   {result['public_key']}",
            f"ManageData name:  {result['data_name']}",
            f"Decision SHA-256: {result['decision_sha256']}",
            f"Transaction:      {result['tx_hash']}",
            f"Ledger:           {result['ledger']}",
            f"Explorer:         {result['explorer']}",
        ]
    _print_result(result, args.json, lines)
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    decision = _read_decision(args)
    tx_hash, account = args.tx, args.account
    if not tx_hash and not account and not decision and not args.hash:
        # One-command demo: verify the public testnet proof.
        tx_hash, account, decision = PROOF["tx_hash"], PROOF["account"], PROOF["decision"]
        if args.network == "testnet" and not args.horizon:
            print("Verifying the built-in Aegis Anchor testnet proof...")
    if args.hash:
        expected = validate_expected_hash(args.hash)
    elif decision and args.chain_seq is not None:
        expected = chain_sha256(decision, args.chain_seq, args.prev_hash or GENESIS_PREV_HASH)
    elif decision:
        expected = decision_sha256(decision)
    else:
        raise AnchorError("Provide a decision text, --file PATH, or --hash SHA256HEX.")
    result = verify_decision(
        _client(args),
        expected_sha256=expected,
        tx_hash=tx_hash,
        account=account,
        data_name=args.name,
    )
    result["network"] = args.network
    if decision:
        result["decision"] = decision
    lines = [
        "VERIFIED" if result["verified"] else "MISMATCH",
        f"Network:          {args.network}",
        f"ManageData name:  {result['data_name']}",
        f"Expected SHA-256: {result['expected_sha256']}",
    ]
    for check in result["checks"]:
        if check["kind"] == "transaction":
            lines += [
                f"Transaction:      {check['tx_hash']}",
                f"Ledger:           {check['ledger']}",
                f"Created at:       {check['created_at']}",
                f"Source account:   {check['source_account']}",
                f"On-chain SHA-256: {', '.join(h or '(unrecognized)' for h in check['onchain_sha256']) or '(no ManageData anchor found)'}",
                f"Transaction check: {'PASS' if check['passed'] else 'FAIL'}",
            ]
        else:
            lines += [
                f"Account:          {check['account']}",
                f"Account SHA-256:  {check['onchain_sha256'] or '(no ManageData entry)'}",
                f"Account check:    {'PASS' if check['passed'] else 'FAIL'}",
            ]
    _print_result(result, args.json, lines)
    return 0 if result["verified"] else 1


def cmd_list(args: argparse.Namespace) -> int:
    account = args.account or PROOF["account"]
    rows = list_decisions(
        _client(args), account=account,
        data_name=None if args.all_names else args.name,
        limit=args.limit,
    )
    lines = [f"ManageData anchors for {account} on {args.network} (newest first):"]
    if not rows:
        lines.append("  (none found in the scanned operations)")
    for row in rows:
        lines.append(
            f"  {row['created_at']}  {row['data_name']}  "
            f"sha256={row['decision_sha256']}  tx={row['tx_hash']}"
        )
    _print_result({"account": account, "network": args.network, "anchors": rows},
                  args.json, lines)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aegis-anchor",
        description="Anchor multi-agent decision hashes to Stellar and verify them via Horizon.",
    )
    parser.add_argument("--version", action="version", version=f"aegis-anchor {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--network", choices=sorted(NETWORKS), default="testnet",
                       help="Stellar network (default: testnet)")
        p.add_argument("--horizon", metavar="URL",
                       help="Override the Horizon base URL")
        p.add_argument("--name", default=DEFAULT_DATA_NAME,
                       help=f"ManageData entry name (default: {DEFAULT_DATA_NAME})")
        p.add_argument("--json", action="store_true", help="Print machine-readable JSON")

    p_anchor = sub.add_parser("anchor", help="Hash a decision and anchor it via ManageData")
    p_anchor.add_argument("decision", nargs="?", help="Decision text to hash and anchor")
    p_anchor.add_argument("--file", metavar="PATH",
                          help="Read the decision text from a UTF-8 file")
    p_anchor.add_argument("--chain-seq", type=int, metavar="N",
                          help="Anchor as chained entry N (binds seq + prev_hash)")
    p_anchor.add_argument("--prev-hash", metavar="SHA256HEX",
                          help="Previous anchor digest for --chain-seq (default: genesis zeros)")
    p_anchor.add_argument("--dry-run", action="store_true",
                          help="Print the digest only; submit nothing, need no secret")
    common(p_anchor)
    p_anchor.set_defaults(func=cmd_anchor)

    p_verify = sub.add_parser(
        "verify",
        help="Verify a decision against Horizon (no arguments: verify the built-in proof)",
    )
    p_verify.add_argument("decision", nargs="?", help="Decision text to check")
    p_verify.add_argument("--file", metavar="PATH",
                          help="Read the decision text from a UTF-8 file")
    p_verify.add_argument("--hash", metavar="SHA256HEX",
                          help="Expected SHA-256 hex digest instead of a decision text")
    p_verify.add_argument("--chain-seq", type=int, metavar="N",
                          help="Verify as chained entry N (binds seq + prev_hash)")
    p_verify.add_argument("--prev-hash", metavar="SHA256HEX",
                          help="Previous anchor digest for --chain-seq (default: genesis zeros)")
    p_verify.add_argument("--tx", metavar="HASH", help="Transaction hash to check")
    p_verify.add_argument("--account", metavar="G...",
                          help="Account whose current ManageData entry to check")
    common(p_verify)
    p_verify.set_defaults(func=cmd_verify)

    p_list = sub.add_parser("list", help="List ManageData decision anchors for an account")
    p_list.add_argument("--account", metavar="G...",
                        help="Account to list (default: the proof account)")
    p_list.add_argument("--limit", type=int, default=20,
                        help="Operations to scan, 1-200 (default: 20)")
    p_list.add_argument("--all-names", action="store_true",
                        help="List ManageData entries of every name, not just --name")
    common(p_list)
    p_list.set_defaults(func=cmd_list)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except AnchorError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
