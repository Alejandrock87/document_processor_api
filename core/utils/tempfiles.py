from tempfile import TemporaryDirectory


def temp_dir() -> TemporaryDirectory:
    return TemporaryDirectory()
