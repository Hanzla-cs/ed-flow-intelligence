from app import app


def test_application_serves_layout():
    client = app.server.test_client()
    assert client.get('/').status_code == 200
    response = client.get('/_dash-layout')
    assert response.status_code == 200
    assert b'ED Flow Intelligence' in response.data
