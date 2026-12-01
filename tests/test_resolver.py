import http.client

import pytest

from artisanal_concords.resolver import resolve, start_resolver


def test_resolve_uses_provider_for_listed_prefix():
    assert resolve("foodon:00003476") == "https://bioregistry.io/foodon:00003476?provider=ols"
    assert resolve("FOODON:00003476") == "https://bioregistry.io/FOODON:00003476?provider=ols"


def test_resolve_defaults_to_bioregistry():
    assert resolve("umls:C0003638") == "https://bioregistry.io/umls:C0003638"
    assert resolve("foodb.food:FOOD00004") == "https://bioregistry.io/foodb.food:FOOD00004"


@pytest.fixture
def server():
    s = start_resolver(port=0)
    yield s
    s.shutdown()


def get(server, path):
    conn = http.client.HTTPConnection(*server.server_address[:2])
    conn.request("GET", path)
    response = conn.getresponse()
    conn.close()
    return response


def test_server_redirects(server):
    response = get(server, "/foodon:00003476")
    assert response.status == 302
    assert response.getheader("Location") == "https://bioregistry.io/foodon:00003476?provider=ols"
    assert get(server, "/umls:C0003638").getheader("Location") == "https://bioregistry.io/umls:C0003638"


def test_server_rejects_non_curie(server):
    assert get(server, "/favicon.ico").status == 404
