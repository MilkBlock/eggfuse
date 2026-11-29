"""Keep Metal's Darwin per-user temporary files alongside the experiment TMPDIR."""

import atexit
import ctypes
import os
import tempfile
from pathlib import Path


def redirect_metal_tmp():
    # Apple's compiler uses confstr(_CS_DARWIN_USER_TEMP_DIR), ignoring TMPDIR.
    # Only this process's private suffix points at the external temporary directory.
    libc = ctypes.CDLL(None)
    buf = ctypes.create_string_buffer(4096)
    if not libc.confstr(65537, buf, len(buf)):
        raise OSError("unavailable Darwin user temp directory")
    system_tmp = Path(os.fsdecode(buf.value))
    requested_tmp = Path(os.environ["TMPDIR"])
    if system_tmp.stat().st_dev == requested_tmp.stat().st_dev:
        return
    directory = tempfile.TemporaryDirectory(prefix="ripsat-metal-", dir=requested_tmp)
    path = Path(directory.name)
    link = system_tmp / path.name
    link.symlink_to(path.resolve(), target_is_directory=True)

    def close():
        link.unlink(missing_ok=True)
        directory.cleanup()

    atexit.register(close)
    if not libc._set_user_dir_suffix(os.fsencode(link.name)):
        raise OSError("cannot isolate Metal temp files")
    libc.confstr(65537, buf, len(buf))
    if Path(os.fsdecode(buf.value)).resolve() != path.resolve():
        raise OSError("Metal temp directory mismatch")
