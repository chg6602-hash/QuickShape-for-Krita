"""The extension owns these references; widgets do not create controllers."""

owner = None


def controller():
    return owner
