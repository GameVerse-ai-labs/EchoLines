"""The Expo app is a shell around the shared frontend, not a second game."""

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.nodb
def test_expo_app_reuses_the_shared_frontend():
    app = (ROOT / "mobile" / "App.tsx").read_text()
    config = (ROOT / "mobile" / "app.config.js").read_text()
    server = (ROOT / "mobile" / "serve-game.mjs").read_text()
    package = (ROOT / "mobile" / "package.json").read_text()
    game = (ROOT / "frontend" / "index.html").read_text()

    assert "react-native-webview" in package
    assert "expo start" in package
    assert "EXPO_PUBLIC_GAME_URL" in app
    assert "WebView" in app
    assert "EXPO_PUBLIC_GAME_URL" in config
    assert "../frontend/dist" in server
    assert "/api/" in server
    assert "Enter your player name before playing" in game
    assert not (ROOT / "mobile" / "game.ts").exists()
