"""Byte-level integrity; never rewrites source files."""
import hashlib

def compute_sha256(filepath):
    with open(filepath, 'rb') as stream:
        return compute_stream_sha256(stream)


def compute_stream_sha256(stream):
    """Hash from the current position without closing a caller-owned binary stream."""
    sha256 = hashlib.sha256()
    for chunk in iter(lambda: stream.read(65536), b''):
        sha256.update(chunk)
    return sha256.hexdigest()
