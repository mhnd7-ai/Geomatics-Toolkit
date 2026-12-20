"""No-clobber publication for staged output on local filesystems."""
import errno
import os
from pathlib import Path


def publish(source, destination, check=lambda: None):
    path = Path(destination)
    check()
    if os.name == "nt":
        # On Windows rename refuses an existing target, including on FAT.
        os.rename(source, path)
        return
    try:
        os.link(source, path)
        return
    except OSError as exc:
        if exc.errno not in {errno.EXDEV, errno.EPERM, errno.ENOTSUP, errno.ENOSYS, errno.EMLINK}:
            raise
    # Exclusive create is portable but readers can observe the copy in progress.
    # Never remove a replacement created by someone else.
    with open(source, "rb") as reader:
        target = path.open("xb")
        identity = os.fstat(target.fileno())
        try:
            with target:
                while block := reader.read(1024 * 1024):
                    check()
                    target.write(block)
                target.flush()
                os.fsync(target.fileno())
                check()
        except BaseException:
            if path.exists() and os.path.samestat(identity, path.lstat()):
                path.unlink()
            raise
