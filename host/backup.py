#!/usr/bin/env python3
"""Encrypted, verified snapshots of Wpsass tenant databases and WordPress files."""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from provisioner import ROOT, SITE_RE, compose, tenant_dir


KEY_FILE = Path("/etc/wpsass/backup.key")
BACKUPS = ROOT / "backups"
MAGIC = b"WPS1"


def key() -> bytes:
    if not KEY_FILE.exists():
        KEY_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(KEY_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(secrets.token_bytes(32))
    value = KEY_FILE.read_bytes()
    if len(value) != 32:
        raise RuntimeError("Invalid backup key length")
    return value


def command_to_file(args: list[str], destination: Path) -> None:
    with destination.open("wb") as output:
        result = subprocess.run(args, stdout=output, stderr=subprocess.PIPE, timeout=600, check=False)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[-500:])


def encrypted_copy(source: Path, destination: Path) -> None:
    nonce = secrets.token_bytes(12)
    encryptor = Cipher(algorithms.AES(key()), modes.GCM(nonce)).encryptor()
    with source.open("rb") as plain, destination.open("wb") as encrypted:
        encrypted.write(MAGIC + nonce)
        while chunk := plain.read(1024 * 1024):
            encrypted.write(encryptor.update(chunk))
        encrypted.write(encryptor.finalize())
        encrypted.write(encryptor.tag)
        encrypted.flush()
        os.fsync(encrypted.fileno())


def verify_backup(path: Path) -> None:
    size = path.stat().st_size
    if size < 32:
        raise RuntimeError("Backup truncated")
    with path.open("rb") as encrypted:
        header = encrypted.read(16)
        if not header.startswith(MAGIC):
            raise RuntimeError("Unknown backup format")
        encrypted.seek(-16, os.SEEK_END)
        tag = encrypted.read(16)
        encrypted.seek(16)
        decryptor = Cipher(algorithms.AES(key()), modes.GCM(header[4:], tag)).decryptor()
        with tempfile.TemporaryFile() as plain:
            remaining = size - 32
            while remaining:
                chunk = encrypted.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise RuntimeError("Backup truncated")
                plain.write(decryptor.update(chunk))
                remaining -= len(chunk)
            decryptor.finalize()
            plain.seek(0)
            with tarfile.open(fileobj=plain, mode="r:gz") as archive:
                names = {member.name for member in archive}
                tenant_ok = {"manifest.json", "database.sql", "tenant.env"}.issubset(names) and any(name.startswith("wordpress/") for name in names)
                platform_ok = {"manifest.json", "database.sql", "platform.env"}.issubset(names)
                if not (tenant_ok or platform_ok):
                    raise RuntimeError("Backup contents incomplete")


def backup(site_id: str) -> Path:
    if not SITE_RE.fullmatch(site_id):
        raise ValueError("Invalid site id")
    directory = tenant_dir(site_id)
    if not (directory / "tenant.env").exists():
        raise RuntimeError("Tenant not provisioned")
    wordpress_id = compose(site_id, ["ps", "-q", "wordpress"]).strip()
    db_id = compose(site_id, ["ps", "-q", "db"]).strip()
    if not wordpress_id or not db_id:
        raise RuntimeError("Tenant containers not running")
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    work_root = ROOT / "backup-work"
    work_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = BACKUPS / f"{site_id}-{stamp}.wps1"
    with tempfile.TemporaryDirectory(dir=work_root) as temporary:
        work = Path(temporary)
        command_to_file(["docker", "exec", db_id, "sh", "-lc", 'MYSQL_PWD="$MARIADB_PASSWORD" exec mariadb-dump -u wordpress wordpress'], work / "database.sql")
        subprocess.run(["docker", "cp", wordpress_id + ":/var/www/html", str(work / "wordpress")], check=True, timeout=600, capture_output=True)
        (work / "manifest.json").write_text(json.dumps({"site_id": site_id, "created_at": stamp, "format": 1}))
        archive_path = work / "snapshot.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            for name in ("manifest.json", "database.sql", "wordpress"):
                archive.add(work / name, arcname=name)
            for name in ("tenant.env", "compose.yaml", "gateway.conf"):
                archive.add(directory / name, arcname=name)
        temporary_output = work / "encrypted.tmp"
        encrypted_copy(archive_path, temporary_output)
        verify_backup(temporary_output)
        os.chmod(temporary_output, 0o600)
        os.replace(temporary_output, destination)
    older = sorted(BACKUPS.glob(f"{site_id}-*.wps1"))[:-7]
    for path in older:
        path.unlink()
    return destination


def backup_platform() -> Path:
    BACKUPS.mkdir(mode=0o700, parents=True, exist_ok=True)
    work_root = ROOT / "backup-work"
    work_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination = BACKUPS / f"platform-{stamp}.wps1"
    with tempfile.TemporaryDirectory(dir=work_root) as temporary:
        work = Path(temporary)
        command_to_file(["docker", "exec", "wpsass-db-1", "pg_dump", "-U", "wpsass", "-d", "wpsass", "--no-owner", "--no-acl"], work / "database.sql")
        (work / "manifest.json").write_text(json.dumps({"component": "platform", "created_at": stamp, "format": 1}))
        archive_path = work / "snapshot.tar.gz"
        with tarfile.open(archive_path, "w:gz") as archive:
            archive.add(work / "manifest.json", arcname="manifest.json")
            archive.add(work / "database.sql", arcname="database.sql")
            archive.add(Path("/etc/wpsass/platform.env"), arcname="platform.env")
        temporary_output = work / "encrypted.tmp"
        encrypted_copy(archive_path, temporary_output)
        verify_backup(temporary_output)
        os.chmod(temporary_output, 0o600)
        os.replace(temporary_output, destination)
    for path in sorted(BACKUPS.glob("platform-*.wps1"))[:-7]:
        path.unlink()
    return destination


def main() -> None:
    if len(sys.argv) == 3 and sys.argv[1] == "verify":
        verify_backup(Path(sys.argv[2]))
        print("Backup integrity: ok")
        return
    if len(sys.argv) == 3 and sys.argv[1] == "backup":
        print(backup(sys.argv[2]))
        return
    if len(sys.argv) == 2 and sys.argv[1] == "backup-platform":
        print(backup_platform())
        return
    if len(sys.argv) == 2 and sys.argv[1] == "backup-all":
        print(backup_platform())
        for directory in sorted((ROOT / "sites").iterdir()):
            if SITE_RE.fullmatch(directory.name):
                print(backup(directory.name))
        return
    raise SystemExit("Usage: backup.py backup SITE_ID | backup-platform | backup-all | verify PATH")


if __name__ == "__main__":
    main()
