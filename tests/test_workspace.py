from importlib.metadata import version


def test_extension_packages_installed():
    assert version("cognee-yuque-connector") == "0.1.0"
    assert version("cognee-llm-provider-openai") == "0.1.0"
