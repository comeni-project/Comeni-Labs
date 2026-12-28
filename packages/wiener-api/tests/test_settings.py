

def test_a_misspelled_wiener_variable_is_named_at_start(monkeypatch, caplog):
    import logging

    from wiener_api.settings import Settings

    monkeypatch.setenv("WIENER_API_TOKN", "x")
    with caplog.at_level(logging.WARNING):
        Settings()
    assert "WIENER_API_TOKN is not a setting" in caplog.text
