"""Explicit, review-bound creation of a single text file on GitHub."""
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from .documents import MAX_FILES, MAX_TOTAL

class UploadValidationError(Exception):
    pass


class UploadFailure(Exception):
    pass


MAX_UPLOAD = 1024 * 1024
SECRET = re.compile(rb'sk-(?:proj-)?[A-Za-z0-9_-]{24,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|(?i:\b(?:api[_-]?key|password|secret|token)\s*[:=]\s*[\x27\x22]?[^\s\x27\x22]{8,})')


def safe_path(value):
    path = PurePosixPath(value)
    if (not value or '\\' in value or path.is_absolute() or not path.parts or
        any(part in ('.', '..') or part.startswith('.') or ':' in part for part in path.parts)):
        raise UploadValidationError('Choose a relative, non-hidden path without traversal')
    name = path.name.casefold()
    if (path.suffix.lower() not in ('.md', '.txt') or name == 'prompt.md' or
        any(word in name for word in ('credential', 'secret', 'password', 'private_key'))):
        raise UploadValidationError('Only explicitly selected text or Markdown without sensitive filenames is supported')
    return str(path)


def selected_content(source, member=None):
    """Read one explicitly selected local text file or safe ZIP member."""
    if member is None:
        path = Path(source)
        safe_path(path.name)
        flags = os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
        try:
            descriptor = os.open(path, flags)
        except OSError:
            raise UploadValidationError('Selected source must be an accessible regular file, not a symlink') from None
        with os.fdopen(descriptor, 'rb') as source_file:
            info = os.fstat(source_file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_UPLOAD:
                raise UploadValidationError('Selected source must be a small regular file')
            data = source_file.read(MAX_UPLOAD + 1)
    else:
        selected = safe_path(member)
        with zipfile.ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_FILES or sum(entry.file_size for entry in entries) > MAX_TOTAL:
                raise UploadValidationError('ZIP expansion limits exceeded')
            seen = set(); found = None
            for entry in entries:
                name = entry.filename; path = PurePosixPath(name)
                if (not name or '\\' in name or path.is_absolute() or '..' in path.parts or
                    not path.parts or ':' in path.parts[0] or stat.S_ISLNK(entry.external_attr >> 16)):
                    raise UploadValidationError('ZIP contains an unsafe entry')
                if entry.is_dir(): continue
                if name in seen: raise UploadValidationError('ZIP contains duplicate names')
                seen.add(name)
                if entry.file_size > MAX_TOTAL or (entry.compress_size and entry.file_size / entry.compress_size > 200):
                    raise UploadValidationError('ZIP member exceeds safety limits')
                if name == selected: found = entry
            if found is None or found.file_size > MAX_UPLOAD:
                raise UploadValidationError('Selected ZIP member is missing or too large')
            data = archive.read(found)
    if not data or len(data) > MAX_UPLOAD:
        raise UploadValidationError('Selected content must contain at most 1 MiB of text')
    try: data.decode('utf-8-sig')
    except UnicodeDecodeError: raise UploadValidationError('Selected content must be UTF-8 text') from None
    if b'\0' in data or SECRET.search(data):
        raise UploadValidationError('Selected content appears to contain binary data or a credential; upload refused')
    return data


def validate_target(repository, destination, branch):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}', repository) or '..' in repository:
        raise UploadValidationError('Specify a valid OWNER/REPOSITORY')
    if (not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]{0,127}', branch) or '..' in branch or
        '//' in branch or branch.endswith(('/', '.', '.lock'))):
        raise UploadValidationError('Specify a valid branch name')
    return safe_path(destination)


def review(source, member, repository, destination, branch):
    destination = validate_target(repository, destination, branch)
    data = selected_content(source, member)
    content_hash = hashlib.sha256(data).hexdigest()
    reviewed = {'repository': repository, 'destination': destination, 'branch': branch,
                'bytes': len(data), 'sha256': content_hash}
    reviewed['confirmation'] = confirmation_digest(reviewed)
    return reviewed, data


def confirmation_digest(reviewed):
    binding = {key: reviewed[key] for key in ('repository', 'destination', 'branch', 'sha256')}
    return hashlib.sha256(json.dumps(binding, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def upload(reviewed, data, confirmation, token, opener=None):
    if validate_target(reviewed['repository'], reviewed['destination'], reviewed['branch']) != reviewed['destination']:
        raise UploadValidationError('The confirmed destination is not canonical; review again')
    if not confirmation or confirmation != confirmation_digest(reviewed):
        raise UploadValidationError('Confirmation does not match the current content and destination; review again')
    if hashlib.sha256(data).hexdigest() != reviewed['sha256']:
        raise UploadValidationError('Content changed after review; review again')
    if not token:
        raise UploadValidationError('Set GITHUB_TOKEN privately with permission to create repository contents')
    owner, repo = reviewed['repository'].split('/')
    path = urllib.parse.quote(reviewed['destination'], safe='/')
    url = f'https://api.github.com/repos/{owner}/{repo}/contents/{path}'
    body = json.dumps({'message': 'Add explicitly selected file', 'branch': reviewed['branch'],
                       'content': base64.b64encode(data).decode('ascii')}).encode()
    request = urllib.request.Request(url, data=body, method='PUT', headers={
        'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json',
        'Content-Type': 'application/json', 'X-GitHub-Api-Version': '2022-11-28'})
    opener = opener or urllib.request.build_opener(NoRedirect())
    try:
        with opener.open(request, timeout=20) as response:
            if response.status != 201:
                raise UploadFailure('GitHub did not confirm a new file; check the repository and branch')
    except urllib.error.HTTPError as exc:
        status = exc.code
        exc.close()
        if status in (409, 422):
            raise UploadFailure('GitHub refused creation: the path may already exist or the branch may have changed. No overwrite was requested.') from None
        if status in (401, 403, 404):
            raise UploadFailure('GitHub denied access or the repository/branch is unavailable. Check token permissions and destination.') from None
        raise UploadFailure('GitHub could not create the file. Check service status and try again after reviewing the destination.') from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise UploadFailure('Could not reach GitHub or the request timed out. Check whether the file was created before retrying.') from None
    return 'GitHub confirmed creation of the selected file.'
