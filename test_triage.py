"""Tests for POST /tasks/triage. No test ever calls a real model."""

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("STORAGE", "memory")
    monkeypatch.setenv("LLM_STUB", "1")
    with TestClient(app) as test_client:
        yield test_client


def test_stub_returns_a_schema_valid_answer(client):
    response = client.post("/tasks/triage", json={"text": "finish OOP lab before friday!! super urgent"})
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"title", "category", "priority", "confidence", "reason"}
    assert body["category"] in {"study", "work", "personal", "errand", "other"}
    assert body["priority"] in {"low", "normal", "high"}
    assert 0 <= body["confidence"] <= 1


@pytest.mark.parametrize("payload,field", [
    ({}, "text"),
    ({"text": ""}, "text"),
    ({"text": "   "}, "text"),
    ({"text": 42}, "text"),
    ({"text": "x" * 501}, "text"),
    ({"text": "ok", "extra": 1}, "extra"),
])
def test_bad_input_is_400_naming_the_field(client, payload, field):
    response = client.post("/tasks/triage", json=payload)
    assert response.status_code == 400
    assert f"'{field}'" in response.json()["error"]
