"""Local, bounded diagnostics. No exception text, dataset identifiers or paths."""
from collections import Counter, deque
from contextvars import ContextVar
import errno
from functools import wraps
import os
from threading import Lock
import time

_events = deque(maxlen=256)
_lock = Lock()
_current = ContextVar("survey_recoveries",default=None)


def record(component, outcome):
    with _lock:
        _events.append((component,outcome))
    current = _current.get()
    if current is not None and outcome.startswith("recovered_"):
        current[outcome] += 1


def summary():
    with _lock:
        entries = list(_events)
    return dict(window=256, events=len(entries),
                totals=dict(Counter(outcome for _,outcome in entries)),
                components={key:dict(Counter(v for k,v in entries if k==key))
                            for key in sorted({k for k,_ in entries})})


def monitored(method):
    @wraps(method)
    def wrapped(self,parameters,context,feedback):
        actions = Counter()
        token = _current.set(actions)
        try:
            result = method(self,parameters,context,feedback)
        except Exception as error:
            cancelled = feedback is not None and getattr(feedback,"isCanceled",lambda:False)()
            record(self.name(),"cancelled" if cancelled else classify(error))
            raise
        else:
            record(self.name(),"success")
            return result
        finally:
            _current.reset(token)
            if actions and hasattr(feedback,"pushWarning"):
                feedback.pushWarning("Automatic recovery / تعافٍ تلقائي — "+", ".join(sorted(actions)))
    return wrapped


def classify(error):
    if isinstance(error,FileExistsError):
        return "destination_exists"
    if isinstance(error,PermissionError):
        return "permission_denied"
    if isinstance(error,OSError):
        return "disk_full" if error.errno==errno.ENOSPC else "io_error"
    if isinstance(error,ValueError):
        return "validation_failed"
    return "failed"


def retry_file(operation,*args,check=lambda:None):
    """Only for atomic filesystem operations failing before they took effect."""
    for delay in (0.05,0.15,0.4,None):
        try:
            result = operation(*args)
        except OSError as exc:
            busy = exc.errno in (errno.EBUSY,errno.EAGAIN,errno.ETXTBSY) or getattr(exc,"winerror",None) in (32,33)
            if not busy or delay is None:
                record("filesystem",classify(exc))
                raise
            check()
            time.sleep(delay)
            check()
        else:
            if delay!=0.05:
                record("filesystem","recovered_busy_file")
            return result


def replace(source,target,check=lambda:None):
    return retry_file(os.replace,source,target,check=check)
