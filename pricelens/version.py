__version__ = "0.1.114"
BUILD_LABEL = ""


def display_version() -> str:
    return f"{__version__} ({BUILD_LABEL})" if BUILD_LABEL else __version__
