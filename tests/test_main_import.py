def test_app_imports():
    import main
    assert main.app.title == "GR Assistant API"
