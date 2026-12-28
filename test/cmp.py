#!/usr/bin/env python3
"""Compare bytes, diagnostics, status and stdin position with GNU diffutils 3.10."""
import collections, os, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()

def check(args, data=b"", locale="C.UTF-8", source=None, start=0, sink=None, fallback=False):
    argv = [str(root / "cmp"), *args]
    env = {"LC_ALL": locale, "PATH": "/usr/bin:/bin"}
    results = []
    for native in (False, True):
        command = argv
        executable = "/usr/bin/cmp"
        if native:
            executable = None
            command = [trace, "-qq", "-o", str(log), "-e", "trace=execve,execveat,read,write,writev",
                       "-E", "LD_LIBRARY_PATH"]
            if not fallback:
                command += ["-e", "inject=execve:error=ENOENT:when=1+"]
            command += argv
            env["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH", "")
        with (root / (source or "empty")).open("rb", buffering=0) as file:
            file.seek(start)
            p = subprocess.run(command, executable=executable, cwd=root, env=env, timeout=5,
                               stdin=file if source else None, input=None if source else data,
                               stdout=sink or subprocess.PIPE, stderr=subprocess.PIPE)
            results.append((p.returncode, p.stdout, p.stderr, file.tell()))
    calls = log.read_text(errors="replace")
    assert calls.count("execve(") == (2 if fallback else 1) and "execveat(" not in calls, (args, calls)
    if fallback:
        before, found, _ = calls.partition('execve("/usr/bin/cmp"')
        assert found and "read(0," not in before and "write(" not in before and "writev(" not in before, (args, calls)
    assert results[0] == results[1], (args, locale, source, start, results)
    counts["handover" if fallback else "native"] += 1

with tempfile.TemporaryDirectory(prefix="bt-cmp-") as temp:
    root = Path(temp)
    log = root / "trace"
    (root / "cmp").symlink_to(binary)
    (root / "dir").mkdir()
    (root / "missing-link").symlink_to("missing")
    for name, data in (("sample.txt", b"hello\n"), ("sample_copy.txt", b"hello\n"), ("empty", b""),
                       ("different", b"hell!\n"), ("prefix", b"hel"), ("longer", b"hello\nmore"),
                       ("a b", b"\0\x80"), ("a\nb", b"\0\xff"), ("-dash", b"hello\n")):
        (root / name).write_bytes(data)
    os.link(root / "sample.txt", root / "hard")
    (root / "soft").symlink_to("sample.txt")
    for pair in (["sample.txt", "sample_copy.txt"], ["sample.txt", "different"], ["prefix", "sample.txt"],
                 ["longer", "sample.txt"], ["empty", "empty"], ["empty", "sample.txt"], ["sample.txt", "empty"],
                 ["hard", "soft"], ["dir", "dir/."], ["a b", "a\nb"], ["dir", "sample.txt"], ["sample.txt", "dir"],
                 ["missing", "sample.txt"], ["sample.txt", "missing-link"], ["missing", "missing"],
                 ["", "sample.txt"], ["sample.txt/no", "dir"], ["--", "-dash", "sample.txt"]):
        for flags in ([], ["-s"], ["-b"]):
            check(flags + pair)
    for args in ([], ["-s"], ["--"], ["--quiet", "sample.txt", "different"], ["--silent", "dir", "empty"],
                 ["--print-bytes", "different", "sample.txt"], ["different", "-s", "sample.txt"],
                 ["-sb", "different", "sample.txt"], ["-n0", "dir", "sample.txt"], ["-n", "0", "empty", "missing"],
                 ["--bytes=4", "sample.txt", "different"], ["-n5", "sample.txt", "different"],
                 ["-n5", "-n4", "sample.txt", "different"], ["-n4", "-n5", "sample.txt", "different"]):
        check(args)
    for locale in ("C", "C.UTF-8"):
        for args in (["sample.txt"], ["-", "sample.txt"], ["sample.txt", "-"], ["-"], ["-", "-"],
                     ["-s", "sample.txt"], ["-b", "sample.txt", "-"], ["-n3", "sample.txt", "-"]):
            for data in (b"", b"hello\n", b"hel", b"hell\x00", b"hello\nmore"):
                check(args, data, locale)
    for i, j in ((0, 1), (8, 9), (10, 13), (32, 65), (127, 128), (157, 180), (254, 255)):
        (root / "byte").write_bytes(bytes([i]))
        check(["-b", "byte"], bytes([j]), "C")
    for size in (4095, 4096, 4097, 8192, 65536):
        prefix = (b"x\0\xfe\n" * 16384)[:size]
        (root / "left").write_bytes(prefix)
        (root / "right").write_bytes(prefix + b"z")
        for flags in ([], ["-s"], ["-n", str(size)]):
            check(flags + ["left", "right"])
        (root / "left").write_bytes(prefix + b"\n")
        for flags in ([], ["-s"], ["-b"], ["-n", str(size + 1)]):
            check(flags + ["left", "right"], locale="C")
        check(["left"], prefix + b"\n")
    for args in (["-"], ["left"], ["sample.txt"], ["-s", "sample.txt"], ["-sn4", "sample.txt"],
                 ["-", "dir"], ["dir", "-"], ["-s", "empty"], ["-n", "4097", "right"]):
        for start in (0, 7):
            check(args, source="left", start=start)
    # Byte nine differs. A leading zero selects octal and the smallest repeated limit wins.
    for flags in (["-n", "010"], ["-bn011"], ["--bytes=00010"], ["-sn010"], ["-n011", "-n010"],
                  ["-n9", "--bytes=010"], ["-n010", "-n9"], ["-n010", "-n7"]):
        check([*flags, "longer"], b"hello\nmoXe")
    # Compare the stdin position too, including zero, block boundaries and the largest signed limit.
    for limit in ("00", "0" * 40 + "10", "07777", "010000", "010001", "0" + "7" * 21):
        check(["-n", limit, "right"], source="left")
        check(["--bytes=" + limit, "-", "right"], source="left", start=7)
    for flags in (["-n010", "-n9"], ["-n9", "-n010"], ["-n010", "-n7"]):
        check([*flags, "right"], source="left")
    # Even a zero limit cannot hide a later invalid or unsupported value.
    for limit in ("", "08", "009", "010K", "010b", "0x10", "0b10", "+010", "-010", " 010",
                  "01" + "0" * 21, "0" + "7" * 22):
        check(["-n", limit, "right"], source="left", start=7, fallback=True)
        check(["-n00", "--bytes=" + limit, "right"], source="left", fallback=True)
    for device in ("/dev/null", "/dev/full"):
        with open(device, "wb") as sink:
            check(["prefix", "sample.txt"], sink=sink)
            check(["sample.txt", "different"], sink=sink)
    for args in (["-l", "sample.txt", "different"], ["-i1", "sample.txt", "different"],
                 ["sample.txt", "different", "1"], ["-n1K", "sample.txt", "different"],
                 ["--unknown"], ["-n9223372036854775808", "sample.txt", "different"], ["-s", "-l", "empty", "empty"], ["--version"]):
        check(args, fallback=True)
    p = subprocess.run([trace, "-qq", "-o", str(log), "-e", "trace=execve,faccessat,faccessat2",
                        "-e", "inject=faccessat,faccessat2:error=ENOENT", "-e", "inject=execve:error=ENOENT:when=1+",
                        str(root / "cmp"), "--help"], capture_output=True, timeout=5)
    assert p.returncode == 0 and p.stdout.startswith(b"Usage: cmp ") and not p.stderr, p
    # Restrict fault injection to the first input so startup reads cannot be affected.
    for fault in ("read:error=EINTR:when=1", "read:error=EIO", "close:error=EIO"):
        for flags in ([], ["-s"]):
            results = []
            for app in ("/usr/bin/cmp", str(root / "cmp")):
                p = subprocess.run([trace, "-qq", "-o", str(log), "-P", str(root / "sample.txt"),
                                    "-e", "trace=read,close", "-e", "inject=" + fault, "-E", "LD_LIBRARY_PATH",
                                    app, *flags, "sample.txt", "sample_copy.txt"], cwd=root, capture_output=True,
                                   env={"LC_ALL": "C", "LD_LIBRARY_PATH": os.environ.get("LD_LIBRARY_PATH", "")},
                                   timeout=5)
                assert "INJECTED" in log.read_text()
                results.append((p.returncode, p.stdout, p.stderr.replace(os.fsencode(app), b"cmp")))
            assert results[0] == results[1] and results[0][0] == 2, (flags, fault, results)
            counts["fault"] += 1
print("GNU matches", dict(counts))
