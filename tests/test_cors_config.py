# pyrefly: ignore [missing-import]
from app.main import build_cors_origins


def test_build_cors_origins_includes_common_dev_frontends() -> None:
    origins = build_cors_origins("")

    assert "http://localhost:5173" in origins
    assert "http://localhost:5174" in origins
    assert "http://127.0.0.1:5174" in origins


def test_build_cors_origins_preserves_configured_values() -> None:
    origins = build_cors_origins("https://example.com, http://localhost:3000")

    assert origins[0] == "https://example.com"
    assert "http://localhost:3000" in origins
