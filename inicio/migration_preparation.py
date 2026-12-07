"""Execution context for the legacy schedule preparation during migrate only."""

from contextvars import ContextVar


legacy_preparation_enabled = ContextVar('legacy_preparation_enabled', default=False)
