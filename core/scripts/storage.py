"""Local records and process-owned locks. Never unlink a live lock inode."""
import hashlib,json,os,time
from contextlib import contextmanager
from tempfile import NamedTemporaryFile


def role_key(value):
    # Normalize explicit UUIDs only. Opaque platform IDs remain case sensitive.
    from uuid import UUID
    value=value.strip()
    if len(value)==36 and all(value[i]=='-' for i in (8,13,18,23)):
        try:
            return str(UUID(value))
        except ValueError:
            pass
    return value


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode()


def unique_fields(items):
    result=dict(items)
    if len(items)!=len(result):
        raise ValueError("duplicate JSON field")
    return result


def read(path):
    return decode(path.read_bytes())


def decode(raw):
    return json.loads(raw.decode("utf-8-sig"),object_pairs_hook=unique_fields)


def sealed(state):
    return dict(state, checksum=digest(encode(state)))


def load_state(path):
    state = read(path)
    checksum = state.pop("checksum")
    if checksum!=digest(encode(state)):
        raise ValueError("damaged state")
    return state


def save(path,value):
    raw=encode(value)
    tmp=NamedTemporaryFile(dir=path.parent,delete=False)
    name=tmp.name
    try:
        with tmp as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        for delay in (.02,.04,.08,.16,.32,None):
            try:
                os.replace(name,path)
                return
            except PermissionError as exc:
                if not delay or getattr(exc,'winerror',None) not in (5,32,33) or not os.access(path,os.W_OK):
                    raise
                time.sleep(delay)
    finally:
        if os.path.exists(name):
            os.unlink(name)


@contextmanager
def exclusive(path,readonly=False):
    if readonly and not path.exists():
        yield False
        return
    with path.open('rb' if readonly else 'a+b') as guard:
        guard.seek(0)
        try:
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(guard,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            if not readonly:
                raise ValueError('another writer is active or lock unavailable') from exc
            yield True
        else:
            yield False
