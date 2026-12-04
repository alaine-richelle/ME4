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


class MissingProviderCredential(Exception):
    pass


class TruncatedProviderResponse(Exception):
    pass


class IncompleteProviderResponse(Exception):
    pass


class NoiseFilterUnavailable(Exception):
    pass


class VoiceCommandModelUnavailable(Exception):
    pass


def user_error(exc):
    name = type(exc).__name__
    status = getattr(exc, 'status_code', None)
    code = getattr(exc, 'code', None)
    if not isinstance(code, str):
        body = getattr(exc, 'body', None)
        if isinstance(body, dict):
            error = body.get('error', body)
            code = error.get('code') if isinstance(error, dict) else None
    if isinstance(exc, MissingProviderCredential):
        return 'The OpenAI API key is missing. Add it to the private credentials file or environment, then restart the agent.'
    if isinstance(exc, TruncatedProviderResponse):
        return 'The model response was cut off before it finished. Ask a narrower question or adjust the configured output limit, then try again.'
    if isinstance(exc, IncompleteProviderResponse):
        return 'The provider did not complete the response. Try rephrasing the question or check provider status.'
    if isinstance(exc, NoiseFilterUnavailable):
        return 'Local noise suppression is unavailable. Install libspeexdsp1 or set ME4_NOISE_FILTER=off; see SETUP.md.'
    if isinstance(exc, VoiceCommandModelUnavailable):
        return 'The local voice command model is unavailable. Check its optional dependencies, model directory and threshold in SETUP.md.'
    if code in ('context_length_exceeded', 'max_context_length_exceeded'):
        return 'The provider reported that the request exceeds the model context limit. Ask a narrower question or reduce the supplied context, then retry.'
    if code in ('insufficient_quota', 'credit_balance_exhausted', 'billing_hard_limit_reached',
                'organization_spend_limit_exceeded', 'project_spend_limit_exceeded', 'api_key_spend_limit_exceeded'):
        return 'The provider reported that credit, quota or a spending limit has been reached. Check billing and limits before retrying.'
    if isinstance(exc, SpeechServiceError):
        service = exc.service if exc.service in ('ASR', 'TTS') else 'Speech'
        return f'{service} service failed. Check the provider key, model access, network and usage limits, then try again.'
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
        return 'Could not reach the service. Check the network, DNS and provider status, then try again.'
    if status in (500, 502, 503, 504) or name == 'InternalServerError':
        return 'The provider reported a temporary service problem. Check its status and try again later.'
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
