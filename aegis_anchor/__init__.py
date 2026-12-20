"""Aegis Anchor: multi-agent decision hashes anchored to Stellar."""

from .cli import __version__, decision_sha256, list_decisions, verify_decision

__all__ = ["__version__", "decision_sha256", "list_decisions", "verify_decision"]
