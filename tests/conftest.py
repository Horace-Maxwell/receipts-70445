"""Shared fixtures. Tests never touch the network: any real HTTP request fails the test."""
import json

import pytest
import requests

from receipts.config import BRIEFS_DIR


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*a, **k):
        raise AssertionError(f"test tried to reach the network: {a[:1]}")
    monkeypatch.setattr(requests, "get", blocked)
    monkeypatch.setattr(requests.Session, "request", blocked)


@pytest.fixture
def tmp_state(tmp_path, monkeypatch):
    """Point the writable dirs (packets, generated briefs, HTTP cache) at a temp folder."""
    from receipts import http, service
    monkeypatch.setattr(service, "PACKETS_DIR", tmp_path / "packets")
    monkeypatch.setattr(service, "GENERATED_DIR", tmp_path / "generated")
    monkeypatch.setattr(http, "CACHE_DIR", tmp_path / "cache")
    return tmp_path


@pytest.fixture
def nvda_brief():
    return json.loads((BRIEFS_DIR / "2026-11-16" / "NVDA.json").read_text())


WEEK = "2026-11-16"
