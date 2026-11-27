import coach


def test_package_imports() -> None:
    assert isinstance(coach.__version__, str)
    assert coach.__version__ != ""
