"""Glassbox data pipeline. Importing it installs the outbound-request audit hook (pipeline/http.py)."""

from pipeline import http as _http  # noqa: F401
