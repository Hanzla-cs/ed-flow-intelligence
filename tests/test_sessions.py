from unittest.mock import patch
from ed_flow.ingestion import ingest
from ed_flow.session_store import SessionStore


def test_session_ownership_expiry_replacement_and_clear():
    store = SessionStore(ttl=1800)
    source = ingest(b'visit_id\nTEST-A\n','x.csv')
    with patch('ed_flow.session_store.monotonic',return_value=100):
        token = store.put('owner-a',source)
        assert store.get('owner-a',token).source == source
        assert store.get('owner-b',token) is None
    with patch('ed_flow.session_store.monotonic',return_value=1901):
        assert store.get('owner-a',token) is None
    token = store.put('owner-a',source)
    replacement = ingest(b'visit_id\nTEST-B\n','new.csv')
    new_token = store.put('owner-a',replacement)
    assert store.get('owner-a',token) is None
    assert store.get('owner-a',new_token).source == replacement
    store.clear('owner-a')
    assert store.get('owner-a',new_token) is None
