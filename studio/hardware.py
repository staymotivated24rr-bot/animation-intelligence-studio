"""Local hardware checks and bounded CPU defaults."""

import ctypes
import importlib.util
import os
import platform
import shutil
import subprocess
from functools import lru_cache

MIB = 1024**2
SCENE_BATCH_SIZE = 12
MOTION_WINDOW_SECONDS = 30


def cpu_threads():
    try:
        value = int(os.environ.get("STUDIO_CPU_THREADS", "2"))
    except ValueError:
        value = 2
    return min(max(1, value), 4, os.cpu_count() or 1)


def worker_environment():
    threads = str(cpu_threads())
    return dict(os.environ, OMP_NUM_THREADS=threads, OPENBLAS_NUM_THREADS=threads, MKL_NUM_THREADS=threads,
                OPENCV_FFMPEG_THREADS=threads, OPENCV_VIDEOIO_MSMF_ENABLE_HW_TRANSFORMS="0", PYTHONUTF8="1")


def memory_status():
    if os.name == "nt":
        from ctypes import wintypes

        class Memory(ctypes.Structure):
            _fields_ = [("size", wintypes.DWORD), ("load", wintypes.DWORD)] + [
                (key, ctypes.c_uint64) for key in (
                    "total", "available", "pagefile", "available_pagefile", "virtual",
                    "available_virtual", "available_extended_virtual",
                )
            ]

        value = Memory()
        value.size = ctypes.sizeof(value)
        if ctypes.WinDLL("kernel32", use_last_error=True).GlobalMemoryStatusEx(ctypes.byref(value)):
            return {"total_mib": value.total // MIB, "available_mib": value.available // MIB}
    elif platform.system() == "Linux":
        try:
            with open("/proc/meminfo", encoding="ascii") as entries:
                memory = dict((line.partition(":")[0], line.split()[1]) for line in entries if ":" in line)
            return {"total_mib": int(memory["MemTotal"]) // 1024,
                    "available_mib": int(memory["MemAvailable"]) // 1024}
        except (OSError, KeyError, ValueError, IndexError):
            pass
    return {}


@lru_cache(maxsize=1)
def cuda_driver():
    try:
        library = ctypes.WinDLL("nvcuda.dll") if os.name == "nt" else ctypes.CDLL("libcuda.so.1")
        version, count = ctypes.c_int(), ctypes.c_int()
        code = library.cuInit(0)
        if code:
            return {"initialized": False, "error": f"cuInit returned {code}"}
        if library.cuDriverGetVersion(ctypes.byref(version)) or library.cuDeviceGetCount(ctypes.byref(count)):
            return {"initialized": False, "error": "CUDA driver did not report version and device count"}
        return {"initialized": True, "version": f"{version.value//1000}.{version.value%1000//10}",
                "devices": count.value}
    except (OSError, AttributeError):
        return {"initialized": False, "error": "CUDA Driver API not found"}


def nvidia_inventory():
    query = "name,compute_cap,memory.total,memory.free,driver_version"
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu="+query, "--format=csv,noheader,nounits"],
                                capture_output=True, encoding="utf-8", errors="replace", timeout=3, check=True)
    except (OSError, subprocess.SubprocessError):
        return []
    devices = []
    for line in result.stdout.splitlines():
        fields = [item.strip() for item in line.split(",")]
        if len(fields) == 5:
            devices.append(dict(zip(("name","compute_capability","memory_mib","free_mib","driver"),fields)))
    return devices


def snapshot(workspace):
    disk_location = workspace if workspace.exists() else workspace.parent
    ram = memory_status()
    return {
        "logical_cpus": os.cpu_count(), "cpu_threads_per_stage": cpu_threads(),
        "mode": "CPU-first", "scene_batch_size": SCENE_BATCH_SIZE, "motion_window_seconds": MOTION_WINDOW_SECONDS,
        "ram": ram, "disk_free_mib": shutil.disk_usage(disk_location).free // MIB,
        "gpus": nvidia_inventory(), "cuda_driver": cuda_driver(), "nvcc": bool(shutil.which("nvcc")),
        "local_runtimes": {name: importlib.util.find_spec(name) is not None
                           for name in ("torch", "diffusers", "faster_whisper")},
    }
