"""Detector de memorias con capacidad falsa (Fake USB/SD) estilo H2testw / F3.

Escribe archivos de prueba con patrón determinista + hash SHA-256 en el espacio
libre (o en muestras escalonadas) y los vuelve a leer para comprobar si la
memoria está sobrescribiendo silenciosamente o devolviendo datos corruptos.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .safety import SafetyGuard


@dataclass
class FakeCapacityResult:
    completed: bool
    is_fake: bool
    reported_free_bytes: int
    tested_bytes: int
    verified_valid_bytes: int
    corrupted_at_bytes: int | None
    write_speed_mb_s: float
    read_speed_mb_s: float
    message: str


def _make_pattern_block(chunk_index: int, block_size: int) -> bytes:
    """Genera un bloque pseudoaleatorio determinista único por índice."""
    seed = f"REPARAR-USB-VERIFY-CHUNK-{chunk_index:08d}".encode("ascii")
    digest = hashlib.sha256(seed).digest()
    repeats = (block_size // len(digest)) + 1
    header = chunk_index.to_bytes(8, "little")
    payload = (header + digest * repeats)[:block_size]
    return payload


def test_real_capacity(
    drive_letter: str,
    max_test_mb: int = 256,
    chunk_mb: int = 16,
    progress_cb: Callable[[str, int], None] | None = None,
) -> FakeCapacityResult:
    """Ejecuta una verificación real de escritura/lectura segura en carpeta temporal.

    - Crea una carpeta temporal oculta `__reparar_usb_captest__` en el espacio libre.
    - Escribe bloques de `chunk_mb` MB hasta cubrir el espacio libre o `max_test_mb`.
    - Vuelve a leer todos los bloques verificando su SHA-256 exacto.
    - Limpia automáticamente todos los archivos de prueba al terminar.
    """
    try:
        root = SafetyGuard.safe_drive_root(drive_letter)
    except Exception as exc:
        return FakeCapacityResult(False, False, 0, 0, 0, None, 0.0, 0.0, str(exc))

    if not root.exists():
        return FakeCapacityResult(
            False,
            False,
            0,
            0,
            0,
            None,
            0.0,
            0.0,
            f"La unidad {drive_letter}: no es accesible para prueba de capacidad.",
        )

    usage = shutil.disk_usage(root)
    free_bytes = max(0, usage.free - (8 * 1024 * 1024))  # margen de 8 MB
    if free_bytes < 4 * 1024 * 1024:
        return FakeCapacityResult(
            False,
            False,
            usage.free,
            0,
            0,
            None,
            0.0,
            0.0,
            "Espacio libre insuficiente (< 4 MB) para ejecutar prueba de integridad.",
        )

    target_bytes = min(free_bytes, max_test_mb * 1024 * 1024)
    chunk_bytes = max(1 * 1024 * 1024, min(chunk_mb * 1024 * 1024, target_bytes))
    num_chunks = max(1, target_bytes // chunk_bytes)

    test_dir = root / "__reparar_usb_captest__"
    test_dir.mkdir(exist_ok=True)

    expected_hashes: list[tuple[Path, str, int]] = []
    tested_bytes = 0
    write_start = time.perf_counter()

    try:
        # Fase 1: Escritura verificable
        for idx in range(num_chunks):
            file_path = test_dir / f"chunk_{idx:05d}.bin"
            hasher = hashlib.sha256()
            written = 0
            sub_block = 1024 * 1024  # 1 MB
            with open(file_path, "wb") as fh:
                while written < chunk_bytes:
                    piece_len = min(sub_block, chunk_bytes - written)
                    data = _make_pattern_block(idx * 1000 + (written // sub_block), piece_len)
                    fh.write(data)
                    hasher.update(data)
                    written += piece_len
                fh.flush()
                os.fsync(fh.fileno())
            expected_hashes.append((file_path, hasher.hexdigest(), written))
            tested_bytes += written
            if progress_cb:
                pct = int(((idx + 1) / (num_chunks * 2)) * 100)
                progress_cb(
                    f"Escribiendo bloque {idx + 1}/{num_chunks} ({tested_bytes // (1024**2)} MB)...",
                    pct,
                )

        write_elapsed = max(0.01, time.perf_counter() - write_start)
        write_speed = round((tested_bytes / (1024**2)) / write_elapsed, 2)

        # Fase 2: Lectura y verificación de integridad
        read_start = time.perf_counter()
        valid_bytes = 0
        corrupted_at: int | None = None

        for idx, (file_path, expected_digest, size) in enumerate(expected_hashes):
            hasher = hashlib.sha256()
            with open(file_path, "rb") as fh:
                while True:
                    buf = fh.read(1024 * 1024)
                    if not buf:
                        break
                    hasher.update(buf)
            actual_digest = hasher.hexdigest()
            if actual_digest == expected_digest:
                valid_bytes += size
            else:
                if corrupted_at is None:
                    corrupted_at = valid_bytes
                break
            if progress_cb:
                pct = 50 + int(((idx + 1) / num_chunks) * 50)
                progress_cb(f"Verificando integridad bloque {idx + 1}/{num_chunks}...", pct)

        read_elapsed = max(0.01, time.perf_counter() - read_start)
        read_speed = round((max(valid_bytes, 1) / (1024**2)) / read_elapsed, 2)

        is_fake = corrupted_at is not None
        if is_fake:
            real_mb = round(valid_bytes / (1024**2), 1)
            msg = (
                f"¡CAPACIDAD FALSA O CORRUPCIÓN DETECTADA! Los datos se corrompen después de "
                f"~{real_mb} MB probados (posible memoria clonada o bloques NAND defectuosos)."
            )
        else:
            tested_mb = round(tested_bytes / (1024**2), 1)
            msg = (
                f"Integridad verificada: {tested_mb} MB escritos y leídos sin errores "
                f"(Escritura: {write_speed} MB/s | Lectura: {read_speed} MB/s)."
            )

        return FakeCapacityResult(
            completed=True,
            is_fake=is_fake,
            reported_free_bytes=usage.free,
            tested_bytes=tested_bytes,
            verified_valid_bytes=valid_bytes,
            corrupted_at_bytes=corrupted_at,
            write_speed_mb_s=write_speed,
            read_speed_mb_s=read_speed,
            message=msg,
        )
    except OSError as exc:
        return FakeCapacityResult(
            completed=False,
            is_fake=False,
            reported_free_bytes=usage.free,
            tested_bytes=tested_bytes,
            verified_valid_bytes=0,
            corrupted_at_bytes=tested_bytes if tested_bytes > 0 else None,
            write_speed_mb_s=0.0,
            read_speed_mb_s=0.0,
            message=f"Error de E/S durante prueba de capacidad: {exc}",
        )
    finally:
        shutil.rmtree(test_dir, ignore_errors=True)
