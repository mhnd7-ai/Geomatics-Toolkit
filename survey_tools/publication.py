"""No-clobber publication for staged output on local filesystems."""
from .resilience import retry_file
from contextlib import contextmanager
from tempfile import TemporaryDirectory
import errno
import os
from pathlib import Path


def publish(source, destination, check=lambda: None):
    path = Path(destination)
    check()
    if os.name == "nt":
        # On Windows rename refuses an existing target, including on FAT.
        retry_file(os.rename,source,path,check=check)
        return
    try:
        retry_file(os.link,source,path,check=check)
        return
    except OSError as exc:
        if exc.errno not in {errno.EXDEV, errno.EPERM, errno.ENOTSUP, errno.ENOSYS, errno.EMLINK}:
            raise
    # Exclusive create is portable but readers can observe the copy in progress.
    # Never remove a replacement created by someone else.
    with open(source, "rb") as reader:
        target = retry_file(path.open,"xb",check=check)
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


@contextmanager
def new_text(destination,newline=""):
    """Publish complete exports only, even if a streaming parser fails late."""
    path = Path(destination)
    if os.path.lexists(path):
        raise FileExistsError(path)
    with TemporaryDirectory(dir=path.parent) as folder:
        stage = Path(folder)/"output"
        with stage.open("x",encoding="utf-8",newline=newline) as stream:
            yield stream
            stream.flush()
            retry_file(os.fsync,stream.fileno())
        publish(stage,path)
