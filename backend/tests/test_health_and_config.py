from app.config import _normalize_supabase_root_url


def test_health_endpoint_returns_ok(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert body["data"]["status"] == "ok"
    assert body["data"]["supabase_configured"] is True
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"


def test_normalize_supabase_url_strips_rest_path():
    assert _normalize_supabase_root_url("https://abc.supabase.co/rest/v1/") == "https://abc.supabase.co"
    assert _normalize_supabase_root_url("https://abc.supabase.co/") == "https://abc.supabase.co"


def test_cors_allows_configured_origin_and_blocks_unknown(client):
    ok = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
    assert ok.headers.get("Access-Control-Allow-Origin") == "http://localhost:5173"

    blocked = client.get("/api/health", headers={"Origin": "https://evil.example.com"})
    assert blocked.headers.get("Access-Control-Allow-Origin") is None
