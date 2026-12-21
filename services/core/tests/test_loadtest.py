import time

import pytest


def test_loadtest_cpu_is_off_by_default(client, settings):
    settings.LOADTEST_ENDPOINT = False
    assert client.get("/loadtest/cpu").status_code == 404


def test_loadtest_cpu_burns_the_requested_time(client, settings):
    settings.LOADTEST_ENDPOINT = True
    start = time.thread_time()
    response = client.get("/loadtest/cpu?ms=40")
    assert response.status_code == 200
    assert response.json()["ms"] == 40
    assert time.thread_time() - start >= 0.04


@pytest.mark.parametrize("raw, expected", [("9999", 500), ("0", 1), ("abc", 50)])
def test_loadtest_cpu_clamps_ms(client, settings, raw, expected):
    settings.LOADTEST_ENDPOINT = True
    assert client.get(f"/loadtest/cpu?ms={raw}").json()["ms"] == expected


def test_loadtest_cpu_rejects_post(client, settings):
    settings.LOADTEST_ENDPOINT = True
    assert client.post("/loadtest/cpu").status_code == 405
