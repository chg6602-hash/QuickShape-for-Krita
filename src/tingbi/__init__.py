"""QuickShape for Krita · 停笔成型. Geometry modules can also be tested outside Krita."""

try:
    import krita
except ImportError:
    pass
else:
    from .extension import register

    register()
