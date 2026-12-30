"""Checks shared by the gateway's credentials, ledger, settings and dispatch receipts."""
from contextlib import contextmanager
import os
from pathlib import Path
import secrets

import host_os


def directory(path, *, create=False):
    """Check the whole path before creating anything below an existing directory."""
    path = Path(path).absolute()
    parent = path
    while not os.path.lexists(parent):
        if not create or parent == parent.parent:
            raise FileNotFoundError(path)
        parent = parent.parent
    if not host_os.plain(parent) or '..' in path.parts or not host_os.usable_name(path.name):
        raise host_os.NotPrivate(f"Choose a directory without links or reserved names: {path}")
    host_os.private_directory(path)


@contextmanager
def publishing(path, data, *, staging=('.state-', '.tmp'), new=False):
    """Close the staged file before the caller's final checks and the atomic rename."""
    path = Path(path)
    directory(path.parent)
    temp = path.with_name(staging[0] + secrets.token_hex(16) + staging[1])
    fd = host_os.create_private(temp)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        yield
        if new:
            os.link(temp, path)  # fail if another writer has already claimed this name
        else:
            if os.path.lexists(path):
                host_os.check_private(path)
            host_os.replace_file(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    host_os.sync_folder(path.parent)


def write(path, data):
    with publishing(path, data):
        pass
