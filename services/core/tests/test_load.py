import pytest
from django.core.management import CommandError, call_command
from django.test import override_settings

from audit import load

URL = "/api/v1/load"


@pytest.mark.django_db
@override_settings(LOAD_TEST_TOKEN="")
def test_load_hidden_without_configured_token(client):
    assert client.get(URL, HTTP_X_LOAD_TOKEN="anything").status_code == 404


@pytest.mark.django_db
@override_settings(LOAD_TEST_TOKEN="s3cret")
def test_load_refuses_wrong_or_missing_token(client):
    assert client.get(URL).status_code == 404
    assert client.get(URL, HTTP_X_LOAD_TOKEN="wrong").status_code == 404


@pytest.mark.django_db
@override_settings(LOAD_TEST_TOKEN="s3cret")
def test_load_burns_requested_cpu_without_login(client):
    response = client.get(URL + "?ms=5", HTTP_X_LOAD_TOKEN="s3cret")
    assert response.status_code == 200
    body = response.json()
    assert body["cpu_ms"] == 5 and body["rounds"] > 0 and body["pod"]


@pytest.mark.django_db
@override_settings(LOAD_TEST_TOKEN="s3cret")
def test_load_caps_cpu_and_ignores_bad_values(client):
    assert client.get(URL + "?ms=100000", HTTP_X_LOAD_TOKEN="s3cret").json()["cpu_ms"] == load.MAX_MS
    assert client.get(URL + "?ms=abc", HTTP_X_LOAD_TOKEN="s3cret").json()["cpu_ms"] == load.DEFAULT_MS


@pytest.mark.django_db
@override_settings(LOAD_TEST_TOKEN="s3cret")
def test_load_only_get(client):
    assert client.post(URL, HTTP_X_LOAD_TOKEN="s3cret").status_code == 405


def test_burn_cpu_uses_cpu_time():
    import time

    start = time.thread_time()
    load.burn_cpu(20)
    assert time.thread_time() - start >= 0.02


def test_load_test_command_needs_token(monkeypatch):
    monkeypatch.delenv("LOAD_TEST_TOKEN", raising=False)
    with pytest.raises(CommandError):
        call_command("load_test", "--rps", "1", "--step-seconds", "1")


def test_load_test_command_rejects_bad_rates(monkeypatch):
    monkeypatch.setenv("LOAD_TEST_TOKEN", "x")
    with pytest.raises(CommandError):
        call_command("load_test", "--rps", "fast")
