"""Test settings."""
import os

import pytest


@pytest.fixture(autouse=True)
def fast_disk(monkeypatch):
    """Skip the physical disk flush in-process; subprocess tests still use the real one."""
    monkeypatch.setattr(os, "fsync", lambda fd: None)
