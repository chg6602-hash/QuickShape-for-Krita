"""停笔成形 · Tingbi. Geometry modules can also be tested outside Krita."""

try:
    import krita
except ImportError:
    pass
else:
    from .extension import register

    register()
