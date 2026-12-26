#!/usr/bin/env python3
"""Compare numeric chown with GNU as an ordinary user. Only disposable files are changed."""
import os, re, stat, subprocess, sys, tempfile
from pathlib import Path

if os.geteuid() == 0:
    sys.exit("Run this test as an ordinary user.")
uid, gid = os.getuid(), os.getgid()
other = next((g for g in os.getgroups() if g != gid), None)
forced = f"+{uid}:+{gid}"
env = {"LC_ALL": "C.UTF-8", "PATH": "/usr/bin:/bin"}

def run(args, native, fault=None):
    # Reset the files before each run. A same-owner chown still clears set-ID bits.
    for name in ("file", "dir/file", "-name"):
        (root / name).write_bytes(b"payload")
        (root / name).chmod(0o6755)
    (root / "plain").write_bytes(b"plain")
    (root / "plain").chmod(0o600)
    if (root / "plain").stat().st_gid != gid:
        os.chown(root / "plain", -1, gid)
    if native:
        # Deny any attempt to exec the original. Record the actual ownership syscalls.
        command = ["strace", "-qq", "-o", "trace", "-e", "trace=execve,chown,lchown,fchown,fchownat,openat,faccessat,faccessat2",
                   "-e", "inject=execve:error=ENOENT:when=1+", "-E", "LD_LIBRARY_PATH"]
        if fault:
            command += ["-e", "inject=" + fault]
        command.append("./chown")
        child_env = dict(env, PATH=os.environ["PATH"], LD_LIBRARY_PATH=os.environ.get("LD_LIBRARY_PATH", ""))
    else:
        command, child_env = ["/usr/bin/chown"], env
    p = subprocess.run(command + args, cwd=root, env=child_env, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=5)
    state = []
    for name in ("file", "dir/file", "-name", "plain"):
        path = root / name
        s = path.stat()
        state.append((s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode), path.read_bytes()))
    return p.returncode, p.stdout, p.stderr, state

with tempfile.TemporaryDirectory(prefix="bt-chown-") as directory:
    root = Path(directory)
    (root / "chown").symlink_to(Path(sys.argv[1]).resolve())
    (root / "dir").mkdir()
    (root / "shut").mkdir(mode=0)
    (root / "link").symlink_to("file")
    (root / "parent").symlink_to("dir")
    (root / "dead").symlink_to("missing")
    os.mkfifo(root / "fifo")
    cases = [
        ([f"+{uid}", "file"], 1), ([f":+{gid}", "file"], 1),
        ([forced, "file", "dir//file", "./file"], 3),
        (["--", forced, "-name", str(root / "file")], 2),
        ([forced, "no such", "file", "file///", "dir/file", "", "it's gone"], 2),
        ([forced, "shut/file", "file", "x" * 256, "bad\nname"], 1),
        ([f"+00{uid}:+00{gid}", "file"], 1),
        (["+4294967294", "file", "missing"], 1), ([":+4294967294", "file"], 1),
    ]
    if other is not None:
        cases.append(([f":+{other}", "plain"], 1))
    # Bare decimal IDs can also be names. Test them only with unambiguous local accounts.
    switch = Path("/etc/nsswitch.conf")
    if switch.is_file() and all(any(line.split() == [key, b"files"] for line in switch.read_bytes().splitlines())
                                for key in (b"passwd:", b"group:")) and all(
            not any(line.startswith(b"%d:" % number) for line in Path(path).read_bytes().splitlines())
            for path, number in [("/etc/passwd", uid), ("/etc/group", gid)]):
        cases.extend([([str(uid), "file"], 1), ([f":{gid}", "file"], 1), ([f"{uid}:{gid}", "file"], 1)])
    for args, count in cases:
        expected = run(args, False)
        actual = run(args, True)
        trace = (root / "trace").read_text()
        assert actual == expected, (args, actual, expected)
        assert trace.count("execve(") == 1 and trace.count("fchownat(") == count, (args, trace)
        spec = args[1] if args[0] == "--" else args[0]
        owner, _, group = spec.partition(":")
        ids = (int(owner or -1), int(group or -1))
        calls = re.findall(r'fchownat\(\d+, "", (\d+|-1), (\d+|-1), AT_EMPTY_PATH\)', trace)
        assert [(int(u), int(g)) for u, g in calls] == [ids] * count, (args, trace)
        if other is not None and args[-1] == "plain":
            assert actual[0] == 0 and actual[3][-1][1] == other

    unsupported = [[forced, "missing", "file", name] for name in ("link", "dead", "parent/file", "dir", "fifo")]
    unsupported += [[spec, "file"] for spec in ("name", ":", "1:", "1:2:3", "+4294967295", "1x", ":+")]
    unsupported += [[forced, "file", "-R"], ["-h", forced, "file"], ["--reference=file", "plain"]]
    for args in unsupported:
        status, out, err, state = run(args, True)
        trace = (root / "trace").read_text()
        assert status == 127 and not out and err.startswith(b"bcore: cannot start the original chown:"), (args, err)
        assert "chown(" not in trace and "fchownat(" not in trace and state[0][2] == 0o6755, (args, trace)
    # An error preparing a later file must not change earlier files. A failure of the
    # ownership syscall itself must be reported, and later operands must still run.
    args = ["--", forced, "file", "-name", "dir/file"]
    status, out, err, state = run(args, True, "openat:error=EMFILE:when=2")
    assert status == 127 and not out and b"cannot start the original chown" in err, (status, err, (root / "trace").read_text())
    assert all(s[2] == 0o6755 for s in state[:3]) and "fchownat(" not in (root / "trace").read_text()
    status, out, err, state = run(args, True, "fchownat:error=EPERM:when=2")
    assert status == 1 and not out and err == b"chown: changing ownership of '-name': Operation not permitted\n"
    assert [s[2] for s in state[:3]] == [0o755, 0o755, 0o6755]
    status, out, err, _ = run(["--help"], True, "faccessat,faccessat2:error=ENOENT")
    assert status == 0 and out.startswith(b"Usage: chown") and not err
    (root / "shut").chmod(0o700)
    print(len(cases), "native cases,", len(unsupported), "whole-call handovers, alternate group", other)
