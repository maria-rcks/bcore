#!/usr/bin/env python3
"""Compare xargs with GNU findutils 4.10.0, using disposable argument printers.

xargs.py OURS                       fixed calls, each checked not to start the original (needs strace)
xargs.py OURS ORIGINALS SECONDS     random calls: every option, odd input, several processes
"""
import collections, contextlib, os, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()
printer = ["/bin/sh", "-c", 'echo "$#"; for arg do printf "%s\\0" "$arg"; done', "_"]

def check(args, data=b"", *, path="/bin:/sbin", locale="C.UTF-8", pipe=False, directory=False, handover=False):
    argv = [str(root / "xargs"), *args]
    results = []
    for native in (False, True):
        env = {"LC_ALL": locale, "PATH": path}
        executable = "/usr/bin/xargs"
        command = argv
        if native:
            executable = None
            # Trace the parent alone. Block replacement of xargs, allow spawning its children.
            events = "execve,execveat"
            if handover:
                events += ",read,readv,lseek,clone,clone3,fork,vfork"
            command = [trace, "-qq", "-o", str(log), "-e", "trace=" + events, "-E", "LD_LIBRARY_PATH"]
            if not handover:
                command += ["-e", "inject=execve:error=ENOENT:when=1+", "-e", "inject=execveat:error=ENOENT"]
            command += argv
            env["LD_LIBRARY_PATH"] = os.environ.get("LD_LIBRARY_PATH", "")
        with contextlib.ExitStack() as stack:
            if directory:
                file = os.open(root, os.O_RDONLY)
                stack.callback(os.close, file)
            else:
                file = stack.enter_context((root / "input").open("w+b", buffering=0))
                file.write(data)
                file.seek(0)
            p = subprocess.run(command, executable=executable, cwd=root, env=env, timeout=10,
                               stdin=None if pipe else file, input=data if pipe else None, capture_output=True)
            results.append((p.returncode, p.stdout, p.stderr, None if pipe or directory else file.tell()))
    calls = log.read_text(errors="replace")
    assert calls.count("execve(") == 1 + handover and "execveat(" not in calls, (args, calls)
    if handover:
        assert 'execve("/usr/bin/xargs"' in calls, calls
        before = calls.split('execve("/usr/bin/xargs"', 1)[0]
        assert not any(line.startswith(("read(0,", "readv(0,", "lseek(0,", "clone(", "clone3(", "fork(", "vfork("))
                       for line in before.splitlines()), (args, before)
    assert results[0] == results[1], (args, data[:50], [(rc, len(out), out[:80], err, at) for rc, out, err, at in results])
    counts["handovers" if handover else "native"] += 1
    return results[1][:3]

def random_calls(original, seconds):
    import random, time
    seed = int(time.time()) * 100 + os.getpid() % 100; r = random.Random(seed); print("seed", seed); end = time.time() + seconds; count = 0; bad = {}
    piece = [b"a", b"b c", b"dd", b" ", b"  ", b"\t", b"\n", b"\n", b"\n\n", b" \n", b"'q r'", b'"s t"', b"\\ ", b"\\\\", b"x:y", b",", b"\0", b"\0", b"EOF", b"_", b"{}", b"\xc3\xa9", b"-n", b"$v", b"long" * 9, b"\v", b"\r", b"e=f", b"#", b"~"]
    rare = [b"'", b'"', b"\\"]
    options = "-0 -0 -r -t -x -n1 -n2 -n3 -L1 -L2 -l -l2 -I{} -I{} -I{} -IX -i --replace --replace=X -P1 -P2 -P0 -P4 -d, -d\\n -d\\0 -d\\t -d\\x2c -d\\054 -dab -d\\q -EEOF -eEOF -e --eof=_ -s20 -s30 -s60 -s5 -s0 -s9999999 -aargs --arg-file=gone --max-args=2 --max-lines=1 --max-procs=2 --no-run-if-empty --null --delimiter=, --exit --verbose -n0 -nx -P-1 --bogus -y --max --process-slot-var=SLOT --process-slot-var= --process-slot-var=PATH -L1 -n3 -s12 -s4294967297 -P99999999999 -n+1 -s0099999999 --rep".split()
    with tempfile.TemporaryDirectory(prefix="bt-xargs-") as temp:
        open(temp + "/args", "w").write("one two\nthree\n"); open(temp + "/show", "w").write("#!/bin/sh\nprintf '%s;' \"$#\" \"$@\" | { IFS= read -r x || :; cat >/dev/null; printf '<%s>\\n' \"$x\"; }\n"); os.chmod(temp + "/show", 0o755)
        while time.time() < end:
            data = b"".join(r.choices(piece + (rare if r.random() < .1 else []), k=r.choice([0, 1, 2, 3, 5, 8, 13, 40]))) + r.choice([b"", b"\n"]); args = r.choices(options, k=r.choice([0, 1, 1, 2, 2, 3]))
            args += r.choice([[], ["echo"], ["echo", "{}", "x{}y{}"], ["./show"], ["./show", "a b", "{}"], ["./show", "X", "{}X"], ["sh", "-c", "exit $1", "_"], ["sh", "-c", 'case $1 in a) exit 1;; dd) exit 255;; esac', "_"], ["nosuch"], ["./args"], ["sh", "-c", "kill -9 $$"], ["cat"], ["{}"], ["sh", "-c", "echo ${SLOT-none}", "_"]])
            if any("SLOT" in a for a in args) and any(a.startswith(("-P", "--max-p")) for a in args): continue  # which one is done first is luck
            got = []; pipe = r.random() < .4
            for exe in (original + "/xargs", str(binary)):
                f = open(temp + "/in", "w+b", buffering=0); f.write(data); f.seek(0)
                try: p = subprocess.run(["xargs", *args], executable=exe, cwd=temp, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8"}, stdin=None if pipe else f, input=data if pipe else None, capture_output=True, timeout=10); o = [p.returncode, p.stdout, p.stderr, None if pipe else f.tell()]
                except subprocess.TimeoutExpired: o = ["timeout", b"", b"", 0]
                f.close()
                if any(a.startswith(("-P", "--max-p")) for a in args): o[1] = b"".join(sorted(o[1].splitlines(True))); o[2] = b"".join(sorted(set(o[2].splitlines(True)))); o[3] = None
                if o[0] in (126, 127): o[3] = None
                o[2] = b"".join(sorted(o[2].splitlines(True)))  # a command and xargs write at once
                got.append(o)
            count += 1
            if any(a.startswith(("-P", "--max-p")) for a in args) and got[0][0] in (124, 125): continue  # how many had begun
            # Two that write to one place at once can mix within a line.
            if got[0] != got[1] and [sorted(x[2]) for x in got][0] == [sorted(x[2]) for x in got][1] and got[0][:2] == got[1][:2]: continue
            if got[0] != got[1]: bad.setdefault(tuple(sorted(a[:3] for a in args if a.startswith("-")))[:3], (args, data, "pipe" if pipe else "file", *got))
    print("cases", count, "distinct differences", len(bad))
    for x in sorted(bad.values(), key=lambda x: (len(x[0]), len(x[1])))[:int(os.environ.get("SHOW", "10"))]: print(f"\n{x[0]} {x[1][:200]} {x[2]}\n  gnu  {str(x[3])[:400]}\n  ours {str(x[4])[:400]}")
    sys.exit(1 if bad else 0)

if len(sys.argv) > 3: random_calls(sys.argv[2], float(sys.argv[3]))

with tempfile.TemporaryDirectory(prefix="bt-xargs-") as temp:
    root = Path(temp)
    (root / "xargs").symlink_to(binary)
    log = root / "calls"
    (root / "plain").touch(mode=0o600)
    (root / "script").write_text('printf "arg=%s\\n" "$@"\n')
    (root / "script").chmod(0o700)
    # bos blood/tool_coverage.py
    assert check(["-n", "1", "/bin/sh", "-c", "echo item:$1", "_"], b"one\ntwo\n", pipe=True) == (
        0, b"item:one\nitem:two\n", b"")
    for data in (b"", b" \t \n\n", b"alpha beta\ngamma", b"a 'b c' d\"e f\"g '' \"\"\n",
                 b"a\\ b 'a\\b' \"a\\b\" \\' \\\\ \\\nfoo", b"..\n--\n$*; \xff\n", b"x \"\"", b"\\", b"x\\",
                 b"\v\f\rA\tB\vC\fD\rE\n", b"x\0y a\0b", b"\0\0\0", b"x a'bad", b"'\n", b"'abc\nxyz",
                 b'one two "bad\nskip\n', b'a "bad', b"ok " + b"x" * 4089 + b"\\ z last\n"):
        for flags in ([], ["-rn1"], ["--max-args=2", "--no-run-if-empty"]):
            check(flags + printer, data)
    for data in (b"", b"\0", b"a\0\0b\0", b"\0x", b"one two\0b\nc\0'\"\\\0\xff", b"x" * 4095 + b"\0\0y"):
        for flags in (["-0"], ["-0rn1"], ["--null", "--max-args", "2"]):
            check(flags + printer, data)
    # Escaped NUL is equivalent to -0. Empty items still count with -r.
    for flags in (["-d", r"\0"], [r"-d\0"], [r"--delimiter=\0"], ["--delimiter", r"\000"],
                  [r"-0d\00"], [r"-d\0", "-0"], [r"-rd\x00"], [r"--del=\x0"], [r"-d\0000", r"-d\x000"]):
        check(flags + printer, b"")
        check(flags + ["-r", "-n1"] + printer, b"")
        check(flags + ["-rn2"] + printer, b"one two\0\0line\n'\"\\\0last", pipe=True)
    check([r"-d\0", "-n"], b"unread\0")
    check([r"-d\0", "-n1"] + printer + ["-d,"], b"x" * 4095 + b"\0\0y")
    for args in ([], ["-n1"], ["-n", "01"], ["-n+1"], ["-n1", "-n2"], ["--", "echo", "-n1"],
                 ["-r"], ["-n0"], ["-n", "-1"], ["--max-args=0"], ["-n", "bad"], ["-n", "1k"],
                 ["./plain"], ["./plain/file"], ["."], ["nosuchprogram"], ["no such"], [""], ["./script"],
                 ["-n1", "nosuchprogram"], ["-n1", "./plain"]):
        check(args, b"a b c\nd e\n", locale="C")
    # Missing counts must leave stdin untouched, even after a valid count.
    # An earlier invalid count wins, and an explicit empty value is distinct.
    for locale in ("C", "C.UTF-8"):
        for args in (["-n"], ["-0rn"], ["-r0n"], ["--max-args"], ["--max-a"],
                     ["-0r", "-n1", "-n"], ["--null", "--no-run-if-empty", "--max-args"],
                     ["-n", "bad", "-n"], ["-n0", "--max-args"], ["--max-args="], ["-n", ""], ["-n", "--max-args"]):
            rc, out, err = check(args, b"one,two\nthree\n", locale=locale)
            assert rc == 1 and not out and err
    # Option-looking words after the command belong to the child.
    check(["-0rn1"] + printer + ["-n"], b"one\0two\0")
    check(["--"] + printer + ["--max-args"], b"three\n")
    check(["-P1", "-n1"] + printer + ["-P2"], b"one two")
    for args in (["-P1", "echo"], ["-P1", "-n"], ["-P", "1", "-n0"], ["--max-procs=1", "nosuchprogram"],
                 ["-P1", "-n1", "./plain"], ["-P1", "-n1"] + printer):
        check(args, b"one,two\nthree\n")
    for flags in (["-0rP1"], ["-P", "1", "-0r"], ["--max-procs=1", "-0r"], ["-0r", "--max-procs", "1"],
                  ["-0r", "--max-p=1"], ["-0rP01"], ["-0rP+1"], ["-0rP", " 1"], ["-0rP1", "-P1"]):
        for data in (b"", b"one two\0\0three\nfour\0last"):
            check(flags + ["-n2"] + printer, data)
    check(["echo", "directory-test"], directory=True)
    check(["-0r", "echo", "directory-test"], directory=True)
    check([], b"hello", path=".")
    check(["-n1", "script"], b"one two", path="plain::/bin")
    check(["-r", "nosuchprogram"])
    check(["echo", "empty"])
    check(["-r", "echo", "empty"])
    check(["-n1", "/bin/sh", "-c", 'if read line; then echo "read $line"; else echo "empty $1"; fi', "_"],
          b"one\ntwo\n" + b"z" * 8192 + b"\n", pipe=True)
    for action in ("exit 1", "exit 123", "exit 126", "exit 127", "exit 254", "exit 255", "kill -TERM $$"):
        check(["-n1", "/bin/sh", "-c", 'echo "$1"; if [ "$1" = b ]; then ' + action + '; fi', "_"], b"a b c d\n")
    check(["-P1", "-n1", "/bin/sh", "-c", 'echo "$1"; kill -TERM $$', "_"], b"first next\n")
    # Print each batch before exiting with the status in its first item.
    child = ["/bin/sh", "-c", printer[2] + '; exit "$1"', "_"]
    for flags in (["-0rn2"], ["-r", "-0", "-n", "2"], ["--null", "--no-run-if-empty", "--max-args=2"],
                  ["-0rP1", "-n2"], ["--max-procs=1", "-0rn2"], [r"-rd\0", "-n2"]):
        for code, status in ((b"0", 0), (b"1", 123), (b"126", 123), (b"127", 123), (b"254", 123), (b"255", 124)):
            data = b"\0".join([b"0", b"two words", code, b"", b"0", b"last\nitem", b""])
            rc, out, err = check(flags + child, data, pipe=True)
            expected = b"2\n0\0two words\0" + b"2\n" + code + b"\0\0"
            if code != b"255":
                expected += b"2\n0\0last\nitem\0"
            assert (rc, out) == (status, expected)
    # Compare the seekable input position as well as argv and diagnostics.
    # An earlier child or the one still running can determine the final status.
    for flags, sep, bad in [(["-rn2"], b" ", b"'bad\nunread\n"),
                            (["-0rn2"], b"\0", b"x" * 131072 + b"\0unread\0"),
                            (["-P", "1", "-rn2"], b" ", b"'bad\nunread\n")]:
        for prefix in ([b"0"], [b"1"], [b"1", b"0"], [b"0", b"254"], [b"255"], [b"1", b"255"]):
            data = b"".join(code + sep + b"item" + sep for code in prefix)
            check(flags + child, data + bad)
            check(flags + child, data + b"0" + sep + bad)
    for sep, flags in [(b" ", []), (b"\0", ["-0"])]:
        for data in (b"x" * 131066, b"x" * 131067, b"ok" + sep + b"x" * 131067,
                     sep.join([b"x" * 65533, b"y" * 65533, b"z"])):
            check(flags + ["echo"], data)
    for args in (["-I{}", "echo", "arg={}"], ["-d,", "echo"], ["-L1", "echo"], ["-s50", "echo"],
                 ["-d"], ["--delimiter"], ["--delimiter="], ["-d0"], [r"-d\n"], [r"-d\01"], [r"-d\08"],
                 [r"--delimiter=\x01"], [r"-d\X00"], [r"-d\0junk"], ["-d,", "-0"], ["-0", "-d,"],
                 [r"-d\0", "-d,"], ["-d,", r"--delimiter=\0"], ["-n0", "-d,"],
                 ["-P0", "echo"], ["-P", "2", "echo"], ["--max-procs=2", "echo"], ["-0rP2", "-P1", "echo"],
                 ["-P1", "-P0", "echo"], ["-n0", "-P2"], ["-P"], ["-P-1"], ["-P1k"], ["--max-procs="],
                 ["--max"], ["--max=1", "echo"], ["--max-lines"],
                 ["--max-procs"], ["--max-chars"], ["--unknown", "-0rn"]):
        # What earlier versions left to the original.
        check(args, b"one,two\nthree\n")
    # Names with everything a file name can have, in one call and in many, and lists that the system takes only in parts.
    odd = [bytes([a]) + b for a in range(1, 256) if a != 47 for b in (b"", b"\n", b" -rf", b"'")]
    for flags in (["-0"], ["-0", "-n7"], ["-0", "-s", "200"], ["-0", "-P1", "-n1000"], ["-0", "-I{}"]):
        rc, out, err = check(flags + (printer if "-I{}" not in flags else printer + ["{}"]), b"\0".join(odd) + b"\0")
        assert rc == 0 and [x for x in out.replace(b"\0", b"\0\0").split(b"\0") if x][-1:] and sum(out.count(x + b"\0") > 0 for x in odd) == len(odd), (flags, rc, err)
    for data in (b"a\0" * 600000, b"".join(b"%d\0" % i for i in range(300000)), b"".join(b"%d\0" % i * (i % 7) for i in range(90000)), b"x" * 131071 + b"\0y\0"):
        for size in ("1000000", "1900000", "2000000"):
            check(["-0", "-s", size, "/bin/sh", "-c", 'echo "$# $1"', "_"], data)
    check(["-0", "-s", "300000", "/bin/sh", "-c", 'echo "$# $1"', "_"], b"c\0" + b"x" * 131072 + b"\0d\0")
    for flags in (["-L1", "-n3"], ["-x", "-L1", "-n3"], ["-L1", "-x", "-n3"], ["-L1", "-I{}", "-n2"], ["-l", "-n3", "-s50"]):
        for data in (b"1b c\"\n", b"a b c d 'e\n", b"aaaaaaa bbbbbbb\nccc\n", b"aaa\nbbb ccc ddd\n"): check(flags + printer[:1] + ["-c", 'echo "$@"', "_"], data)
    # The word for -E: where it counts, and where the input is left.
    for data in (b"1\n0\nEND\nx\ny\n", b"1\nEND\nx\n", b"0\nEND\nx\n", b"a \nEND", b"a\nEND", b"a \n\nEND", b" \nEND", b"a END", b"'END'", b"255\nEND\nx\n"):
        for flags in (["-E", "END", "-n1"], ["-eEND", "-L1"], ["-E", "END"]): check(flags + ["/bin/sh", "-c", 'echo "$1"; exit $1', "_"], data)
    for args in (["-I", "", "echo"], ["-I", "", "echo", "a"], ["-I", "", "echo", ""], ["-a", "."], ["--process-slot-var="], ["--process-slot-var=PATH", "echo"], ["-s99999999999"], ["-s-0"], ["-P2147483648"], ["-n-99999999999999999999"]):
        check(args, b"x\ny\n")
    # USR1 and USR2 change how many run, and one that exits with 255 stops what has not begun.
    import signal, time
    for flags, sent in (([], ""), (["-P2"], "+"), (["-P2"], "-"), (["-P1"], "++"), (["-P3"], "----+"), (["-P0"], "-")):
        seen = []
        for exe in ("/usr/bin/xargs", str(binary)):
            p = subprocess.Popen(["xargs", *flags, "-n1", "sleep"], executable=exe, stdin=subprocess.PIPE); p.stdin.write(b".4\n" * 12); p.stdin.close(); time.sleep(.15)
            for x in sent: p.send_signal(signal.SIGUSR1 if x == "+" else signal.SIGUSR2); time.sleep(.02)
            time.sleep(.45); seen.append(len(open(f"/proc/{p.pid}/task/{p.pid}/children").read().split())); p.terminate(); p.wait(); time.sleep(.4)
        assert seen[0] == seen[1], (flags, sent, seen); counts["signals"] += 1
    for flags in (["-P4"], ["-P1"]):
        seen = []
        for exe in ("/usr/bin/xargs", str(binary)):
            p = subprocess.Popen(["xargs", *flags, "-n1", "sh", "-c", "echo $1; [ $1 != 1 ] || exit 255; sleep .3", "_"], executable=exe, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            try:
                for k in range(1, 6): p.stdin.write(b"%d\n" % k); p.stdin.flush(); time.sleep(.15)
                p.stdin.close()
            except BrokenPipeError:
                with contextlib.suppress(OSError): p.stdin.close()
            seen.append((p.stdout.read(), p.stderr.read(), p.wait()))
        assert seen[0] == seen[1], (flags, seen); counts["stops"] += 1
print(dict(counts))
