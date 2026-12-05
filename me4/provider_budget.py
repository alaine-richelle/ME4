"""Optional cross-process limit on actual OpenAI HTTP request attempts."""
import fcntl
import os
import stat


class ProviderBudgetExceeded(Exception):
    pass


def budget_enabled():
    return bool(os.getenv('ME4_PROVIDER_BUDGET_FILE') or os.getenv('ME4_PROVIDER_REQUEST_LIMIT'))


def reserve_request():
    path = os.getenv('ME4_PROVIDER_BUDGET_FILE')
    if not budget_enabled():
        return
    try:
        limit = int(os.getenv('ME4_PROVIDER_REQUEST_LIMIT', ''))
        if not path or not os.path.isabs(path) or not 1 <= limit <= 1000:
            raise ValueError('invalid limit')
        fd = os.open(path, os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0))
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ValueError('unsafe counter file')
            fcntl.flock(fd, fcntl.LOCK_EX)
            with os.fdopen(fd, 'r+', encoding='ascii', closefd=False) as f:
                value = f.read(20).strip()
                if not value.isdecimal() or len(value) > 8:
                    raise ValueError('invalid counter')
                count = int(value)
                if count >= limit:
                    raise ProviderBudgetExceeded()
                f.seek(0); f.write(str(count + 1)); f.truncate(); f.flush(); os.fsync(fd)
        finally:
            os.close(fd)
    except ProviderBudgetExceeded:
        raise
    except (OSError, ValueError) as exc:
        raise ProviderBudgetExceeded() from exc


def budget_exhausted():
    if not budget_enabled(): return False
    try:
        limit = int(os.getenv('ME4_PROVIDER_REQUEST_LIMIT', ''))
        path = os.getenv('ME4_PROVIDER_BUDGET_FILE')
        if not path or not os.path.isabs(path) or not 1 <= limit <= 1000: return True
        fd = os.open(path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077: return True
            fcntl.flock(fd, fcntl.LOCK_SH)
            value = os.read(fd, 20).strip()
            return not value.isdigit() or len(value) > 8 or int(value) >= limit
        finally:
            os.close(fd)
    except (OSError, ValueError):
        return True


def make_client(timeout):
    from openai import AsyncOpenAI
    if not budget_enabled():
        return AsyncOpenAI(timeout=timeout, max_retries=1)
    import httpx
    async def count_before_send(request):
        reserve_request()
    return AsyncOpenAI(timeout=timeout, max_retries=0,
                       http_client=httpx.AsyncClient(event_hooks={'request': [count_before_send]}))
