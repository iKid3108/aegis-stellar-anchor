"""Unit tests for Aegis Anchor. All Horizon traffic is mocked; no network."""

import base64
import hashlib
import os
import unittest
from unittest import mock

from aegis_anchor.cli import (
    PROOF,
    AnchorError,
    anchor_decision,
    chain_payload,
    chain_sha256,
    decision_digest,
    decision_sha256,
    list_decisions,
    main,
    normalize_onchain_value,
    verify_decision,
)

ACCOUNT = PROOF["account"]
TX_HASH = PROOF["tx_hash"]
DECISION = PROOF["decision"]
DIGEST_HEX = PROOF["decision_sha256"]
VALUE_B64 = base64.b64encode(bytes.fromhex(DIGEST_HEX)).decode("ascii")


class FakeHorizon:
    """In-memory Horizon stand-in serving fixtures shaped like the real proof."""

    def __init__(self, *, tx_value=VALUE_B64, account_value=VALUE_B64,
                 successful=True, source=ACCOUNT):
        self.tx_value = tx_value
        self.account_value = account_value
        self.successful = successful
        self.source = source
        self.posted = None
        self.requested = []

    def get_json(self, path):
        self.requested.append(path)
        if path == f"/transactions/{TX_HASH}":
            return {
                "hash": TX_HASH,
                "ledger": PROOF["ledger"],
                "created_at": "2026-12-20T09:26:01Z",
                "source_account": self.source,
                "successful": self.successful,
            }
        if path == f"/transactions/{TX_HASH}/operations?limit=200":
            return {"_embedded": {"records": [{
                "type": "manage_data",
                "name": "aegis_decision",
                "value": self.tx_value,
                "source_account": self.source,
                "transaction_hash": TX_HASH,
                "transaction_successful": self.successful,
                "created_at": "2026-12-20T09:26:01Z",
            }]}}
        if path.startswith("/accounts/") and "/operations" in path:
            return {"_embedded": {"records": [
                {
                    "type": "manage_data",
                    "name": "aegis_decision",
                    "value": self.tx_value,
                    "source_account": self.source,
                    "transaction_hash": TX_HASH,
                    "transaction_successful": True,
                    "created_at": "2026-12-20T09:26:01Z",
                },
                {
                    "type": "payment",
                    "source_account": self.source,
                    "transaction_hash": "ab" * 32,
                    "transaction_successful": True,
                    "created_at": "2026-12-20T09:25:00Z",
                },
                {
                    "type": "manage_data",
                    "name": "other_entry",
                    "value": VALUE_B64,
                    "source_account": self.source,
                    "transaction_hash": "cd" * 32,
                    "transaction_successful": True,
                    "created_at": "2026-12-20T09:24:00Z",
                },
            ]}}
        if path.startswith("/accounts/"):
            return {
                "id": path.rsplit("/", 1)[-1],
                "sequence": "27260226147188737",
                "data": {"aegis_decision": self.account_value},
            }
        raise AssertionError(f"unexpected path: {path}")

    def post_form(self, path, fields):
        assert path == "/transactions"
        self.posted = fields
        return {"hash": "ef" * 32, "ledger": 6347022, "successful": True}


class HashingTests(unittest.TestCase):
    def test_proof_digest_matches(self):
        self.assertEqual(decision_sha256(DECISION), DIGEST_HEX)
        self.assertEqual(len(decision_digest(DECISION)), 32)

    def test_digest_is_plain_sha256_of_utf8(self):
        self.assertEqual(
            decision_sha256("hello"),
            hashlib.sha256(b"hello").hexdigest(),
        )

    def test_empty_decision_rejected(self):
        with self.assertRaises(AnchorError):
            decision_digest("")

    def test_normalize_raw_digest_value(self):
        self.assertEqual(normalize_onchain_value(VALUE_B64), DIGEST_HEX)

    def test_normalize_hex_text_value(self):
        encoded = base64.b64encode(DIGEST_HEX.encode("ascii")).decode("ascii")
        self.assertEqual(normalize_onchain_value(encoded), DIGEST_HEX)

    def test_normalize_garbage(self):
        self.assertIsNone(normalize_onchain_value(None))
        self.assertIsNone(normalize_onchain_value("!!!not-base64!!!"))
        short = base64.b64encode(b"short").decode("ascii")
        self.assertIsNone(normalize_onchain_value(short))


class VerifyTests(unittest.TestCase):
    def test_verify_tx_and_account_match(self):
        result = verify_decision(
            FakeHorizon(), expected_sha256=DIGEST_HEX,
            tx_hash=TX_HASH, account=ACCOUNT,
        )
        self.assertTrue(result["verified"])
        self.assertEqual([c["kind"] for c in result["checks"]],
                         ["transaction", "account"])
        self.assertTrue(all(c["passed"] for c in result["checks"]))

    def test_verify_tx_only(self):
        result = verify_decision(
            FakeHorizon(), expected_sha256=DIGEST_HEX, tx_hash=TX_HASH,
        )
        self.assertTrue(result["verified"])

    def test_verify_wrong_decision_mismatches(self):
        wrong = decision_sha256("a different decision")
        result = verify_decision(
            FakeHorizon(), expected_sha256=wrong, tx_hash=TX_HASH,
        )
        self.assertFalse(result["verified"])
        self.assertFalse(result["checks"][0]["matched"])

    def test_verify_failed_transaction_does_not_pass(self):
        result = verify_decision(
            FakeHorizon(successful=False), expected_sha256=DIGEST_HEX,
            tx_hash=TX_HASH,
        )
        self.assertFalse(result["verified"])

    def test_verify_account_overwritten_entry_mismatches(self):
        other = base64.b64encode(bytes(32)).decode("ascii")
        result = verify_decision(
            FakeHorizon(account_value=other), expected_sha256=DIGEST_HEX,
            account=ACCOUNT,
        )
        self.assertFalse(result["verified"])

    def test_verify_tx_source_must_match_account(self):
        other_account = "G" + "A" * 55
        result = verify_decision(
            FakeHorizon(source=other_account), expected_sha256=DIGEST_HEX,
            tx_hash=TX_HASH, account=ACCOUNT,
        )
        self.assertFalse(result["verified"])
        self.assertFalse(result["checks"][1]["tx_source_matches_account"])

    def test_verify_requires_target_and_valid_inputs(self):
        with self.assertRaises(AnchorError):
            verify_decision(FakeHorizon(), expected_sha256=DIGEST_HEX)
        with self.assertRaises(AnchorError):
            verify_decision(FakeHorizon(), expected_sha256="xyz", tx_hash=TX_HASH)
        with self.assertRaises(AnchorError):
            verify_decision(FakeHorizon(), expected_sha256=DIGEST_HEX, tx_hash="nope")


class ListTests(unittest.TestCase):
    def test_list_filters_to_decision_anchors(self):
        rows = list_decisions(FakeHorizon(), account=ACCOUNT)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["tx_hash"], TX_HASH)
        self.assertEqual(rows[0]["decision_sha256"], DIGEST_HEX)

    def test_list_all_names(self):
        rows = list_decisions(FakeHorizon(), account=ACCOUNT, data_name=None)
        self.assertEqual(len(rows), 2)


class AnchorTests(unittest.TestCase):
    def test_dry_run_needs_no_secret_and_submits_nothing(self):
        fake = FakeHorizon()
        result = anchor_decision(fake, decision=DECISION, dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertFalse(result["submitted"])
        self.assertEqual(result["decision_sha256"], DIGEST_HEX)
        self.assertEqual(result["manage_data_value_base64"], VALUE_B64)
        self.assertIsNone(fake.posted)
        self.assertEqual(fake.requested, [])

    def test_anchor_without_secret_is_an_error(self):
        with self.assertRaises(AnchorError) as ctx:
            anchor_decision(FakeHorizon(), decision=DECISION, secret=None)
        self.assertIn("STELLAR_SECRET", str(ctx.exception))

    def test_anchor_with_invalid_secret_is_an_error_without_echo(self):
        bogus = "S" + "A" * 55
        with self.assertRaises(AnchorError) as ctx:
            anchor_decision(FakeHorizon(), decision=DECISION, secret=bogus)
        self.assertNotIn(bogus, str(ctx.exception))

    def test_anchor_builds_signs_and_posts_xdr(self):
        # A throwaway keypair generated in-test; never a real secret.
        from stellar_sdk import Keypair, TransactionEnvelope

        keypair = Keypair.random()
        fake = FakeHorizon()
        result = anchor_decision(fake, decision=DECISION, secret=keypair.secret)
        self.assertTrue(result["submitted"])
        self.assertEqual(result["public_key"], keypair.public_key)
        self.assertEqual(result["tx_hash"], "ef" * 32)
        self.assertNotIn(keypair.secret, str(result))
        # The posted XDR decodes to one signed ManageData op carrying the digest.
        envelope = TransactionEnvelope.from_xdr(
            fake.posted["tx"], "Test SDF Network ; September 2015",
        )
        ops = envelope.transaction.operations
        self.assertEqual(len(ops), 1)
        self.assertEqual(ops[0].data_name, "aegis_decision")
        self.assertEqual(ops[0].data_value, bytes.fromhex(DIGEST_HEX))
        self.assertEqual(len(envelope.signatures), 1)


class CliTests(unittest.TestCase):
    def test_cli_verify_defaults_to_proof(self):
        fake = FakeHorizon()
        with mock.patch("aegis_anchor.cli.HorizonClient", return_value=fake):
            self.assertEqual(main(["verify"]), 0)
        self.assertIn(f"/transactions/{TX_HASH}", fake.requested)

    def test_cli_verify_mismatch_exit_code(self):
        fake = FakeHorizon()
        with mock.patch("aegis_anchor.cli.HorizonClient", return_value=fake):
            code = main(["verify", "some other decision", "--tx", TX_HASH])
        self.assertEqual(code, 1)

    def test_cli_anchor_dry_run_exit_code(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(main(["anchor", DECISION, "--dry-run"]), 0)

    def test_cli_anchor_missing_secret_exit_code(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(main(["anchor", DECISION]), 2)


class ChainTests(unittest.TestCase):
    def test_chain_binds_seq_and_prev(self):
        a = chain_sha256("approve budget", 5, DIGEST_HEX)
        self.assertNotEqual(a, chain_sha256("approve budget", 6, DIGEST_HEX))
        self.assertNotEqual(a, chain_sha256("approve budget", 5, "0" * 64))
        self.assertNotEqual(a, decision_sha256("approve budget"))

    def test_chain_payload_canonical(self):
        self.assertEqual(
            chain_payload("x", 1, "0" * 64),
            '{"decision":"x","prev_hash":"' + "0" * 64 + '","seq":1}',
        )

    def test_chain_rejects_bad_seq_and_prev(self):
        with self.assertRaises(AnchorError):
            chain_sha256("x", 0, DIGEST_HEX)
        with self.assertRaises(AnchorError):
            chain_sha256("x", 1, "not-hex")

    def test_anchor_dry_run_chained(self):
        result = anchor_decision(
            mock.Mock(), decision="approve budget", dry_run=True,
            chain_seq=5, prev_hash=DIGEST_HEX,
        )
        self.assertEqual(result["decision_sha256"], chain_sha256("approve budget", 5, DIGEST_HEX))
        self.assertEqual(result["chain_seq"], 5)
        self.assertEqual(result["prev_hash"], DIGEST_HEX)


if __name__ == "__main__":
    unittest.main()
