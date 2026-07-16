"""Desktop presentation layer."""


def launch() -> int:
    from .main_window import launch as _launch

    return _launch()


__all__ = ["launch"]
