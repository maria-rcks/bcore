#!/usr/bin/env python3
"""Run nproc and printenv with only bcore installed. Use unshare -Ur python3 test/standalone.py ./bcore."""
import os, shutil, subprocess, sys, tempfile
from pathlib import Path

def run(tool, *args, env=None, stdout=subprocess.PIPE, argv0=None):
    def enter():
        os.chroot(root)
        os.chdir("/")
    p = subprocess.run([argv0 or tool, *args], executable="/bin/" + tool, env=env or {}, preexec_fn=enter,
                       stdout=stdout, stderr=subprocess.PIPE, timeout=5)
    return p.returncode, p.stdout, p.stderr

with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    (root / "bin").mkdir()
    shutil.copyfile(sys.argv[1], root / "bin/bcore")
    (root / "bin/bcore").chmod(0o755)
    for tool in ("nproc", "printenv"):
        (root / "bin" / tool).symlink_to("bcore")
        status, out, err = run(tool, "--help")
        assert status == 0 and out.startswith(b"Usage: " + tool.encode()) and not err
        status, out, err = run(tool, "--bad-option" if tool == "nproc" else "--version")
        assert (status == 1 and not out and b"unrecognized option" in err) if tool == "nproc" else (status == 0 and out == b"printenv (bcore)\n")

    assert run("nproc") == (0, b"%d\n" % len(os.sched_getaffinity(0)), b"")
    (root / "proc").mkdir()
    (root / "proc/stat").write_text("cpu  1 2\ncpu0 1 2\ncpu2 0 0\nintr 0\n")
    assert run("nproc", "--all") == (0, b"2\n", b"")
    cpu = root / "sys/devices/system/cpu"
    cpu.mkdir(parents=True)
    (cpu / "possible").write_text("0-3,8,12-15\n")
    assert run("nproc", "--all", "--ignore=2", env={"OMP_THREAD_LIMIT": "1"}) == (0, b"7\n", b"")

    env = {b"A": b"one=two\nthree", b"B": b"", b"-0": b"\xff"}
    assert run("printenv", "-0", env=env) == (0, b"A=one=two\nthree\0B=\0-0=\xff\0", b"")
    assert run("printenv", "B", "missing", "-0", "B", env=env) == (1, b"\n\xff\n\n", b"")
    for args in (["--bad-option"], ["-00", "--nu", "--unexpected=1"], ["--bad", "--help"],
                 ["--n=1"], ["--=x"], ["--he=1"], ["--v=1"], ["-0x"], [b"--\xff"]):
        gnu = subprocess.run(["printenv", *args], executable="/usr/bin/printenv", env=env, capture_output=True)
        assert gnu.returncode == 2 and not gnu.stdout and gnu.stderr
        assert run("printenv", *args, env=env) == (2, b"", gnu.stderr), args
    for name in ("/bin/printenv", "/tmp/.libs/printenv", "/tmp/.libs/lt-printenv"):
        gnu = subprocess.run([name, "--unknown"], executable="/usr/bin/printenv", env={}, capture_output=True)
        assert run("printenv", "--unknown", argv0=name) == (2, b"", gnu.stderr)
        assert run("printenv", "--help", argv0=name)[0] == 0
    env[b"--bad-option"] = b"value"
    assert run("printenv", "--", "--bad-option", env=env) == (0, b"value\n", b"")
    assert run("printenv", "--n", "B", "--bad-option", env=env) == (0, b"\0value\0", b"")
    env = {f"VAR_{i}": str(i) for i in range(4096)}
    assert run("printenv", "-0", "VAR_4095", env=env) == (0, b"4095\0", b"")
    with open("/dev/full", "wb") as full:
        for size in (4095, 4096, 65536):
            env = {"A": "x" * size}
            gnu = subprocess.run(["printenv", "A"], executable="/usr/bin/printenv", env=env,
                                 stdout=full, stderr=subprocess.PIPE)
            assert run("printenv", "A", env=env, stdout=full) == (2, None, gnu.stderr)
print("nproc and printenv passed without originals")
