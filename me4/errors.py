"""Actionable error messages that never expose exception bodies."""
import sqlite3
import zipfile
import re


class SpeechServiceError(Exception):
    def __init__(self, service):
        self.service = service


class MissingCachedFormula(ValueError):
    def __init__(self, cell):
        self.cell = cell
        super().__init__(f'Missing cached formula value at {cell}')


def user_error(exc):
    name = type(exc).__name__
    status = getattr(exc, 'status_code', None)
    if isinstance(exc, SpeechServiceError):
        service = exc.service if exc.service in ('ASR', 'TTS') else 'Speech'
        return f'{service} service failed. Check the provider key, model access and network, then try again.'
    if isinstance(exc, MissingCachedFormula) and re.fullmatch(r'[A-Z]{1,3}[1-9][0-9]*', exc.cell):
        return f'Spreadsheet formula at {exc.cell} has no cached value. Recalculate a copy in a spreadsheet application and try again.'
    if name in ('AuthenticationError',) or status == 401:
        return 'Provider authentication failed. Check the API key in the private credential file.'
    if name in ('PermissionDeniedError',) or status == 403:
        return 'Provider access was denied. Check project permissions and model access.'
    if name in ('RateLimitError',) or status == 429:
        return 'Provider rate or quota limit reached. Check API usage, billing and limits; retry later.'
    if name in ('APITimeoutError', 'TimeoutException', 'TimeoutError') or isinstance(exc, TimeoutError):
        return 'The request timed out. Check the network or provider and try again.'
    if name in ('APIConnectionError', 'ConnectError', 'ConnectionError') or isinstance(exc, ConnectionError):
        return 'Could not reach the service. Check the network and try again.'
    if isinstance(exc, zipfile.BadZipFile):
        return 'The archive is not a readable ZIP. Check the selected file.'
    if isinstance(exc, FileNotFoundError):
        return 'A required file or index was not found. Check the path and ingest a ZIP if needed.'
    if isinstance(exc, sqlite3.DatabaseError):
        return 'The document index could not be read. Check its path and re-ingest the archive.'
    if isinstance(exc, ValueError):
        return 'Invalid input or configuration. Check the selected command, file and settings.'
    if status is not None:
        return 'The provider request failed. Check service status, model configuration and API access.'
    return 'The request failed. Check the selected device, file, network and configuration.'
