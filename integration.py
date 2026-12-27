"""Headless installation/recovery commands; never modifies audio routes or system ACLs."""
import logging
from apo_backend import Backend, locate

def command(action, path=None):
    """Exit codes: 0 success, 1 config conflict/error, 2 missing motor."""
    try:
        root = path if path is not None else locate()
        if root is None:
            return 0 if action == "detach" else 2
        backend = Backend(root)
        if action in ("integrate", "integrate-fresh"):
            backend.attach(fresh=action == "integrate-fresh")
            backend.disable()
        elif action == "detach":
            backend.detach()
        elif action == "off":
            if backend.status():
                backend.disable()
        else:
            raise ValueError("Unknown integration command")
        return 0
    except Exception:
        logging.exception("BlackFX integration: %s", action)
        return 1
