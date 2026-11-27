"""Versioned, streaming encryption around the existing native ZIP archive."""

from __future__ import annotations

import os
import stat
import struct
import tempfile
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import BinaryIO, Iterator

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from deployment import portable

SCHEMA = "contextoctopus.encrypted-backup/1"
MAGIC = b"OCBACKUP"
VERSION = 1
KEY_BYTES = 32
TAG_BYTES = 16
CHUNK_BYTES = 1024 * 1024
# The per-invocation GCM plaintext bound, not an in-memory archive budget.
MAX_PLAINTEXT_BYTES = (1 << 36) - 32
HEADER = struct.Struct(">8sB12sQ")


class BackupCryptoError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _key_error() -> BackupCryptoError:
    return BackupCryptoError(
        "backup_key_invalid",
        "备份密钥必须是当前操作用户私有、无链接的32字节原始文件，且目录不能被其他用户写入。",
    )


def _profile_path(path: Path) -> None:
    # portable's Windows privacy contract depends on the private profile ACL.
    if portable.WINDOWS and not path.resolve().is_relative_to(Path.home().resolve()):
        raise BackupCryptoError(
            "backup_key_invalid", "Windows 加密备份工作文件和密钥须位于当前用户受保护的个人目录内。")


def key_path(root: Path, key_file: Path, *, destination: Path | None = None) -> Path:
    try:
        requested = Path(os.path.abspath(key_file))
        instance = Path(os.path.abspath(root))
        resolved = requested.resolve()
        resolved_root = instance.resolve()
        resolved_destination = destination.resolve() if destination is not None else None
    except (OSError, ValueError, RuntimeError) as error:
        raise _key_error() from error
    if requested.is_relative_to(instance) or resolved.is_relative_to(resolved_root):
        raise BackupCryptoError(
            "backup_key_location",
            "密钥必须独立保存在实例目录之外，不能放入 config/data/state/backups 或它们的链接路径。",
        )
    if resolved_destination == resolved:
        raise BackupCryptoError("backup_key_location", "备份归档不能覆盖备份密钥文件。")
    _profile_path(resolved)
    if requested.is_symlink():
        raise _key_error()
    try:
        if not portable.safe_parent(resolved.parent.lstat()):
            raise _key_error()
    except OSError as error:
        raise _key_error() from error
    return resolved


def checked_key(key: bytes) -> bytes:
    if not isinstance(key, bytes) or len(key) != KEY_BYTES:
        raise _key_error()
    return key


def read_key(root: Path, key_file: Path, *, destination: Path | None = None) -> bytes:
    try:
        path = key_path(root, key_file, destination=destination)
        before = path.lstat()
        if not portable.private_file(before) or before.st_size != KEY_BYTES:
            raise _key_error()
        flags = portable.no_follow(os.O_RDONLY) | getattr(os, "O_NONBLOCK", 0)
        descriptor = os.open(path, flags)
        with os.fdopen(descriptor, "rb") as stream:
            opened = os.fstat(stream.fileno())
            if not portable.private_file(opened) or not os.path.samestat(before, opened):
                raise _key_error()
            key = stream.read(KEY_BYTES + 1)
            after = os.fstat(stream.fileno())
        if (opened.st_size, opened.st_mtime_ns, opened.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise _key_error()
        return checked_key(key)
    except OSError as error:
        raise _key_error() from error


def _unlink_created(path: Path, identity: os.stat_result) -> None:
    try:
        if os.path.samestat(path.lstat(), identity):
            path.unlink()
    except FileNotFoundError:
        pass


def generate_key(root: Path, key_file: Path) -> dict[str, object]:
    path = key_path(root, key_file)
    try:
        descriptor = os.open(path, portable.no_follow(os.O_WRONLY | os.O_CREAT | os.O_EXCL), 0o600)
    except FileExistsError as error:
        raise BackupCryptoError("backup_key_exists", "密钥文件已存在，未覆盖；请保管旧密钥或选择新文件名。") from error
    except OSError as error:
        raise _key_error() from error
    identity = os.fstat(descriptor)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            if not portable.private_file(identity):
                raise _key_error()
            stream.write(AESGCM.generate_key(bit_length=256))
            stream.flush()
            os.fsync(stream.fileno())
        portable.fsync_directory(path.parent)
    except BaseException as error:
        _unlink_created(path, identity)
        if isinstance(error, OSError):
            raise _key_error() from error
        raise
    return {"created": True, "key_file": str(path), "bytes": KEY_BYTES, "algorithm": "AES-256-GCM"}


@contextmanager
def _reader(path: Path) -> Iterator[BinaryIO]:
    try:
        descriptor = os.open(path, portable.no_follow(os.O_RDONLY) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise BackupCryptoError("backup_format_invalid", "备份必须是可读取的普通文件。")
            yield stream
    except OSError as error:
        raise BackupCryptoError("backup_encryption_io", "备份文件读写失败，请检查路径、权限与磁盘空间。") from error


@contextmanager
def _temporary(parent: Path, prefix: str) -> Iterator[tuple[Path, BinaryIO]]:
    try:
        parent = work_parent(parent, create=True)
        descriptor, name = tempfile.mkstemp(prefix=prefix, dir=parent)
        path = Path(name)
        identity = os.fstat(descriptor)
        try:
            stream = os.fdopen(descriptor, "w+b")
        except BaseException:
            try:
                os.close(descriptor)
            finally:
                _unlink_created(path, identity)
            raise
        try:
            if not portable.private_file(identity):
                raise BackupCryptoError("backup_encryption_io", "无法建立私密的加密备份工作文件。")
            yield path, stream
        finally:
            try:
                stream.close()
            finally:
                _unlink_created(path, identity)
    except OSError as error:
        raise BackupCryptoError("backup_encryption_io", "备份文件读写失败，请检查路径、权限与磁盘空间。") from error


def work_parent(parent: Path, *, create: bool = False) -> Path:
    try:
        parent = parent.resolve()
        _profile_path(parent)
        if create:
            parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not portable.safe_parent(parent.lstat()):
            raise BackupCryptoError("backup_encryption_io", "加密备份工作目录必须由当前用户安全控制。")
        return parent
    except OSError as error:
        raise BackupCryptoError("backup_encryption_io", "备份工作目录不可用，请检查路径、权限与磁盘空间。") from error


def _chunks(stream: BinaryIO, count: int) -> Iterator[bytes]:
    while count:
        chunk = stream.read(min(CHUNK_BYTES, count))
        if not chunk:
            raise BackupCryptoError("backup_format_invalid", "备份文件已截断或在读取时发生变化。")
        count -= len(chunk)
        yield chunk


def is_encrypted(archive: Path) -> bool:
    with _reader(archive) as stream:
        prefix = stream.read(len(MAGIC))
    return bool(prefix) and (prefix == MAGIC or MAGIC.startswith(prefix))


def encrypt_archive(source: Path, destination: Path, key: bytes) -> None:
    checked_key(key)
    with _reader(source) as stream:
        size = os.fstat(stream.fileno()).st_size
        if size > MAX_PLAINTEXT_BYTES:
            raise BackupCryptoError("backup_too_large", "加密备份的 ZIP 载荷必须小于64 GiB。")
        nonce = os.urandom(12)
        header = HEADER.pack(MAGIC, VERSION, nonce, size)
        encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
        encryptor.authenticate_additional_data(header)
        with _temporary(destination.parent, ".oc-encrypted-") as (partial, output):
            output.write(header)
            for chunk in _chunks(stream, size):
                output.write(encryptor.update(chunk))
            if stream.read(1):
                raise BackupCryptoError("backup_format_invalid", "备份文件在加密时发生变化。")
            output.write(encryptor.finalize())
            output.write(encryptor.tag)
            output.flush()
            os.fsync(output.fileno())
            output.close()
            os.replace(partial, destination)
            portable.fsync_directory(destination.parent)


@contextmanager
def decrypted_archive(archive: Path, key: bytes, *, work_parent: Path) -> Iterator[Path]:
    checked_key(key)
    with ExitStack() as cleanup:
        with _reader(archive) as stream:
            header = stream.read(HEADER.size)
            if len(header) != HEADER.size:
                raise BackupCryptoError("backup_format_invalid", "加密备份头已截断或不是支持的 OC 加密备份。")
            magic, version, nonce, size = HEADER.unpack(header)
            if magic != MAGIC or version != VERSION:
                raise BackupCryptoError(
                    "backup_format_invalid", "不是支持的 OC 加密备份版本；明文 ZIP 恢复不要指定密钥。")
            if size > MAX_PLAINTEXT_BYTES:
                raise BackupCryptoError("backup_too_large", "加密备份的 ZIP 载荷必须小于64 GiB。")
            if os.fstat(stream.fileno()).st_size != HEADER.size + size + TAG_BYTES:
                raise BackupCryptoError("backup_format_invalid", "加密备份已截断、被追加或长度不符，未执行恢复。")
            stream.seek(HEADER.size + size)
            tag = stream.read(TAG_BYTES)
            stream.seek(HEADER.size)
            decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
            decryptor.authenticate_additional_data(header)
            plaintext, output = cleanup.enter_context(_temporary(work_parent, ".oc-decrypted-"))
            try:
                for chunk in _chunks(stream, size):
                    output.write(decryptor.update(chunk))
                output.write(decryptor.finalize())
            except InvalidTag as error:
                raise BackupCryptoError(
                    "backup_authentication_failed", "备份认证失败：密钥不匹配或文件已被篡改；未执行恢复。") from error
            output.flush()
            os.fsync(output.fileno())
            output.close()
        yield plaintext


__all__ = [
    "BackupCryptoError", "SCHEMA", "checked_key", "decrypted_archive",
    "encrypt_archive", "generate_key", "is_encrypted", "key_path", "read_key", "work_parent",
]
