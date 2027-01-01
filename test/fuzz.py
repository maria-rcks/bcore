#!/usr/bin/env python3
"""Run our binary and GNU's on the same random command lines and compare everything visible.

usage: fuzz.py OURS ORIGINALS_DIR [--tools head,cat] [--seconds 40] [--jobs N] [--seed N]
OURS is the multi-call binary. Prints each distinct difference with the command that shows it.
"""
import argparse, re, base64, collections, fcntl, hashlib, json, multiprocessing as mp, os, random, shutil, struct, subprocess, sys, tempfile, termios, time

WORDS = [b"a", b"b", b"foo", b"bar baz", b"", b"", b"\t", b" x", b"x ", b"10", b"9", b"-3", b"1.5", b"\\:", b"\\:\\:",
         b"\\:\\:\\:", b"a:b:c", b"a,b,,c", b":::", b"\xc3\xa9t\xc3\xa9", b"\xff\xfe", b"\x00", b"\r", b"A", b"Foo", b"\x7f\x01", b"one\ttwo\tthree", b"\xe2\x80\x83", b"\xe2\x80\xaf", b"\xc2\xa0", b"\xc2\x85", b"\xe3\x80", b"\xf0\x9f\x98\x80", b"\xe3\x80\x80"]

def blob(r):
    k = r.random()
    if k < .05: return b""
    if k < .12: return bytes(r.randrange(256) for _ in range(r.choice([1, 5, 300, 9000])))
    n = r.choice([0, 1, 2, 3, 5, 11, 12, 40, 900, 5000]) if k < .95 else r.choice([30000, 60000, 300000])
    lines = [r.choice(WORDS) + (r.choice(WORDS) if r.random() < .4 else b"") for _ in range(n)]
    if r.random() < .08: lines.insert(r.randrange(len(lines) + 1), b"x" * r.choice([4095, 8191, 8192, 8193, 70000, 140000]))
    eol = b"\n" if r.random() < .9 else r.choice([b"\0", b"\r\n"])
    d = eol.join(lines)
    return d + (eol if r.random() < .8 else b"")

def b64(r):
    d = base64.b64encode(bytes(r.randrange(256) for _ in range(r.choice([0, 1, 2, 3, 57, 58, 100, 3000]))))
    if r.random() < .6: d = b"\n".join(d[i:i + 76] for i in range(0, len(d), 76)) + b"\n"
    d = bytearray(d)
    for _ in range(r.choice([0, 0, 0, 1, 2])):
        if d: k = r.randrange(len(d)); d[k:k + 1] = r.choice([b"", b"=", b"\n", b"!", b"A", b"==", b" "])
    return bytes(d) if r.random() < .8 else bytes(d).rstrip(b"=\n")

def nums(r):
    n = lambda: r.choice(["", "", "-", " ", "-", "  -"]) + str(r.choice([0, 1, 2, 9, 10, 10, 11, 99, 100, 1000, 7, 12345678901234567890, "007", "", "x"])) + r.choice(["", "", "", ".5", ".50", ".05", ".", ".12345678901234567890"]) + r.choice(["", "", "", "K", "M", "k", "G", "Ki", "T", "z"])
    w = ["jan", "FEB", " mar", "Dec", "v1.10", "v1.9", "a-1.2.tar.gz", "a-1.10.tar.gz", "a.b", ".", "..", ".x", "a~", "a", "A", "B b", "a_b", "file10", "file9", "file010"]
    part = lambda: r.choice(["", "", "a", "b", "~", ".", "-", "+", "_", ":", "0", "00", "Z"]) + str(r.choice([0, 1, 1, 2, 9, 10, 11, 99, 100, 20240101, "01", "001", ""])) + r.choice([".", ".", "-", "~", "+", "", "rc", "a", "_"])
    ver = lambda: r.choice(["", "", "v", "lib-", "foo_", ".", "~"]) + "".join(part() for _ in range(r.randrange(1, 5))) + r.choice(["", "", "", ".tar.gz", ".so.1", ".c", ".7z", "~", ".x~", ".0", ".~1~"])
    if r.random() < .3: return "\n".join(r.choice(["", "", "", "x ", "x\t", "  "]) + ver() + r.choice(["", "", "", " " + ver(), ":" + ver()]) for _ in range(r.choice([2, 5, 20, 60, 300]))).encode() + b"\n"
    return "\n".join(r.choice([n(), n(), r.choice(w), n() + r.choice([" ", "\t", ":", ","]) + r.choice(w) + r.choice([" ", ":", ""]) + n()]) for _ in range(r.choice([0, 1, 3, 20, 20, 60, 700]))).encode() + r.choice([b"", b"\n"])

def sums(r, data):
    h = r.choice([hashlib.sha1, hashlib.sha256, hashlib.sha256, hashlib.sha512]); out = []
    for n in r.sample(["f1", "f2", "f3", "empty", "nums"], r.randrange(1, 5)): out.append(h(data[n]).hexdigest() + r.choice(["  ", "  ", " *"]) + n)
    if r.random() < .35: out[r.randrange(len(out))] = r.choice(["bad", "", "0" * 64 + "  f1", "0" * 40 + "  gone", h(data["f1"]).hexdigest().upper() + "  f1", "SHA256 (f1) = " + "0" * 64, h(data["f1"]).hexdigest() + "  dir"])
    return ("\n".join(out) + r.choice(["\n", "\n", ""])).encode()

def num(r): return str(r.choice([0, 1, 2, 3, 5, 7, 10, 11, 12, 100, 900, 4096, 8191, 8192, 8193, 20000, 99999999]))
def size(r): return num(r) + (r.choice(["b", "k", "K", "kB", "KiB", "M", "MB", "x", ""]) if r.random() < .15 else "")
# Names of files that aren't there, for how messages quote them.
ODD = ["", "a:b", "a b/c", "x\ny", "\x01\x7f", "tab\t'", "a'b\"c", "#x", "~", "{}", "}", "a=b", "$x`", "\\", "gone/é", "\udcff\udce9", "\u2028", "\u0378x", "😀'", "\udce2\udc80", "f1/x", "x" * 300]
def files(r, lo=0): return [r.choice(["f1", "f1", "f2", "f3", "empty", "-", "missing", "dir", "we ird", "it's", "é", "é\u00a0x"] if r.random() < .9 else ODD) for _ in range(r.choice([lo, 1, 1, 1, 2, 3]))]
def some(r, opts, most=3): return [o() if callable(o) else o for o in r.sample(opts, r.randrange(min(most, len(opts)) + 1))]
def flat(xs): return [y for x in xs for y in (x if isinstance(x, list) else [x])]

def g_head(r):
    if r.random() < .3: return ["-" + num(r) + r.choice(["", "", "", "c", "q", "v", "k", "l", "cq", "z"])] + files(r)
    s = lambda: r.choice(["", "", "", "-", "+"])
    return flat(some(r, [lambda: ["-n", s() + size(r)], lambda: "-n" + s() + num(r), lambda: ["-c", s() + size(r)], lambda: "--lines=" + s() + num(r),
                         lambda: "--byt=" + num(r), "-q", "-v", "-z", "--quiet", "--silent", "--verb"], 2)) + files(r)
def g_tail(r):
    if r.random() < .25: return [r.choice("-+") + num(r) + r.choice(["", "", "", "c", "l"])] + files(r)
    s = lambda: r.choice(["", "", "-", "+", "+"])
    return flat(some(r, [lambda: ["-n", s() + size(r)], lambda: "-n" + s() + num(r), lambda: ["-c", s() + size(r)], lambda: "--lines=" + s() + num(r), "-q", "-v", "-z", "--verbose"], 2)) + files(r)
def g_cat(r): return flat(some(r, ["-n", "-b", "-s", "-E", "-T", "-v", "-A", "-e", "-t", "-u", "--number", "--squeeze", "--show-e", "--show"], 3)) + files(r)
def g_nl(r):
    st = lambda: r.choice(["a", "a", "t", "n", "pfoo"])
    return flat(some(r, [lambda: "-b" + st(), lambda: "-ba", lambda: "-h" + st(), lambda: "-f" + st(), lambda: "-v" + r.choice(["0", "5", "-3", "100000", "+7", " 4", "x"]),
                         lambda: "-i" + r.choice(["0", "2", "-1", "10"]), "-p", lambda: "-l" + r.choice(["1", "2", "3", "0"]), lambda: "-s" + r.choice(["", ":", "  ", "é"]),
                         lambda: "-w" + r.choice(["1", "3", "10", "0"]), lambda: "-n" + r.choice(["ln", "rn", "rz", "zz"]), lambda: "-d" + r.choice(["x", "ab", "abc", ""])], 4)) + files(r)
def g_cut(r):
    one = lambda: r.choice(["1", "2", "3", "7", "1-", "2-", "-2", "2-3", "3-10", "5-", "10-20", "0", "3-1", "-", "8000-"])
    l = lambda: r.choice([",", ",", " "]).join(one() for _ in range(r.choice([1, 1, 2, 3])))
    mode = r.choice([["-f", l()], ["-f" + l()], ["-f", l()], ["-c", l()], ["-c" + l()], ["-b" + l()], ["--fields=" + l()]])
    d = some(r, [lambda: "-d" + r.choice([":", ",", " ", "a", "xy"]), lambda: ["-d", r.choice([":", ",", " ", "", "\n"])]], 1) if mode[0][1] in "f-" or r.random() < .05 else []
    return flat(d) + mode + some(r, ["-s", "--complement", "-z", "-n", lambda: "--output-delimiter=" + r.choice(["", "|", "<>"])], 2 if r.random() < .4 else 0) + files(r)
def g_wc(r): return some(r, ["-l", "-l", "-c", "-w", "-m", "-L", "-lc", "-lw", "--lines", "--words", "--total=always", "--total=only", "--total=never", "--total=x", "-lL", "-mL", "-x", "--char"], 2) + files(r) if r.random() < .93 else some(r, ["-l", "-L", "--total=only"], 1) + ["--files0-from=" + r.choice(["f1", "-", "empty", "missing", "dir"])] + some(r, ["f1"], 1)

def g_uniq(r):
    m = lambda: r.choice(["none", "prepend", "separate", "append", "both", "x"])
    return flat(some(r, ["-c", "-d", "-u", "-D", "-i", "-z", "-c", lambda: "--all-repeated=" + m(), lambda: "--group=" + m(), "--group", lambda: "-f" + r.choice("0123"), lambda: ["-s", r.choice("0123")], lambda: "-w" + r.choice("0123")], 3)) + r.choice([[], ["f1"], ["f2"], ["f1"], ["-"], ["missing"], ["dir"], ["+1"]])
def g_tr(r):
    s = lambda: r.choice(["a-z", "A-Z", "[:upper:]", "[:lower:]", "[:space:]", "[:digit:]", "[:alnum:]", "[:punct:]", "abc", "\\n", " ", "\\t ", "\\0", "\\012", "a-", "-a", "z-a", "[a-c]", "[:foo:]", "[=a=]", "[x*]", "[x*3]", "\\\\", "é", "", "0-9:", "\\-", "\\377", "\\400", "\\", "[x*0]", "[x*010]", "[x*q]", "[:*]", "[=*]", "[=ab=]", "[==]", "[::]", "[:", "[a*", "[]-a]", "[=\\n=]", "a\\-z", "[\\n*]", "[:alpha:]", "[:lower:]", "[:upper:]", "[**]", "--/", "+--"]) + (r.choice(["b", "", "", "0-9", "_", "[:upper:]", "[:lower:]", "[y*]"]))
    return r.choice([["-d", s()], ["-s", s()], [s(), s()], [s(), s()], ["-c", s(), s()], ["-cd", s()], ["-ds", s(), s()], ["-s", s(), s()], ["-t", s(), s()], ["-cs", s(), s()], ["-dc", s()], [s()], ["-cs", s()]])
def g_base64(r):
    return flat(some(r, ["-d", "-d", "-i", lambda: "-w" + r.choice(["0", "1", "4", "76", "77", "-1", "x"]), "--decode", "--wrap=20"], 2)) + r.choice([[], ["f1"], ["b64"], ["b64"], ["b64"], ["-"], ["missing"], ["f1", "f2"], ["dir"]])
def g_seq(r):
    if r.random() < .05: return r.choice([[], ["-w"], ["-s,"]]) + r.choice([["99999999999999999999", "100000000000000000003"], ["9223372036854775805", "9223372036854775809"], ["-5", "2", "9"], ["100000000000000000003", "-7", "99999999999999999980"], ["1", "123456789012345678", "999999999999999999"]])
    n = lambda: r.choice(["1", "0", "5", "10", "-3", "100", "007", "1.5", "1e2", "+4", "-0", "x", "3", "2", "1000", ".5", "0.1", "-.25", "2.50", "1e-1", "0x5", "-0.0", "10.0", "1e400000", "nan", " 2", "3 ", "3.7", "-7"])
    return flat(some(r, ["-w", lambda: ["-s", r.choice([",", " ", "", "ab"])], lambda: "-s" + r.choice(",;"), "--equal-width", "--separator=:", "-f%g", "-f%5.1f|", "-f%%x%.3e", "-fx", "-f%d", "-f%g%g", "-f%", "-f%-8Gz", "-f%05.2f", "-x", "-f"], 1)) + [n() for _ in range(r.choice([1, 1, 2, 2, 3, 3, 0, 4]))]
def g_paths(r):
    c = lambda: r.choice(["/", "//", "a", "b.c", ".", "..", "dir", "f1", "lnk", "loop", "dead", "deep", "up", "we ird", "missing", ""])
    return "/".join(c() for _ in range(r.randrange(1, 6))) if r.random() < .95 else r.choice(ODD)
def g_basename(r): return flat(some(r, ["-a", "-z", ["-s", ".c"], "--suffix=c"], 1)) + [g_paths(r) for _ in range(r.choice([1, 1, 1, 2, 3, 0]))] + ([".c"] if r.random() < .3 else [])
def g_dirname(r): return some(r, ["-z", "--zero"], 1) + [g_paths(r) for _ in range(r.choice([1, 1, 2, 0]))]
def g_readlink(r): return some(r, ["-f", "-f", "-e", "-m", "-n", "-v", "-z", "-q"], 2) + [g_paths(r) for _ in range(r.choice([1, 1, 2, 0]))]
def g_realpath(r): return some(r, ["-e", "-m", "-q", "-z", "-s", "-P", "--relative-to=."], 2) + [g_paths(r) for _ in range(r.choice([1, 1, 2, 0]))]
def g_true(r): return r.choice([[], ["x"], ["--help"], ["--x"], ["--version", "x"]])
g_false = g_true
def g_sleep(r): return [r.choice(["0", "0.001", ".002", "0.001s", "0m", "x", "", "-1", "1e-3", "0x0", "0ss"]) for _ in range(r.choice([1, 1, 2, 0]))]
def g_run(r):
    sh = lambda x: ["sh", "-c", x]
    return r.choice([["true"], ["false"], ["printf", "%s|", "a b", ""], sh("exit 3"), sh("kill -9 $$"), sh("kill -TERM $$"), ["nosuch"], ["./dir"], ["./f1"], ["dir"], ["./scr", "a b"], ["scr"], [""], ["no such"],
                     ["cat"], sh("echo out; echo err >&2"), sh("echo $A,$B"), ["sleep", "0.01"], ["env"], sh("ps -o ni= -p $$"), sh("cat; exit 7"), []])
def g_timeout(r):
    slow = lambda: r.choice([["sleep", "3"], ["sh", "-c", "trap 'echo got; exit 9' TERM; sleep 3 & wait"], ["sh", "-c", "trap '' TERM; sleep 0.12; echo end"], ["sh", "-c", "sleep 3 & sleep 3"]])
    o = flat(some(r, ["--foreground", "--preserve-status", "-p", ["-k", "0.03"], "-k5", ["-s", "KILL"], "-sINT", ["-s", "SIGHUP"], "-s9", "-sfoo", "--signal=TERM", "-v"], 2))
    return o + (["0.04"] + slow() if r.random() < .25 else [r.choice(["5", "5", "0", "1m", "9.5s", "x", "1e1", "-1", "2d"])] + g_run(r))
def g_env(r):
    return flat(some(r, ["-i", "-", ["-u", "A"], "-uPATH", "--unset=B", "-0", ["-C", "dir"], "-Cgone", "-v", "-Strue x", "--ignore-env"], 2)) + some(r, ["A=1", "B=x y", "A=", "C=é", "PATH=/bin", "PATH=.:/usr/bin", "=x"], 3) + g_run(r)
def g_printenv(r): return some(r, ["-0", "-00", "--null", "--n", "--", "-x"], 2) + some(r, ["PATH", "LANG", "LC_ALL", "TZ", "A", "B", "PATH=", "", "-0", "--help", "missing"], 5)
def g_nproc(r): return flat(some(r, ["--all", "--a", "--ignore=2", "--i=0", ["--ignore", r.choice(["+1", "3", " 1", "-2", "2K", "1 ", "", "9" * 30])], "--", "-a", "extra"], 3))
def g_nice(r): return flat(some(r, [["-n", "5"], "-n3", "-n0", "--adjustment=19", "-5", "-n-1", "-nx", "-n99"], 1)) + g_run(r)
def g_sort(r):
    k = lambda: str(r.choice([1, 1, 2, 2, 3, 4])) + r.choice(["", "", "", ".2", ".1", ".3"]) + r.choice(["", "", "n", "r", "nr", "b", "f", "h", "V", "V", "Vr", "Vf", "Vb", "d", "df", "i", "M", "bn", "fr", "bf"]) + r.choice(["", "", "," + str(r.choice([1, 2, 3])) + r.choice(["", ".0", ".1", ".3", "n", "b", "r", "V", ".2b"])])
    return flat(some(r, ["-n", "-r", "-u", "-h", "-V", "-f", "-b", "-d", "-i", "-M", "-s", "-z", "-c", "-C", "-rn", "-hr", "-nu", "-g", "-m", lambda: "-k" + k(), lambda: ["-k", k()], lambda: ["-k" + k(), "-k", k()], lambda: ["-k" + k(), "-k" + k(), "--key=" + k()], "-V", "-Vr", "-Vu", "-fd", "-g", "-gr", "-gu", ["-S", "1M"], "--batch-size=2", ["+1", "-2"], ["+0.2n"], ["-T", "gone"], "--sort=g", "--sort=x", "-ng", "-k0", "-k1x", ["-o", "dir"], lambda: "-t" + r.choice([":", ",", " ", "", "\\0"]), "--sort=version", "--check=quiet", "--parallel=2"], 3)) + r.choice([[], ["f1"], ["f1"], ["f2"], ["nums"], ["nums"], ["nums"], ["f1", "f2"], ["-"], ["missing"], ["dir"], ["nums", "f1", "nums"]])
def g_date(r):
    f = lambda: "+" + "".join(r.choice(["%" + x for x in "aAbBcCdDeFgGhHIjklmMnpPqrRsStTuUVwWxXyYzZ%"] + ["%:z", "%::z", "%-d", "%_H", "%0e", "%-m", "%5Y", "%^a", "%E", " ", "x", ":"]) for _ in range(r.randrange(1, 6)))
    at = lambda: "@" + str(r.choice([0, -1, 86399, 951782400, 1e9, 1735689599, 1767225600, 4102444800, r.randrange(-2 * 10**9, 5 * 10**9)])).split(".")[0]
    return flat([r.choice([["-d", at()], ["-d", at()], ["-d" + at()], ["-r", "f1"], ["-d", "2024-02-29"], ["-r", "missing"], ["-d", "@x"]])] + some(r, ["-u", "-u", "-R", "-I", "-Iseconds", "-Ins", "--rfc-3339=seconds", "--utc", "-Ix"], 2) + some(r, [f, f], 1))
def g_sha256sum(r): return g_check(r) if r.random() < .25 else some(r, ["-b", "-t", "-z", "--tag", "-c", "--bin", "-w"], 1 if r.random() < .5 else 0) + files(r)
g_md5sum = g_sha1sum = g_sha384sum = g_sha512sum = g_b2sum = g_sha256sum
def g_check(r): return r.choice([[], [], ["--quiet"], ["--status"], ["-s"], ["-q"], ["-w"]]) + ["-c"] + r.choice([["sums"], ["sums"], ["sums"], [], ["-"], ["missing"], ["sums", "sums"], ["f1"]])
def g_shasum(r):
    if r.random() < .4: return g_check(r)
    return flat(some(r, [["-a", "256"], "-a256", ["-a", "512"], "-a384", "-a224", "-a1", "-a7", "-b", "-t", "--tag", "-U", "--algorithm=256"], 2)) + files(r)
def g_handover(r):
    """Not a tool: forms nobody covers natively, so the original must get every word unharmed."""
    return [r.choice(["%s\\n", "[%s]", "%s|"])] + [r.choice(["", "a", "it's", "x" * r.choice([1, 23, 24, 200, 5000]), "é", "a b", "-n", "$HOME", "*"]) for _ in range(r.randrange(40))]

def g_expr(r):
    num = lambda: r.choice(["0", "1", "2", "-1", "-0", "007", "10", "255", "4294967296", "999999999999999999", "9223372036854775807", "99999999999999999999", str(r.randrange(-50, 50)), str(r.randrange(10 ** r.randrange(1, 20)))])
    word = lambda: r.choice(["", "a", "abc", "a.b", "X/usr/lib/", "X//", "/", "--with-x=y", "conf.tar.gz", "aaa", "a\nb", "abcd", "aab_c d", "AbC", "1 ", "+1", "0x1", "length", "é", "aéb", "a'b"])
    ops = ["+", "-", "*", "/", "%", "<", "<=", "=", "==", "!=", ">=", ">", "|", "&", ":"]
    def pat(d=0):
        o = "^" if d == 0 and r.random() < .1 else ""
        for _ in range(r.randrange(5)): o += "\\(" + pat(d + 1) + "\\)" if d < 2 and r.random() < .2 else r.choice(["a", "b", "/", "-", "X", ".", ".", "[a-z]", "[^/]", "[]a-]", "[[:alpha:]]", "\\.", "é"]) + r.choice(["", "", "*", "*", "\\+", "\\?", "\\{1,2\\}", "\\{2\\}"])
        if r.random() < .25: o += r.choice(["\\|" + pat(d + 1), "\\(a\\)*\\1", "\\1", "\\w*", "\\W", "\\s", "\\S\\+", "\\b", "\\<a", "\\>", "\\B", "*a", "\\(a*\\)*b", "\\(a\\|ab\\)\\(c\\|bcd\\)*", "[[:upper:]_]", "[^[:space:]]*", "[a", "\\(", "\\)", "\\{1\\}", "a\\{", "a\\{2,1\\}", "a\\{,2\\}", "[z-a]", "[[.a.]-c]", "[[:foo:]]", "\\", "a^b", "a$b", "**", "\\n"])
        return o + ("$" if r.random() < .15 else "")
    def tree(d=0):
        k = r.randrange(12)
        if k < 4 or d > 3: return [num() if r.random() < .6 else word()]
        if k < 9: return tree(d + 1) + [r.choice(ops)] + tree(d + 1)
        return ["("] + tree(d + 1) + [")"] if k == 9 else [r.choice(["length", "+"])] + tree(d + 1) if k == 10 else ["substr", word(), num(), num()] if r.random() < .5 else ["index", word(), word()]
    a = tree() if r.random() < .5 else [word(), ":", pat()]
    if r.random() < .05: a.insert(r.randrange(len(a) + 1), r.choice(ops + ["(", ")", "length", "--"]))
    return a

def g_od(r):
    kind = lambda: r.choice(["a", "c", "x", "d", "u", "o", "f", "x1", "x2", "x4", "x8", "d1", "d2", "d4", "d8", "u1", "u2", "u4", "u8", "o1", "o2", "o4", "o8", "f4", "f8", "fL", "fH", "fB", "fF", "fD", "xC", "dS", "uI", "oL", "f16", "q", "x3", "f3", "x0", "c1", ""]) + r.choice(["", "", "", "z"])
    n = lambda: r.choice(["0", "1", "3", "8", "16", "20", "0x10", "010", "1k", "1b", "100", "5000", "x", "-1", "1c", ""])
    o = [lambda: "-t" + "".join(kind() for _ in range(r.choice([1, 1, 1, 2]))), lambda: "-t" + kind(), lambda: "-A" + r.choice("doxnz"), lambda: "-j" + n(), lambda: "-N" + n(), "-v", lambda: "-w" + r.choice(["", "1", "2", "3", "4", "8", "12", "16", "24", "32", "100"]), lambda: "-" + r.choice("abcdfilosxeBDFHILOXh"), lambda: "--endian=" + r.choice(["big", "little", "x"]), lambda: "-S" + r.choice(["", "1", "2", "4", "0"]), lambda: "--strings", "--traditional"]
    rest = files(r) if r.random() < .75 else r.choice([["f1"], [], ["f1", "f2"]]) + [r.choice(["4", "+4", "10b", "+0x10", "4.", "x", "+1B", "8"]) for _ in range(r.choice([1, 1, 2]))]
    # After a folder the original shows a line and then zeros.
    return flat(some(r, o, r.choice([1, 2, 2, 3]))) + [x for x in rest if x != "dir" or len(rest) == 1]

ESCAPES = ["\\n", "\\t", "\\a", "\\b", "\\c", "\\e", "\\f", "\\r", "\\v", "\\\\", "\\0101", "\\101", "\\0", "\\1", "\\777", "\\08", "\\x41", "\\x4", "\\xZ", "\\x", "\\u00e9", "\\u12", "\\ud800", "\\U0001F600", "\\U00110000", "\\z", "\\", "\\\"", "\\'", "\\u0041", "\\E"]
NUMBERS = ["0", "1", "-1", "5", "42", "-42", "+7", " 3", "3 ", "", "x", "12abc", "0x1f", "0X1F", "-0x10", "017", "09", "0b101", "0b2", "0x", "1e3", "1.5", "-2.5", ".5", "5.", "0.1", "1e400", "1e5000", "1e-5000", "1e-4940", "inf", "-inf", "nan", "-nan", "infinity", "0x1p3", "0x.8", "99999999999999999999", "-99999999999999999999", "9223372036854775807", "9223372036854775808", "18446744073709551615", "18446744073709551616", "-9223372036854775808", "'A", '"b', "'é", "'AB", "'", "3.14159265358979323846", "123456789.987654321", "1e10", "0.0001", "0.00001234", "-0", "-0.0", "999999.5", "1_0", "--1", "2147483648"]
def g_echo(r): return some(r, ["-n", "-e", "-E", "-ne", "-nE", "-nx", "-", "--"], 2) + ["".join(r.choice(["a", " ", "b c", "é", *ESCAPES]) for _ in range(r.randrange(4))) for _ in range(r.randrange(4))] + some(r, ["-n", "--help", "--version"], 1)
def g_printf(r):
    w = lambda: r.choice(["", "", "", "1", "5", "12", "*", "030"]); q = lambda: r.choice(["", "", "", ".", ".0", ".1", ".3", ".20", ".*"]); n = lambda: r.choice(NUMBERS)
    f = lambda: "%" + r.choice([""] * 12 + ["1$", "2$", "0$"]) + "".join(r.choices("-+ #0'", k=r.choice([0, 0, 0, 1, 1, 2]))) + w() + q() + r.choice([""] * 6 + ["l", "ll", "h", "L", "j", "z", "t"]) + r.choice("ddiuxXosscbqfeEgGFaA" if r.random() < .95 else "nmpCSZ%k*.")
    form = "".join(r.choice([f, f, f, lambda: r.choice([" ", ":", "a", "%%", "é"]), lambda: r.choice(ESCAPES)])() for _ in range(r.choice([1, 1, 2, 3, 4]))); real = any(c in form for c in "dxouXfegGEaAi*")
    return some(r, ["--"], 1 if r.random() < .1 else 0) + ([form] if r.random() < .99 else []) + [n() if real and r.random() < .7 else r.choice(["a", "b c", "it's", "", "é", "-x", "a\\tb\\0101", "q\\cz", "x\\u00e9", "\\x", n()]) for _ in range(r.choice([0, 1, 1, 2, 3, 5]))]
def g_test(r):
    o = lambda: r.choice(["", "a", "b", "f1", "dir", "missing", "scr", "empty", "0", "1", "-1", " 5 ", "10", "007", "+3", "x1", "99999999999999999999999", "-5", "=", "-f", "!", "(", "é", "/dev/null", "/tmp"])
    two = lambda: [o(), r.choice(["=", "==", "!=", "<", ">", "-eq", "-ne", "-lt", "-le", "-gt", "-ge", "-nt", "-ot", "-ef", "-foo", "=~"]), o()]
    if r.random() < .3: return [r.choice([o(), "-a", "-o", "!", "(", ")", "-f", "=", "-n", "-z", "-l", "-eq", "-t", "]"]) for _ in range(r.randrange(8))]
    one = lambda: ["-" + r.choice("bcdefghkLnOGNprsStuwxzqv"), o()]
    e = lambda k=0: r.choice([two, one, one, lambda: [o()], lambda: ["!"] + e(k + 1), lambda: ["("] + e(k + 1) + [")"], lambda: e(k + 1) + [r.choice(["-a", "-o"])] + e(k + 1), lambda: ["-l", o()] + two()[1:], lambda: two()[:2] + ["-l", o()]])() if k < 4 else [o()]
    return e()
def g_number(r, most=30): return str(r.randrange(1, most)) if r.random() < .85 else r.choice(["0", "-1", "x", "", "18446744073709551616", "18446744073709551615", " 3", "+4", "1k"])
def g_fold(r): return flat(some(r, [lambda: ["-w", g_number(r)], lambda: "--width=" + g_number(r), lambda: "-" + g_number(r), "-s", "-b", "-sb", "--spaces", "-x"], 3)) + files(r)
def g_stops(r):
    if r.random() < .5: return str(r.randrange(1, 12))
    if r.random() < .6: return r.choice([",", " ", ", "]).join(map(str, sorted(r.sample(range(1, 60), r.choice([2, 3, 5]))))) + (r.choice([",/", "/", ",+", ",/0,", "+", " /"]) + str(r.randrange(9)) if r.random() < .5 else "")
    return "".join(r.choice("0123456789,,/+ x") for _ in range(r.choice([1, 2, 4, 6])))
def g_expand(r): return flat(some(r, [lambda: ["-t", g_stops(r)], lambda: "-" + g_stops(r), lambda: "--tabs=" + g_stops(r), "-i", "--initial"], 3)) + files(r)
def g_unexpand(r): return flat(some(r, [lambda: ["-t", g_stops(r)], lambda: "-" + g_stops(r), "-a", "--first-only", "--all"], 3)) + files(r)
def g_paste(r): return flat(some(r, [lambda: ["-d", r.choice([",", ",;", "", "\\0", "\\n", "a\\0b", "é", "\\t\\\\", "x\\", "\\q"])], "-s", "-z", "--serial"], 2)) + files(r)
def g_comm(r): return flat(some(r, ["-1", "-2", "-3", "-12", "-z", "--total", "--check-order", "--nocheck-order", lambda: "--output-delimiter=" + r.choice(["", ",", "ab"])], 3)) + (files(r) + files(r))[:2]
def g_join(r):
    f = lambda: r.choice(["1", "1", "2", "3", "0", "x", "18446744073709551616"])
    return flat(some(r, ["-i", "-z", "--check-order", "--nocheck-order", "--header", lambda: "-a" + r.choice("1123"), lambda: "-v" + r.choice("12"), lambda: ["-e", r.choice(["E", "", "--"])], lambda: ["-t", r.choice([":", ",", " ", "", "\\0", "\t", "a", "é", "ab"])],
                         lambda: ["-1", f()], lambda: ["-2", f()], lambda: ["-j", f()], ["-j1", "2"], lambda: ["-o", r.choice(["auto", "0", "1.1", "1.2,2.2", "0,1.1,2.1", "2.2 1.3", "1.1,", "3.1", "0 1.2 2.3 1.9"])]], 4)) + [x for x in (files(r) + files(r))[:2] if x != "-"]
def g_shuf(r):
    o = flat(some(r, [lambda: ["-n", g_number(r, 50)], "-z", ["-r", "-n", "20"], "--repeat"], 2)) + ["--random-source=" + r.choice(["f1", "f2", "f3", "b64", "empty", "missing"])]
    return o + ([] if "-n" in o else ["-n", "30"]) + r.choice([files(r)[:1], files(r)[:1], ["-e"] + files(r, 0), ["-i", r.choice(["1-10", "0-255", "1-257", "5-5", "1-100000", "0-4294967296", "0-9223372036854775807", "3-1", "2-1", "x", "1-"])]])
def g_tac(r):
    # Patterns see blocks of 8 KB in the original, so with large files a line can end elsewhere there.
    if r.random() < .3: return ["-r", "-s", r.choice(["a", "b", "X+", "XX*", "[ab]", "[^a]", ".", "a\\|b", "\\(a\\)\\1", "x*", "a?b", "[a-c][0-9]*", "\\(ab\\)*", "[a", "a\\", "\\(", "a\\{2\\}"])] + some(r, ["-b"]) + ["it's"]
    return flat(some(r, ["-b", "--before", lambda: ["-s", r.choice(["a", "", "\n\n", "aa", "b ", "é", ":", "ab"])]], 2)) + files(r)
def g_rev(r): return some(r, ["-0", "--zero", "-x"], 1) + files(r)
def g_fmt(r): return flat(some(r, ["-c", "-t", "-s", "-u", lambda: ["-w", g_number(r, 90)], lambda: ["-g", g_number(r, 60)], lambda: "-p" + r.choice(["#", " a", "> ", ""])], 3)) + files(r)
def g_pr(r): return flat(some(r, ["-t", "-T", "-a", "-m", "-d", "-J", "-c", "-v", "-f", "-F", "-r", lambda: "-" + r.choice("2347"), lambda: "-l" + r.choice(["5", "11", "20", "x"]), lambda: "-w" + g_number(r, 99), lambda: "-W" + g_number(r, 99), lambda: "-n" + r.choice(["", ":", "3", ":2"]), lambda: "-s" + r.choice(["", ":", "ab"]), lambda: "-S" + r.choice(["", ":", " | "]), lambda: "-e" + r.choice(["", "4", ":"]), lambda: "-i" + r.choice(["", "4"]), lambda: "-o" + r.choice("05"), lambda: "+" + r.choice(["1", "2", "2:3"]), lambda: "-N" + r.choice(["5", "-3"])], 5)) + ["-hx", "-D%Y"] + files(r)
def g_ptx(r): return flat(some(r, ["-A", "-r", "-R", "-f", "-O", "-T", lambda: ["-w", r.choice(["20", "40", "100", "x"])], lambda: ["-g", r.choice(["1", "5", "0"])], lambda: "-F" + r.choice(["", "..."]), lambda: "-W" + r.choice(["[a-z]+", "\\w+", "o"]), lambda: "-S" + r.choice(["\\n", "[.]", "", "x*"])], 3)) + [r.choice(["f1", "f2", "f3", "empty", "-", "missing", "dir"])]
def g_xxd(r): return flat(some(r, ["-a", "-b", "-e", "-i", "-p", "-u", "-E", "-d", "-C", lambda: ["-c", r.choice(["1", "4", "16", "20", "300", "x"])], lambda: "-g" + r.choice("0124"), lambda: ["-l", g_number(r, 99)], lambda: ["-s", r.choice(["", "+", "-"]) + g_number(r, 40)], lambda: "-o" + g_number(r)], 4)) + [r.choice(["f1", "f2", "f3", "empty", "-", "missing", "dir"])]
def g_column(r): return flat(some(r, [lambda: ["-c", r.choice(["10", "40", "100", "x"])], "-x", lambda: "-S" + r.choice("0125"), "-L"], 2) if r.random() < .5 else ["-t"] + some(r, [lambda: ["-s", r.choice([":", ",", " "])], lambda: ["-o", r.choice(["|", " "])], lambda: ["-N", r.choice(["A,B", "A"])], lambda: ["-R", r.choice(["1", "0", "-1", "9"])], lambda: ["-H", "2"], lambda: ["-O", "2"], lambda: ["-l", "2"], "-d", "-L"], 3) + ["-c0"]) + files(r)
def g_whoami(r): return some(r, ["x", "--", "-x", "--foo"], 2)
def g_tty(r): return some(r, ["-s", "--silent", "--quiet", "x", "-x"], 2)
def g_nohup(r): return some(r, ["--", "-x"], 1) + r.choice([[], ["nosuch"], ["./f1"], ["./dir"], [""], ["sh", "-c", "echo a; echo b >&2; exit 5"], ["cat"], ["./scr", "x"]])
def g_id(r): return flat(some(r, ["-u", "-g", "-G", "-n", "-r", "-z", "-un", "-Gn", "-gn", "-ru", "-Gz", "-Gnz", "-a", "-Z", "--user", "--groups", "--na", "-x"], 3)) + r.choice([[], [], [r.choice(WHO)], [r.choice(WHO), r.choice(WHO)]])
def g_groups(r): return some(r, ["-x", "--", "-u"], 1) * (r.random() < .1) + [r.choice(WHO) for _ in range(r.choice([0, 0, 1, 1, 2]))]
def g_uname(r): return some(r, ["-a", "-s", "-n", "-r", "-v", "-m", "-p", "-i", "-o", "-sr", "-pi", "--all", "--mach", "--kernel-r", "--os", "--proc", "--hard", "--k", "-x", "extra", "--nodename"], 4)
def g_pwd(r): return some(r, ["-L", "-P", "-LP", "-PL", "--logical", "--phys", "--", "-x", "extra", "--l=1"], 3)
# Nothing here that would set a name.
def g_hostname(r): return r.choice([some(r, ["-s", "-d", "-f", "-i", "-I", "-a", "-A", "-y", "--short", "--dom", "--long", "--fqdn", "--ip", "--al", "--nis", "--yp"], 2), ["-F", "missing"], ["-x"], ["--bogus"], ["a", "b"], ["-F"], ["-h"], ["-s", "x"], ["-F", "empty"]])
def g_numfmt(r):
    sfx = lambda: r.choice(["", "", "", "K", "k", "M", "G", "T", "P", "E", "Z", "Y", "R", "Q", "Ki", "Mi", "Gi", "KiB", "x", "B", " K", "i"])
    # Around every border where the unit or the number of digits changes, and halves.
    near = lambda: r.choice(["", "", "-"]) + r.choice([lambda: str(r.choice([1, 10, 100, 999, 1000, 1023, 1024, 9999, 10240, 99999, 999999, 1048575, 1048576, 1e9, 2**30, 10**12, 2**40, 10**15, 2**50, 10**18, 2**60, 10**21, 10**24, 10**27, 10**30, 10**33]) // 1 + r.choice([-1, 0, 0, 1])).split(".")[0], lambda: str(r.choice([0, 1, 9, 10, 99, 100, 999, 1000, 1023, 1024])) + "." + r.choice(["5", "4", "49", "50", "51", "499999", "500001", "95", "94", "96", "949", "951", "05", "00", "0", "999", "9999999999", "25", "75", "125", ""]),
        lambda: str(round(r.choice([1000, 1024]) ** r.randrange(1, 9) * r.choice([1, 9.95, 9.949, 9.951, 99.5, 99.499, 999.5, 999.499, 1023.5, 1.05, 1.5, 1.25]))), lambda: str(r.randrange(10 ** r.randrange(1, 35))), lambda: r.choice(["", "x", ".", ".5", "1.", "00012", "+5", " 7", "1e3", "0x10", "1,000", "--1", "9" * 34, "0." + "1" * 40, "-0", "-0.4", "0.5"])])()
    o = flat(some(r, [lambda: "--to=" + r.choice(["si", "iec", "iec-i", "none", "auto"]), lambda: "--to=" + r.choice(["si", "iec", "iec-i"]), lambda: "--from=" + r.choice(["si", "iec", "iec-i", "auto", "none"]), lambda: "--round=" + r.choice(["up", "down", "from-zero", "towards-zero", "nearest", "n"]), lambda: "--from-unit=" + r.choice(["1", "512", "1000", "1K", "1Ki", "0", "x", "3"]), lambda: "--to-unit=" + r.choice(["1", "512", "1000", "1K", "1Ki", "0", "3", "7"]),
        lambda: "--format=" + r.choice(["%f", "%.0f", "%.1f", "%.2f", "%.3f", "%10f", "%-10f|", "%010f", "%'f", "%%%f", "%", "%d", "%f%f", "a%.1fb", "% f", "%.f", "%5.1f"]), lambda: "--padding=" + r.choice(["10", "-10", "0", "x", "3"]), lambda: "--suffix=" + r.choice(["B", "b/s", "K"]), lambda: "--invalid=" + r.choice(["abort", "fail", "warn", "ignore"]), "--debug", "--grouping", lambda: "--field=" + r.choice(["1", "2", "1-2", "-", "2-", "-3", "0", "x"]), "--header", "--header=2", lambda: "-d" + r.choice([":", " ", ",", "xx"]), "-z"], 4))
    return o + r.choice([[], ["--"] + [near() + sfx() for _ in range(r.randrange(1, 4))], ["--"] + [near() + sfx() for _ in range(r.randrange(1, 4))], ["--"] + [near()]])
def g_stdbuf(r): return flat(some(r, [lambda: "-o" + r.choice(["L", "0", "1", "4096", "1K", "1KB", "2M", "x", "", "-1", "9" * 25, " 5", "l"]), lambda: "-e" + r.choice(["L", "0", "8"]), lambda: "-i" + r.choice(["0", "L", "1024", "1k"]), "--output=L", "--err=0", "--input=3", "-x"], 3)) + r.choice([g_run(r), ["env"], ["env"], ["uniq", "f1"], []])
def g_sync(r): return some(r, ["-d", "-f", "--data", "--file", "-x", "--bogus", "-df"], 2) + [x for x in files(r) if x != "-"]
def g_stty(r):
    flag = lambda: r.choice(["", "", "-"]) + r.choice("parenb parodd cs5 cs6 cs7 cs8 hupcl cstopb cread clocal crtscts ignbrk brkint ignpar parmrk inpck istrip inlcr igncr icrnl ixon ixoff iuclc ixany imaxbel iutf8 opost olcuc ocrnl onlcr onocr onlret ofill ofdel nl0 nl1 cr0 cr1 cr2 cr3 tab0 tab1 tab2 tab3 bs0 bs1 vt0 vt1 ff0 ff1 isig icanon iexten echo echoe echok echonl noflsh xcase tostop echoprt echoctl echoke flusho extproc hup tandem crterase crtkill prterase ctlecho cmspar".split())
    many = lambda: r.choice(["sane", "raw", "-raw", "cooked", "-cooked", "cbreak", "-cbreak", "nl", "-nl", "evenp", "-evenp", "oddp", "parity", "-parity", "pass8", "-pass8", "litout", "-litout", "ek", "dec", "crt", "lcase", "-lcase", "decctlq", "-decctlq", "tabs", "-tabs", "LCASE", "-sane", "drain", "-drain"])
    key = lambda: [r.choice("intr quit erase kill eof eol eol2 swtch start stop susp rprnt werase lnext discard min time".split()), r.choice(["^C", "^?", "^-", "undef", "x", "", "^", "0", "3", "0x1b", "033", "255", "256", "-1", "^c", "M-a", "é", "1b"])]
    size = lambda: [r.choice(["rows", "cols", "columns", "line", "ispeed", "ospeed"]), r.choice(["0", "24", "80", "132", "65535", "65536", "-1", "x", "", "0x20", "9600", "38400", "1k"])]
    if r.random() < .3: return r.choice([["-a"], [], ["-g"], ["size"], ["speed"], ["--all"], ["--save"], ["-a", "-g"], ["-a", "echo"], ["-F", "missing"], ["-F", "f1"], ["--file=/dev/null"], ["-F/dev/null", "-a"], ["-g", "-a"], ["rows"], ["erase"]])
    # Together with a speed the original finds fault with what it saved itself.
    if r.random() < .03: return ["500:5:bf:8a3b:3:1c:7f:15:4:0:1:0:11:13:1a:0:12:f:17:16" + ":0" * 16]
    all = flat([r.choice([flag, flag, flag, flag, many, many, key, key, size, lambda: r.choice(["size", "speed", "9600", "0", "38400", "bogus", "-bogus", "1:2:3"])])() for _ in range(r.choice([1, 1, 2, 3, 5]))])
    if r.random() < .1: all.insert(r.randrange(len(all) + 1), "--"); all += r.choice([[], ["-a"], ["-g"], ["sane"], ["--"]])
    return all
def g_yes(r): return r.choice([["--help"], ["--version"], ["--he"], ["--bogus"], ["-x"], ["--version=x"], ["a", "--bogus"], ["--", "-x"], ["a", "-n"], ["--help", "x"], ["x" * 5000], ["a", "b c", ""], [], ["--"], ["", ""], ["é", "\n"], ["x" * 70000, "y"]])
def g_base32(r): return flat(some(r, ["-d", "-d", "-di", "-i", "--decode", "-w0", "-w1", "-w7", "-w76", "--wrap=8", "-wx", "-w", "-w-1", "-w99999999999999999999", "--ignore", "-x", "--wr=3"], 2)) + r.choice([[], [], ["f1"], ["f2"], ["b64"], ["empty"], ["-"], ["missing"], ["dir"], ["f1", "f2"]])
def g_basenc(r): return [r.choice(["--base64", "--base64url", "--base32", "--base32hex", "--base16", "--base2msbf", "--base2lsbf", "--z85", "--base58", "--base"])] * r.choice([1, 1, 1, 1, 0, 2]) + g_base32(r)
def g_factor(r):
    small = lambda: r.choice([2, 3, 5, 7, 11, 13, 97, 101, 65537, 1000003, 4294967291, 4294967311, 18446744073709551557]); big = lambda: r.choice([r.randrange(1 << r.randrange(1, 64)), r.randrange(1 << r.randrange(60, 76)), small() * small(), small() ** r.randrange(1, 5), 2 ** r.choice([31, 32, 63, 64, 127, 128]) + r.choice([-1, 0, 1]), r.randrange(10 ** 20)])
    return some(r, ["-h", "--exponents", "--exp", "--", "-x"], 1) + [r.choice([lambda: str(big()), lambda: str(big()), lambda: str(r.randrange(200)), lambda: r.choice(["", "x", "+5", " 7", "-3", "007", "1e3", "0x10", "5x", "1.5", "0", "1", "9" * 39, "9" * 45, "12 15"])])() for _ in range(r.choice([0, 1, 1, 2, 4]))]
def g_getopt(r):
    words = ["-a", "-b", "-ab", "-bx", "-c", "-cx", "--long", "--lo", "--req", "--req=5", "--re", "v", "--opt", "--opt=", "--opt=q", "-", "--", "x y", "it's", "", "-abc", "--bogus", "-z", "a!b", "c\\d", "n\nl", "--long=3", "-W", "long", "-Wlong", "-req", "-o", "-1", "t\tb", "é", "-:", "-?"]
    shorts = ["ab:c::", "ab", "+ab:", "-ab:c", "a", "", "b:", "a:b::c", "ab:c::W;", ":ab:", "-+a", "a?b", "é"]; longs = ["long,req:,opt::", "long", "req:,rex", "opt::,optic", "long long2", "long,,req:", "a,b:", "", "long,lot:,lo"]
    if r.random() < .2: return [r.choice(shorts)] + r.choices(words, k=r.randrange(6))
    return flat([r.choice([["-o", r.choice(shorts)], ["-o", r.choice(shorts)], ["-l", r.choice(longs)], ["-l", r.choice(longs)], ["--options=" + r.choice(shorts)], ["-a"], ["-u"], ["-q"], ["-Q"], ["-n", "foo"], ["-s", r.choice(["sh", "bash", "csh", "tcsh", "zsh"])], ["-T"] if r.random() < .1 else ["-a"]]) for _ in range(r.randrange(1, 5))]) + r.choice([["--"], ["--"], []]) + r.choices(words, k=r.randrange(6))
def g_file(r): return some(r, ["-b", "-i", "--mime-type", "--mime-encoding", "-L", "-h", "-N", "-F=", "-0", "-s"], 2) + [r.choice(["kind", "kind", "kind", "broken", "broken", "broken", "f1", "f2", "dir", "missing", "empty", "nums", "-"]) for _ in range(r.choice([1, 1, 2, 3]))]
def kinds(r):
    """A small file of a kind that programs write, whole."""
    import bz2, gzip, io, lzma, sqlite3, tarfile, wave, zipfile, zlib
    b = io.BytesIO(); w, h = r.randrange(1, 5000), r.randrange(1, 5000); text = blob(r)[:900]; k = r.randrange(17)
    png = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    if k == 0: return b"\x89PNG\r\n\x1a\n" + png(b"IHDR", struct.pack(">IIBBBBB", w, h, *r.choice([(8, 2), (8, 6), (1, 0), (8, 3), (16, 4)]), 0, 0, r.randrange(2))) + png(b"IDAT", zlib.compress(text)) + png(b"IEND", b"")
    if k == 1: return gzip.compress(text, r.choice([1, 6, 9]), mtime=r.choice([0, 1700000000]))
    if k == 2: return bz2.compress(text, r.randrange(1, 10))
    if k == 3: return lzma.compress(text, check=r.choice([0, 1, 4, 10]))
    if k == 4:
        with zipfile.ZipFile(b, "w") as z:
            for n in r.choice([["a.txt"], ["d/", "d/x"], ["AndroidManifest.xml", "classes.dex"]]): z.writestr(zipfile.ZipInfo(n, (2024, 2, 3, 4, 5, 6)), b"" if n[-1] == "/" else text, r.choice([0, 8]))
        return b.getvalue()
    if k == 5:
        with tarfile.open(fileobj=b, mode="w", format=r.choice([0, 1, 2])) as z: i = tarfile.TarInfo("x"); i.size = len(text); z.addfile(i, io.BytesIO(text))
        return b.getvalue()
    if k == 6:
        with wave.open(b, "wb") as z: z.setnchannels(r.randrange(1, 4)); z.setsampwidth(r.randrange(1, 4)); z.setframerate(r.choice([8000, 44100, 48000])); z.writeframes(bytes(96))
        return b.getvalue()
    if k == 7: z = sqlite3.connect(":memory:"); z.execute("pragma user_version=%d" % r.randrange(3)); z.execute("create table t(a)"); z.commit(); return z.serialize()[:4096]
    if k == 8: return r.choice([b"GIF87a", b"GIF89a"]) + struct.pack("<HH", w, h) + bytes(9)
    if k == 9: return b"\xff\xd8\xff\xe0\0\x10JFIF\0\1\1" + bytes([r.randrange(3)]) + struct.pack(">HH", 72, 72) + b"\0\0" + r.choice([b"", b"\xff\xfe\0\7hallo"]) + b"\xff" + r.choice([b"\xc0", b"\xc2"]) + b"\0\x11\x08" + struct.pack(">HH", h, w) + b"\3\1\x22\0\2\x11\1\3\x11\1" + b"\xff\xd9"
    if k == 10: return b"\xca\xfe\xba\xbe\0\0\0" + bytes([r.randrange(45, 68)]) + bytes(40)
    if k == 11: return zlib.compress(text, r.choice([1, 6, 9]))
    if k == 12: return json.dumps(r.choice([{"a": [1, 2, {"b": None}]}, [], [1.5, "é"], {}, [[["x"]]]]), ensure_ascii=r.random() < .5).encode() + r.choice([b"", b"\n"])
    if k == 13: return r.choice([b"#!/bin/sh", b"#!/bin/bash -e", b"#! /usr/bin/env python3", b"#!/usr/bin/perl", b"#!/usr/bin/env node", b"#!/opt/x y"]) + r.choice([b"\n", b"\r\n"]) + r.choice([b"echo hi\n", "é\n".encode(), b"x\r\n"])
    if k == 14: return b"\0\0\0\x18ftyp" + r.choice([b"isom", b"mp42", b"M4A ", b"qt  ", b"avif", b"heic", b"avc1", b"3gp5", b"iso7", b"XXXX"]) + bytes(40)
    if k == 15: return r.choice([b"<!DOCTYPE html>\n<html></html>\n", b"<?xml version=\"1.0\"?>\n<a/>\n", b"<svg xmlns=\"x\"></svg>\n", b"%PDF-1.7\n%x\n", b"-----BEGIN CERTIFICATE-----\nabc\n", b"diff --git a/x b/x\n"[:0] + b"#include <a.h>\nint x;\n"])
    return open(shutil.which("true", path="/usr/bin:/bin"), "rb").read()
def broken(r, d):
    """The same with some bytes changed or the end missing."""
    d = bytearray(d)
    if r.random() < .3: return bytes(d[:r.randrange(len(d) + 1)])
    for _ in range(r.choice([1, 2, 4, 12])):
        if d: at = r.randrange(min(len(d), r.choice([16, 64, 512, 4096]))); m = r.choice([1, 2, 4, 8]); d[at:at + m] = bytes([r.choice([0, 255, 127, 128, 1, r.randrange(256)])]) * m
    return bytes(d)
# Users for id and groups: with and without a name, and what only looks like one.
WHO = ["root", "0", "+0", "daemon", "bin", "1", "nobody", "65534", "12345", "+12345", "nosuch", "", "00", " 0", "0 ", "-1", "4294967295", "4294967296", "9" * 21, "root:root", "odd1", "odd2", "77", "1e3"]
globals()["g_["] = lambda r: g_test(r) + (["]"] if r.random() < .95 else [])
def g_whereis(r): return flat(some(r, ["-b", "-m", "-s", "-u", ["-B", "/usr/bin", "/etc", "-f"], ["-M", "/usr/share/man/man1", "-f"], "-z", "--bogus"], 3)) + [r.choice(["ls", "cat", "passwd", "gzip", "nosuch", "/usr/bin/cp", "hosts", "bash", "libc.so"]) for _ in range(r.randrange(4))]
def g_mountpoint(r): return some(r, ["-q", "-d", "--nofollow", "-x", "--fs-devno", "--bogus"], 2) + r.choices(["/", "/proc", "/dev", "/dev/shm", "/sys/..", "/proc/", "dir", "f1", "lnk", "loop", "dead", "missing", "way", "/dev/null", ""], k=r.choice([1, 1, 1, 1, 0, 2]))
def g_namei(r): return some(r, ["-l", "-m", "-o", "-v", "-x", "-n", "-lx", "-mo", "-nv", "--long", "--bogus"], 2) + r.choices(["dir/deep", "lnk", "up", "deep/..", "./dir//deep/", "loop", "dead", "missing/x", "f1/x", "way/way/up", "/", "/usr/bin/../lib", "/proc/sys", "/etc/passwd", "é", "."], k=r.choice([1, 1, 2, 3, 0]))
def g_sysctl(r): return some(r, ["-n", "-N", "-b", "-e", "-q", "--values", "--names", "--dry-run"], 2) + r.choices(["kernel.ostype", "kernel/osrelease", "kernel.pid_max", "kernel.random.poolsize", "nope.x", "nope", "net.ipv4.conf.all", "net/ipv4/conf/lo/forwarding", "kernel.printk", "fs.file-max", "vm.overcommit_memory", "net.ipv4.conf.all/x", "vm.drop_caches", "kernel.pty"], k=r.randrange(1, 4))
def g_dmesg(r): return ["-F", r.choice(["log"] * 9 + ["missing"])] + flat(some(r, ["-t", "-d", "-r", "-x", "-J", "-k", "-u", "-e", "-T", "--noescape", "-L=always", "-L=never", "-H", lambda: ["-l", r.choice(["err", "warn,err", "err+", "+warn", "debug", "x", "INFO"])], lambda: ["-f", r.choice(["kern", "daemon,user", "x"])], lambda: "--time-format=" + r.choice(["ctime", "iso", "reltime", "delta", "notime", "raw", "x"]), "--bogus"], 4))
def log_lines(r):
    """What `syslog(2)` gives, with times that go forwards."""
    at = 0; out = b""
    for _ in range(r.randrange(1, 30)): at += r.choice([0, 1, 999, 250000, 10**6, 61 * 10**6]); out += b"<%d>[%5d.%06d] %s\n" % (r.choice([0, 3, 4, 5, 6, 7, 12, 30, 86]), at // 10**6, at % 10**6, r.choice([b"usb 1-1: new device", b"plain words", b"a: b: c", b"tab\there", b"\x01\xff odd", b"two\nlines", "é ü".encode(), b"", b"[mem 0x0-0x1] usable", b"x" * 300]))
    return out
def g_run_parts(r): return flat(some(r, ["--test", "--list", "-v", "--report", "--reverse", "--exit-on-error", "--lsbsysinit", "--new-session", ["-a", "one"], "--arg=two", "--umask=077", "--regex=^a", "--regex=(b|sh)$", "--regex=[0-9]+", "--bogus"], 4)) + r.choice([["parts"], ["parts"], ["parts"], ["parts/"], []])
def g_strings(r): return flat(some(r, [lambda: ["-n", r.choice(["1", "2", "3", "4", "8", "010", "0x3", "x", "2k", "-2"])], lambda: "-" + r.choice("12358"), lambda: ["-t", r.choice("dox")], "-o", "-f", "-w", "-a", "-d", lambda: ["-e", r.choice("sSblBL")], lambda: ["-U", r.choice(["d", "i", "x", "hex", "bogus"])], lambda: ["-s", r.choice(["", ":", "--"])], "--bogus"], 4)) + r.choices(["mixed", "mixed", "mixed", "f1", "f3", "empty", "missing", "-", "sh"], k=r.choice([1, 1, 2]))
def mixed(r):
    """Letters of every width between bytes that are none."""
    word = lambda: r.choice(["a", "no", "four", "some words", "tab\there", "x" * 300, "end\r\n", "\u00e9t\u00e9", "\u20ac10"])
    return b"".join(r.choice([lambda: word().encode(r.choice(["utf-8", "latin-1", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be"]), "replace"), lambda: r.randbytes(r.choice([1, 2, 9])), lambda: bytes(r.choice([1, 2, 3, 4])), lambda: bytes(r.choices(range(256), k=5))])() for _ in range(r.choice([3, 30, 300, 9000])))
def g_bc(r): return r.choice([[], [], ["-q"], ["-w"], ["-l"]]) + r.choice([[], [], [], ["missing"]]) * (r.random() < .2) + ["calc%d" % r.randrange(8)]
def calc(r):
    """A program for bc, where nothing runs for long."""
    num = lambda: r.choice([lambda: str(r.randrange(20)), lambda: str(r.randrange(10 ** r.randrange(1, 40))), lambda: "%d.%0*d" % (r.randrange(10 ** r.randrange(1, 20)), r.randrange(1, 25), r.randrange(10 ** 9)), lambda: r.choice(["A", "FF", "1F.8", ".1", "Z9", "1.0", "999999999", "1000000000000000000", ".000000001"])])()
    def ex(d):
        if d < 1 or r.random() < .2: return num() if r.random() < .6 else r.choice(["a", "b", "x[%d]" % r.randrange(4), "last", "scale", "obase"])
        return r.choice([lambda: ex(d - 1) + r.choice(" + ,-,*,/,%,+,*, <,>=,==,&&,||".split(",")) + ex(d - 1), lambda: "(" + ex(d - 1) + ")", lambda: " -" + ex(d - 1), lambda: "(" + ex(d - 1) + ")^" + r.choice(["2", "3", "0", "17", "1", "-2"]), lambda: "sqrt(" + ex(d - 1) + ")", lambda: r.choice(["length(", "scale("]) + ex(d - 1) + ")", lambda: r.choice(["a++", " ++b", "x[1]++", " --x[2]"]), lambda: r.choice(["f(%s)", "g(%s,x[])", "h(y[],%s)"]) % ex(d - 1)])()
    def st(d): return r.choice([lambda: ex(3), lambda: ex(3), lambda: r.choice(["a", "b", "x[2]", "y[0]"]) + r.choice(["=", "+=", "-=", "*=", "/=", "%="]) + ex(2), lambda: "scale=%d" % r.choice([0, 1, 5, 20, 33]), lambda: r.choice(["obase=", "ibase="]) + r.choice(["A", "2", "8", "16", "A"]), lambda: 'print "t\\n",' + ex(1), lambda: '"text"', lambda: "if(%s) %s else %s" % (ex(1), st(0), st(0)) if d else "1", lambda: "for(i=0;i<3;i++){%s;if(i==1)continue;%s}" % (st(0), st(0)) if d else "2"])()
    return "define f(x){auto a,b[];a=x/2;b[1]=a;if(x>5)return(a);return b[1]+x}\ndefine g(x,y[]){y[1]=x;return y[0]+y[1]+y[2]}\ndefine h(*y[],x){y[2]=x;y[0]+=1;return x*2}\n" + "".join(";".join(st(1) for _ in range(r.randrange(1, 4))) + "\n" for _ in range(r.randrange(1, 7))) + "quit\n"
# Shows what a program may do once it runs, and where.
LOOK = ["sh", "-c", "id; grep -E '^(Cap|NoNew|Seccomp:|Groups)' /proc/self/status; cat /proc/self/uid_map /proc/self/gid_map /proc/self/setgroups; ulimit -a; pwd; echo $HOME $USER; echo /proc/[0-9]* | wc -w | sed 's/^.$/few/;s/^..*[0-9]$/many/'"]
NEIGHBOURS = []  # processes in other namespaces, for nsenter
def g_prlimit(r):
    lim = lambda: r.choice(["", "", "=100", "=50:60", "=7:", "=:200", "=unlimited", "=unlimited:5", "=x", "=5:x", "=:", "=", "=-1", "= 5", "=+5", "=1:2:3", "=18446744073709551616", "=300:200"])
    return flat(some(r, [lambda: "--" + r.choice(["nofile", "nproc", "core", "cpu", "nofi", "stack", "rss", "locks", "nice", "n", "msgqueue", "rttime"]) + lim(), lambda: "-" + r.choice("cnuimxleqrys") + lim(), lambda: "-" + r.choice("cnumxl") + lim()[1:], lambda: ["-o", r.choice(["SOFT", "hard,units", "RESOURCE,DESCRIPTION", "x", "", "SOFT,,HARD", "+SOFT", "units,soft,resource"])], "--raw", "--noheadings", "--verbose", lambda: ["-p", r.choice(["0", "99999999", "x", "-1", "", "1x", "9" * 12])], "--bogus"], 4)) + r.choice([[], [], [], LOOK, LOOK, ["/nope"], [""], ["sh", "-c", "exit 4"]])
def g_setpriv(r):
    caps = lambda: ",".join(r.choice("+++--") + r.choice(["net_raw", "sys_admin", "chown", "all", "cap_12", "KILL", "cap_99", "bogus", "", "setuid", "net_admin"]) for _ in range(r.choice([1, 1, 2, 3]))) if r.random() < .95 else r.choice(["", "chown", "+"])
    who = lambda: r.choice(["1", "65534", "0", "nobody", "daemon", "nosuch", "12x", "", "777"])
    bits = lambda: ",".join(r.choice("+-") + r.choice(["noroot", "noroot_locked", "no_setuid_fixup", "keep_caps_locked", "keep_caps", "x", "all"]) for _ in range(r.choice([1, 2])))
    return r.choice([["-d"], ["-dd"], ["-d", "--nnp"], ["--list-caps"], ["--list-caps", "x"]]) if r.random() < .06 else flat(some(r, ["--nnp", "--no-new-privs", lambda: ["--inh-caps", caps()], lambda: "--bounding-set=-" + r.choice(["all", "net_raw", "chown,-kill"]), lambda: ["--inh-caps", "+net_raw,+chown", "--ambient-caps", r.choice(["+net_raw", "+chown,-net_raw", "-all"])], lambda: ["--reuid", who()], lambda: ["--regid", who()], lambda: ["--ruid", who()], lambda: ["--egid", who()], "--clear-groups", "--clear-groups", "--keep-groups", "--init-groups", lambda: "--groups=" + r.choice(["5", "5,4,5", "users,1", "x", "", "5,"]), lambda: ["--securebits", bits()], lambda: ["--pdeathsig", r.choice(["TERM", "keep", "clear", "9", "sigkill", "x"])], "--reset-env", lambda: ["--landlock-access", r.choice(["fs:write-file", "fs:make-dir,refer", "fs", "fs:x"])], lambda: ["--landlock-access", "fs", "--landlock-rule", "path-beneath:" + r.choice(["execute,read-file,read-dir", "", "x"]) + ":" + r.choice(["/", "/", "/usr", "/nope"])], lambda: ["--ptracer", r.choice(["any", "x", "0"])], "--bogus"], 4)) + r.choice([LOOK, LOOK, LOOK, LOOK, ["/nope"], []])
def g_unshare(r):
    maps = lambda: r.choice(["0:0:1", "0:0:10", "5:5:20", "0:10:10", "3,4,5", "all", "x", "0:0", "0:0:1:2", "7:0:3"])
    out = flat(some(r, ["-m", "-u", "-i", "-n", "-C", "-T", "-U", "-r", "-c", "-f", ["-p", "-f"], ["-p", "-f", "--mount-proc"], lambda: ["--map-user", r.choice(["5", "0", "9", "daemon", "x", "15"])], lambda: ["--map-group", r.choice(["5", "0", "audio", "x"])], lambda: ["--map-users", maps()], lambda: ["--map-users", maps()], lambda: ["--map-groups", maps()], lambda: ["--propagation", r.choice(["slave", "shared", "unchanged", "private", "x"])], lambda: ["--setgroups", r.choice(["allow", "deny", "x"])], "--keep-caps", lambda: "--kill-child" + r.choice(["", "=TERM", "=x", "=9"]), lambda: ["-w", r.choice(["/", "/usr", "/nope"])], lambda: ["-R", r.choice(["/", "/nope"])], lambda: ["-S", r.choice(["0", "1", "5", "x"])], lambda: ["-G", r.choice(["0", "1", "5", "x"])], lambda: ["-T", "--monotonic", r.choice(["5", "x", "-3"])], ["--boottime", "9"], "--uts=/nope", "--bogus"], 5))
    return out + r.choice([LOOK, LOOK, LOOK, ["/nope"], ["sh", "-c", "exit 3"], ["sh", "-c", "kill -9 $$"]])
def g_nsenter(r):
    import os
    t = str(r.choice([p.pid for p in NEIGHBOURS] or [1]))
    return ["-t", t] * (r.random() < .95) + flat(some(r, ["-m", "-u", "-i", "-n", "-p", "-C", "-T", "-U", "-U", "-a", ["-r", "-w"], "-w", "-w/usr", "-W/", "-e", "-F", "--preserve-credentials", ["-U", "--keep-caps"], lambda: ["-S", r.choice(["0", "1", "follow", "x"])], lambda: ["-G", r.choice(["0", "1", "follow", "x"])], f"--uts=/proc/{t}/ns/uts", "--net=/nope", f"-i/proc/{t}/ns/ipc", "--bogus"], 5)) + r.choice([LOOK, LOOK, LOOK, ["/nope"], ["sh", "-c", "exit 3"], ["sh", "-c", "kill -9 $$"]])
def g_lscpu(r): return ["-s", r.choice(["machine"] * 9 + ["missing"])] + flat(some(r, [lambda: r.choice(["-e", "-p", "-C", "-e", "-p"]), lambda: r.choice(["-e=", "-p="]) + r.choice(["", "+"]) + ",".join(r.choice(["CPU", "core", "Socket", "node", "cache", "online", "mhz", "maxmhz", "MINMHZ", "scalmhz%", "modelname", "bogomips", "x", "cluster"]) for _ in range(r.randrange(4))), lambda: "-C=" + r.choice(["", "+"]) + r.choice(["name,ways", "ONE-SIZE", "type,sets,level", "x"]), "-J", "-r", "-B", "-x", "-y", "-a", "-b", "-c", "--output-all", "--hierarchic", "--hierarchic=never", "extra", "--bogus"], 4))
def machine(r, top):
    """What the kernel would tell of a made-up machine, for `lscpu`."""
    def w(p, t): os.makedirs(os.path.dirname(f"{top}/{p}"), exist_ok=True); open(f"{top}/{p}", "w").write(f"{t}\n")
    sockets, cores, threads = r.choice([1, 1, 2, 4]), r.choice([1, 2, 3, 8]), r.choice([1, 2]); n = sockets * cores * threads; far = r.random() < .5; gap = r.choice([1, 2]); base = "sys/devices/system/cpu/"
    at = {c: divmod(c % (sockets * cores), cores) if far else (c // (cores * threads), c // threads % cores) for c in range(n)}; on = [c for c in range(n) if not c or r.random() < .9]
    mask = lambda s: "".join(f"{sum(1 << c for c in s):016x}"[i:i + 8] + "," * (i == 0) for i in (0, 8)) if n > 32 else f"{sum(1 << c for c in s):x}"; listed = lambda s: ",".join(map(str, s))
    w(base + "possible", f"0-{n + 1}"); w(base + "present", f"0-{n - 1}" if n > 1 else "0"); w(base + "online", listed(on)); w("sys/kernel/cpu_byteorder", "little")
    caches = [("Data", 1, 48), ("Instruction", 1, 32), ("Unified", 2, r.choice([512, 1280, 2048])), ("Unified", 3, r.choice([32768, 36608]))][:r.choice([0, 1, 3, 4])]; clocks = r.random() < .5; ids = r.random() < .8
    for c in on:
        twins = [x for x in on if at[x] == at[c]]; near = [x for x in on if at[x][0] == at[c][0]]; p = f"{base}cpu{c}/"
        for a, b in (("thread_siblings", mask(twins)), ("core_siblings", mask(near)), ("core_id", at[c][1] * gap), ("physical_package_id", at[c][0])): w(p + "topology/" + a, b)
        for i, (kind, level, size) in enumerate(caches):
            s = twins if level < 3 else near
            for a, b in (("type", kind), ("level", level), ("size", f"{size}K"), ("ways_of_associativity", 8), ("number_of_sets", size * 2), ("coherency_line_size", 64), ("physical_line_partition", 1), ("shared_cpu_map", mask(s))) + ((("id", min(s)),) if ids else ()): w(f"{p}cache/index{i}/{a}", b)
        if clocks: m = r.choice([4200000, 5100000]); w(p + "cpufreq/cpuinfo_max_freq", m); w(p + "cpufreq/cpuinfo_min_freq", 800000); w(p + "cpufreq/scaling_cur_freq", r.randrange(400000, m))
    for k in range(r.choice([0, 1, 2])): w(f"sys/devices/system/node/node{k}/cpumap", mask([c for c in on if at[c][0] % 2 == k]))
    for v in r.sample(["l1tf", "spectre_v1", "mds"], r.randrange(3)): w(base + "vulnerabilities/" + v, r.choice(["Not affected", "Mitigation; PTI"]))
    flags = "fpu sse2 " + r.choice(["", "lm ", "lm vmx ", "lm svm ", "lm hypervisor "]) + "avx"
    w("proc/cpuinfo", "\n".join(f"processor\t: {c}\nvendor_id\t: GenuineIntel\ncpu family\t: 6\nmodel\t\t: 106\nmodel name\t: Made Up(R) CPU @ 2.00GHz\nstepping\t: 6\ncpu MHz\t\t: {r.randrange(800000, 4000000) / 1000:.3f}\nflags\t\t: {flags}\nbogomips\t: 4000.00\naddress sizes\t: 46 bits physical, 57 bits virtual\npower management:\n" for c in on))
GEN = {k[2:].replace("run_parts", "run-parts"): v for k, v in list(globals().items()) if k.startswith("g_") and k not in ("g_paths", "g_run", "g_check", "g_number", "g_stops")}
LOCALES = [{}, {"TZ": "America/New_York"}, {"TZ": "Asia/Kolkata"}, {"TZ": "Foo/Bar"}, {"LC_ALL": "C", "A": "0", "B": "b"}, {"LC_ALL": "C.UTF-8"}, {"LANG": "C.UTF-8"}, {"LANG": "en_US.UTF-8"}, {"LC_ALL": "xx_YY.UTF-8"}, {"LANG": "C.UTF-8", "LC_TIME": "xx_YY.UTF-8"}, {"LC_CTYPE": "C.UTF-8", "LANG": "xx_YY"},
           {"LC_COLLATE": "en_US.UTF-8"}, {"LC_CTYPE": "C", "LANG": "en_US.UTF-8"}, {"LC_COLLATE": "C", "LANG": "en_US.UTF-8"}, {"LC_NUMERIC": "de_DE.UTF-8"}, {"LC_TIME": "de_DE.UTF-8", "LANG": "C"}, {"LC_CTYPE": "en_US.iso88591"}, {"POSIXLY_CORRECT": "1"}, {"POSIXLY_CORRECT": "", "LC_ALL": "C.UTF-8"}]

def setup(d, data):
    with open(os.path.join(d, "scr"), "w") as f: f.write("echo script $1\n")
    os.chmod(os.path.join(d, "scr"), 0o755)
    for n, b in data.items():
        with open(os.path.join(d, n), "wb") as f: f.write(b)
    open(os.path.join(d, "é"), "w").write("x\n")
    os.mkdir(os.path.join(d, "dir")); os.mkdir(os.path.join(d, "dir", "deep"))
    for a, b in {"lnk": "f1", "loop": "loop", "dead": "gone/x", "deep": "dir/deep/", "up": "../d/dir/../lnk", "way": "."}.items(): os.symlink(b, os.path.join(d, a))

def tree(d):
    out = {}
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        out[n] = open(p, "rb").read() if os.path.isfile(p) else "dir"
    return out

FULL = os.open("/dev/full", os.O_WRONLY)
def plain(env):
    """bcore treats every locale of UTF-8 like C.UTF-8 and every other one like C, so that is what the original gets."""
    return {k: v if k[:2] != "LC" and k != "LANG" else "C.UTF-8" if v.lower().replace("-", "").endswith("utf8") else "C" for k, v in env.items()}

def one(binary, name, args, d, inp, mode, env, full=False, who=None, state=None):
    e = {"PATH": "/usr/bin:/bin", **env}
    kw = dict(executable=binary, cwd=d, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if full: kw["stdout"] = FULL
    if who: kw |= dict(user=who[0], group=who[1], extra_groups=who[2])
    if state is not None:
        # A terminal in some state: what it is afterwards counts as well.
        a, b = os.openpty(); had = termios.tcgetattr(b); 
        # It says no where it can't have all of it, and has the rest.
        try: termios.tcsetattr(b, termios.TCSANOW, [x ^ y for x, y in zip(had[:4], state[0])] + had[4:])
        except termios.error: pass
        fcntl.ioctl(b, termios.TIOCSWINSZ, struct.pack("HHHH", *state[1], 0, 0))
        try: p = subprocess.run([name] + args, stdin=b, timeout=4, **kw); return p.returncode, p.stdout, p.stderr, (termios.tcgetattr(b), fcntl.ioctl(b, termios.TIOCGWINSZ, bytes(8)))
        except subprocess.TimeoutExpired: return ("timeout",) * 4
        finally: os.close(a); os.close(b)
    if name.rsplit("/")[-1] == "yes" and not full:
        # It doesn't end by itself, so only its beginning is read.
        p = subprocess.Popen([name] + args, stdin=subprocess.DEVNULL, **kw); out = p.stdout.read(200000); p.stdout.close(); err = p.stderr.read(); return p.wait(), out, err, 0
    try:
        if mode == "file":
            with open(os.path.join(d, "f1"), "rb") as f:
                p = subprocess.run([name] + args, stdin=f, timeout=4, **kw)
                pos = os.lseek(f.fileno(), 0, os.SEEK_CUR)
        else:
            # The whole input waits in the pipe, so both programs see the same reads.
            a, b = os.pipe(); fcntl.fcntl(b, 1031, 1 << 20); os.write(b, inp); os.close(b)
            try: p = subprocess.run([name] + args, stdin=a, timeout=4, **kw)
            finally: rest = os.read(a, 1 << 20); os.close(a)
            pos = len(rest)
    except subprocess.TimeoutExpired: return ("timeout",) * 4
    return p.returncode, p.stdout, p.stderr, pos

def original(folder, t):
    # `shasum` comes with Perl, not with coreutils.
    p = os.path.join(folder, t); return next((x for x in (p, "/usr/bin/" + t, "/usr/sbin/" + t) if os.path.exists(x)), "/usr/bin/" + t)

def work(a):
    ours, orig, tools, seconds, seed = a
    r = random.Random(seed); end = time.time() + seconds; n = collections.Counter(); bad = []; seen = set()
    base = tempfile.mkdtemp(prefix="bt-fuzz-", dir="/dev/shm")
    try:
        while time.time() < end:
            data = {k: blob(r) for k in ["f1", "f2", "f3", "we ird", "it's"]}; data["empty"] = b""; data["b64"] = b64(r); data["nums"] = nums(r); data["sums"] = sums(r, data); data["kind"] = kinds(r); data["broken"] = broken(r, data["kind"])
            d = os.path.join(base, "d"); setup(d if not os.mkdir(d) else d, data)
            if "lscpu" in tools: machine(r, d + "/machine")
            if "dmesg" in tools: open(d + "/log", "wb").write(log_lines(r))
            if "strings" in tools: open(d + "/mixed", "wb").write(mixed(r)); os.path.lexists(d + "/sh") or os.symlink("/bin/sh", d + "/sh")
            if "bc" in tools: [open(f"{d}/calc{k}", "w").write(calc(r)) for k in range(8)]
            if "run-parts" in tools:
                os.mkdir(d + "/parts")
                for f in r.sample(["a", "b_c", "10-x", "9", "B", "x.sh", ".hid", "up~", "a-b.c-d", "dir", "link", "Ab-c", "z"], r.randrange(1, 10)):
                    if f == "dir": os.mkdir(d + "/parts/dir"); continue
                    if f == "link": os.symlink("../scr", d + "/parts/link"); continue
                    open(d + "/parts/" + f, "w").write(r.choice(["#!/bin/sh\necho $0 $*\n", "#!/bin/sh\necho err >&2; exit 3\n", "#!/bin/sh\n", "#!/bin/sh\numask; kill -9 $$\n", "no program\n"])); os.chmod(d + "/parts/" + f, r.choice([0o755, 0o755, 0o755, 0o644]))
            for _ in range(40):
                t = r.choice(tools); args = GEN[t](r); t = {"handover": "printf"}.get(t, t); inp = data["sums"] if t.startswith("sha") and r.random() < .7 else data["f2"][:1 << 20]; env = r.choice(LOCALES); mode = r.choice(["file", "pipe"]); env = plain(env) if t in ("env", "printenv", "nice", "timeout", "stdbuf") else env; inp = data["f2"][:1 << 20]
                full = r.random() < .06 and t not in ("nice", "timeout"); as_ = r.choice([t, t, "/usr/bin/" + t, "./x/" + t]); how = dict(full=full)
                # With a PWD that is right, that only looks right, or that lies.
                if t == "pwd": env = {**env, "PWD": r.choice([d, d + "/.", d + "/dir/..", d + "/", "/" + d, d + "//", d + "/way/", d + "/way", base + "/./d", base, "/", "", ".", "d", d + "/f1", d + "/missing", d + "/../d", base + "//d", "/tmp"]), **r.choice([{}, {}, {"POSIXLY_CORRECT": "1"}])}
                if t in ("id", "groups", "whoami") and os.getuid() == 0 and r.random() < .7: how["who"] = r.choice([(12345, 54321, [54321]), (0, 12345, [0, 777]), (1, 1, []), (65534, 65534, [65534, 1, 2, 888]), (12345, 0, [5, 5, 4, 54321]), (77, 77, [77])])
                if t == "stty": how["state"] = ([r.choice([0, 0, r.getrandbits(13) & m]) for m in (0x1fff & ~0x200, 0x1ffd, 0x0f00 & 0x340, 0x0fff & ~0x4)], r.choice([(24, 80), (0, 0), (50, 200), (3, 20)]))
                g = one(original(orig, t), as_, args, d, inp, mode, plain(env), **how); o = one(ours, as_, args, d, inp, mode, env, **how); n[t] += 1
                # How far `sort -c` or a failed read got into a file is nobody's business.
                if t == "sort" or full: g, o = g[:3], o[:3]
                # Whether `nl` knows why a write failed depends on which of stdio's buffers it was.
                if t in ("nl", "comm", "join", "tac") and full and len(g) > 2 and isinstance(g[2], bytes): g, o = ((x[0], x[1], x[2].replace(b": No space left on device", b"")) for x in (g, o))
                # util-linux joins a line of 8191 letters, or twice that and so on, with the next. How far some read before they failed shows nothing.
                if t == "rev" and any(len(x) >= 8191 for x in b"\n".join([*data.values(), inp]).replace(b"\0", b"\n").split(b"\n")): continue
                if t in ("rev", "tac", "join", "comm", "shuf", "xxd"): g, o = g[:3], o[:3]
                # The original can't take a line of 64 KB.
                if t == "tac" and isinstance(g[2], bytes) and b"memory exhausted" in g[2]: continue
                # The signal reaches a command twice, by itself and with its group. Whether a trap runs once or twice is a matter of luck.
                if t == "timeout": g, o = ((x[0], x[1].replace(b"got\ngot\n", b"got\n")) + x[2:] if isinstance(x[1], bytes) else x for x in (g, o))
                # Before a mode like -1 the original names an older failure. In UTF-8 numfmt takes one byte of a wide blank for a blank, and so spoils it.
                if t == "stdbuf": g, o = ((*x[:2], x[2].replace(b": No such file or directory\n", b"\n") if isinstance(x[2], bytes) and b"invalid mode" in x[2] else x[2], *x[3:]) for x in (g, o))
                if t == "numfmt" and any(x in y for x in (b"\xe2\x80\x83", b"\xe3\x80\x80", b"\xe2\x80\xaf") for y in (inp, data["f1"])): continue
                # How far it got into a pipe before it stopped is luck.
                if t in ("numfmt", "base32", "basenc") and mode == "pipe": g, o = g[:3], o[:3]
                # It can add a row of zeros after a missing file.
                if t == "od" and g[0] == 1 and len([x for x in args if not x.startswith("-") or x == "-"]) > 1: continue
                # With -i how far the original fills its room depends on what is garbage.
                if t in ("base32", "basenc"): g, o = g[:3], o[:3]
                # What these two print of a wrong block is made from wrong letters, or nothing.
                if t == "basenc" and g[0] == o[0] == 1 and any("url" in x or "hex" in x for x in args): g, o = (g[0], g[2]), (o[0], o[2])
                # With both, the original tells wrong places and misses the last text.
                if t == "od" and any(x.startswith(("-S", "--str")) for x in args) and any(x.startswith(("-N", "--read")) for x in args): continue
                # What a broken file is, or one of random words, is a guess. It has to end well, and in no time.
                if t == "file" and (full or {"broken", "f1", "f2", "nums", "-"} & set(args) or len(o) > 1 and b"zlib" in o[1]) and g[0] == o[0]: continue
                # A wish that the kernel doesn't grant ends ours. The original starts the program without it.
                if t == "setpriv" and o[0] == 127 and isinstance(o[2], bytes) and b"ambient" in o[2]: continue
                # Two things are wrong, and which one is told first is no matter.
                if t in ("setpriv", "unshare", "nsenter") and g[0] in (1, 127) and o[0] in (1, 127) and not o[1] and o[2]: continue
                # These work with ours, or stop it where the original starts the program with other rights than it was told.
                if t == "unshare" and "deny" in args and b"setgroups: Operation" in g[2] or t == "nsenter" and b"setgroups failed" in (o[2] or b"") or t == "setpriv" and "777" in args and "--reset-env" in args: continue
                # What it told of before a step failed wasn't so yet. And --keep-caps only works there if more than the users' namespace is entered.
                if t == "prlimit" and g[0] == o[0] == 1 and g[2] == o[2]: continue
                # With another user, too, --keep-caps keeps them here. There they are gone without a word.
                if t in ("unshare", "nsenter") and "--keep-caps" in args and "-S" in args and isinstance(g[1], bytes): g, o = ((x[0], re.sub(rb"Cap(Inh|Prm|Eff|Amb).*", b"", x[1]), *x[2:]) for x in (g, o))
                if t == "nsenter" and "--keep-caps" in args and isinstance(g[1], bytes): g, o = ((x[0], re.sub(rb"Cap(Inh|Amb).*", b"", x[1]), *x[2:]) for x in (g, o))
                if t == "prlimit" and isinstance(g[1], bytes): g, o = ((x[0], re.sub(rb"pid \d+:", b"", x[1]), *x[2:]) for x in (g, o))
                # It takes no more columns than there are, and an error of the output has a reason here.
                if t == "lscpu" and ("--output-all" in args and any("=" in x for x in args) or full): continue
                # It shows the limits, too, if the program can't be started.
                if t == "prlimit" and all(isinstance(x[2], bytes) and b"failed to execute" in x[2] for x in (g, o)): continue
                # The original's numbers are text beside a missing one, and a bare - is no JSON.
                if t == "lscpu" and "-y" in args and "-J" in args and isinstance(g[1], bytes) and b": -" in g[1]: continue
                # How far a second line goes in with two times in front, and --raw with a filter, is its own affair.
                if t == "dmesg" and g[0] == o[0] == 1: continue
                # It takes bytes from 0xf8 on for the start of a letter, too, counts wrong behind UTF-8 in hexadecimal, goes on after a write error as if nothing was, and its usage is long.
                if t == "strings" and (full or g[0] == o[0] == 1 or (any(x in ("x", "hex") for x in args) or "i" in args and {"-t", "-o"} & set(args))): continue
                if t == "dmesg" and ({"-d", "--time-format=delta"} & set(args) and {"-l", "-f", "-k", "-u"} & set(args) or "-t" in args and {"-e", "-H", "--time-format=reltime"} & set(args) or len([x for x in args if x in ("-T", "-e", "-H") or x[:13] == "--time-format"]) > 1 or {"-d", "--time-format=delta"} & set(args) and {"-e", "-H", "--time-format=reltime"} & set(args) or "-r" in args and {"-l", "-f", "-k", "-u"} & set(args) or {"-l", "-f", "-k", "-u"} & set(args) and {"-e", "-H", "--time-format=reltime"} & set(args)): continue
                # It names no reason where ours does, ends with 0 after an error, and says `-option' in the old quotes.
                if t == "run-parts": g, o = ((x[0], x[1], x[2].replace(b"Try `", b"Try '"), *x[3:]) if isinstance(x[2], bytes) else x for x in (g, o))
                if t == "sysctl": g, o = ((min(x[0], 1), *x[1:]) if isinstance(x[0], int) else x for x in (g, o))
                if t == "run-parts" and full or t == "sysctl" and isinstance(g[2], bytes) and (b"unrecognized" in g[2] or b"coexist" in g[2]) or t == "whereis" and "-u" in args: continue
                # Where in its own code a mistake was is nobody's business, nor how often it is told. And 0 has no sign here.
                if t == "bc" and (full or g[0] == o[0] == 1): continue
                if t == "bc": g, o = ((x[0], re.sub(rb"(^|\n)-0(?=\n)", rb"\g<1>0", x[1]), len(x[2]) > 0) if isinstance(x[1], bytes) else x for x in (g, o))
                # Help texts are our own.
                if all(isinstance(x[1], bytes) and (b"Usage: " in x[1][:12] or b"coreutils) " in x[1][:40] or b" (bcore)" in x[1][:40]) for x in (g, o)) or t == "hostname" and all(isinstance(x[2], bytes) and x[2][:7] == b"Usage: " for x in (g, o)): g, o = g[:1], o[:1]
                if g != o:
                    what = [k for k, x, y in zip(("exit", "stdout", "stderr", "stdin position"), g, o) if x != y]
                    key = (t, tuple(what), tuple(sorted(x[:2] for x in args if x.startswith("-"))))
                    if key in seen: continue
                    seen.add(key); bad.append((t, args, env, mode + (" full" if full else ""), what, [(x[:160] if isinstance(x, bytes) else x) for x in g], [(x[:160] if isinstance(x, bytes) else x) for x in o]))
            shutil.rmtree(d)
    finally: shutil.rmtree(base, ignore_errors=True)
    return n, bad

def dates(ours, orig, seconds, seed):
    """Dates in words, hundreds in one call through `date -f`, in many zones, and formats."""
    r = random.Random(seed); print("seed", seed); end = time.time() + seconds; n = 0; bad = {}
    month = "jan feb Mar APR may june jul Aug september oct Nov. dec".split(); day = "mon Tue wednesday thu friday sat Sun. thurs".split(); unit = "year month week day hour minute min sec second fortnight days weeks months years hours mins seconds".split(); zone = "UTC GMT EST EDT PST CET CEST Z A M T JST IST BST utc est NZST MSK".split(); num = lambda *k: str(r.choice(k or (0, 1, 2, 3, 5, 10, 12, 15, 24, 30, 31, 45, 59, 60, 90, 100, 365, 1000, 2024)))
    year = lambda: str(r.choice([1, 69, 70, 99, 0, 24, 1899, 1900, 1901, 1950, 1970, 1999, 2000, 2023, 2024, 2024, 2024, 2026, 2037, 2038, 2100, 2500, 9999]))
    def date():
        y, m, d = year(), r.randint(1, 12), r.choice([1, 2, 9, 10, 15, 28, 29, 30, 31]); w = r.choice(month)
        if r.random() < .1: y, m, d = r.choice([("2024", 3, 10), ("2024", 11, 3), ("2024", 3, 31), ("2024", 10, 27), ("2024", 2, 29), ("2023", 2, 29)])
        return r.choice([f"{y}-{m:02}-{d:02}", f"{y}-{m}-{d}", f"{m}/{d}/{y}", f"{m}/{d}", f"{y}/{m}/{d}", f"{w} {d}", f"{d} {w}", f"{d} {w} {y}", f"{w} {d} {y}", f"{w} {d}, {y}", f"{d}-{w}-{y}", f"{w}-{d}-{y}", f"{y:0>4}{m:02}{d:02}", f"{y[-2:]:0>2}{m:02}{d:02}"])
    def clock():
        h, m = r.choice([0, 1, 2, 2, 3, 11, 12, 13, 23]), r.choice([0, 0, 30, 30, 59])
        return r.choice([f"{h}:{m:02}", f"{h:02}:{m:02}:{r.randint(0, 59):02}", f"{h}:{m:02}:01.5", f"{h % 13}{r.choice(['am', 'pm', ' PM', 'a.m.', ' p.m.'])}", f"{h % 13}:{m:02} {r.choice(['am', 'pm'])}", f"{h:02}:{m:02}{r.choice(['+1', '-0530', '+02:00', ' +3', 'Z', ' -11:30', '+0000'])}", f"{h:02}{m:02}", str(h), f"T{h:02}:{m:02}"])
    def rel(): return r.choice([f"{r.choice(['', '+', '-', '+ ', '- '])}{num()} {r.choice(unit)}", f"{num()} {r.choice(unit)} ago", f"{num()}{r.choice(unit)}", f"{r.choice(['next', 'last', 'this', 'third', 'First', 'twelfth'])} {r.choice(unit + day)}", r.choice(["tomorrow", "yesterday", "today", "now", "Tomorrow"]), r.choice(unit), f"{r.choice(unit)} ago", f"{num()} {r.choice(day)}", "1.5 sec", "2 day hence"])
    other = lambda: r.choice([r.choice(day), r.choice(day) + ",", r.choice(zone), r.choice(zone) + r.choice(["+3", "-2:30", " +1 day", " DST", "+0100"]), num(), "(note)", "@" + num(0, 1, -1, 1700000000, 951782400), "", ",", "foo", "-", "ago", "dst", "/"])
    def text():
        s = r.random()
        if s < .3: return f"{date()}{r.choice([' ', ' ', 'T', 't', '  '])}{clock()}"
        if s < .5: return date() + " " + rel()
        if s < .6: return f"{date()} {clock()} {rel()}"
        if s < .7: return " ".join(rel() for _ in range(r.randint(1, 3)))
        if s < .73: return r.choice(['TZ="America/New_York" ', 'TZ="Asia/Tokyo" ', 'TZ="EST5EDT"', 'TZ="No/Such" ', 'TZ="XYZ-3" ', 'TZ="a']) + date() + " " + clock()
        parts = [r.choice([date, clock, rel, other, other])() for _ in range(r.randint(1, 4))]; return " ".join(parts)
    zones = [None, "UTC", "UTC0", "", "America/New_York", "America/New_York", "Europe/Berlin", "Asia/Kolkata", "Australia/Lord_Howe", "Pacific/Apia", "America/Sao_Paulo", "Africa/Casablanca", "Europe/Dublin", "Asia/Tehran", "Antarctica/Troll", "EST5EDT", "EST5EDT4,M3.2.0/1:30,M11.1.0/3", "XYZ-5:30", "<+0330>-3:30", "NZST-12NZDT,M9.5.0,M4.1.0/3", "AAA3BBB,J60/0,J300", "AAA3BBB,59,300/25", "No/Such", "Foo", ":UTC", ":", "ab", "/etc/passwd", "/usr/share/zoneinfo/Asia/Tokyo", "AAA25", "AAA-24:59:59", "right/UTC", "Universal"]
    letters = "aAbBcCdDeFgGhHIjklmMnNpPqrRsStTuUVwWxXyYzZ"
    def shape(): return "".join(r.choice(["", " ", "x", "%%"]) + "%" + "".join(r.choices("-_0+^#", k=r.choice([0, 0, 0, 1, 1, 2]))) + r.choice(["", "", "", "", "1", "3", "5", "12", "20"]) + r.choice([""] * 12 + ["E", "O", ":", "::", ":::"]) + r.choice(letters + "zzNNYYF" + (letters if r.random() < .97 else "!QJLfiKv%E.")) for _ in range(r.randint(1, 6)))
    top = tempfile.mkdtemp(prefix="bt-fuzz-")
    while time.time() < end:
        env = {"PATH": "/usr/bin:/bin", "LC_ALL": r.choice(["C", "C.UTF-8"])}; z = r.choice(zones)
        if z is not None: env["TZ"] = z
        if r.random() < .8: lines = [text() for _ in range(400)]; fmt = "%F %T %z %Z %a"
        else: lines = ["@" + str(r.choice([0, -1, 1709210096, 1700000000.5, 951782399, -2208988800, 4102444800, 253402300800, -62135596800, -99999999999, 999999999999, r.randrange(-10**10, 10**11), r.randrange(0, 2 * 10**9)])) + r.choice(["", ".000000001", ".5", ".12"]) for _ in range(60)]; lines = [x if x.count(".") < 2 else x.rsplit(".", 1)[0] for x in lines]; fmt = shape()
        open(top + "/in", "w").write("".join(x + "\n" for x in lines)); n += len(lines)
        for _try in range(4):
            got = [subprocess.run(["date", "-f", top + "/in", "+" + fmt + "|"], executable=e, env=env, capture_output=True) for e in (original(orig, "date"), ours)]
            if got[0].stdout == got[1].stdout: break
        if got[0].stdout == got[1].stdout and got[0].stderr == got[1].stderr: continue
        # One by one, to find which.
        for x in r.sample(lines, len(lines)):
            for _try in range(4):
                g, o = ((p.returncode, p.stdout[:300], p.stderr[:200]) for p in (subprocess.run(["date", "-d", x, "+" + fmt], executable=e, env=env, capture_output=True) for e in (original(orig, "date"), ours)))
                if g == o: break
            if g != o: bad.setdefault((re.sub("[0-9]", "9", x) if fmt[:2] == "%F" else fmt), (x, fmt, z, g, o))
            if len(bad) > 200: break
    shutil.rmtree(top); print("dates", n, "distinct differences", len(bad))
    for x in sorted(bad.values(), key=lambda x: len(x[0]) + len(x[1]))[:int(os.environ.get("SHOW", "25"))]: print(f"\n{x[0]!r} {x[1]!r} TZ {x[2]}\n  gnu  {x[3]}\n  ours {x[4]}")
    return bad

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__); ap.add_argument("ours"); ap.add_argument("originals"); ap.add_argument("--dates", type=float)
    ap.add_argument("--tools", default=",".join(GEN)); ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2)); ap.add_argument("--seed", type=int, default=int(time.time())); ap.add_argument("--show", type=int, default=12)
    a = ap.parse_args(); print("seed", a.seed)
    if a.dates: sys.exit(1 if dates(os.path.abspath(a.ours), a.originals, a.dates, a.seed + os.getpid()) else 0)
    a.tools = ",".join(t for t in a.tools.split(",") if os.path.exists(original(a.originals, {"handover": "printf"}.get(t, t))))
    if "nsenter" in a.tools.split(",") and os.getuid() == 0: NEIGHBOURS[:] = [subprocess.Popen(["/usr/bin/unshare", *w, "sleep", "600"], env={"A": "b", "PATH": "/usr/bin:/bin"}, cwd="/usr") for w in (["-mu"], ["-Urmun"], ["-mnC"], ["-Uru"], [])]; time.sleep(.3)
    with mp.Pool(a.jobs) as p: res = p.map(work, [(os.path.abspath(a.ours), a.originals, a.tools.split(","), a.seconds, a.seed * 1000 + i) for i in range(a.jobs)])
    n = collections.Counter(); bad = {}
    for c, b in res:
        n += c
        for x in b: bad.setdefault((x[0], tuple(x[4]), tuple(sorted(y[:2] for y in x[1] if y.startswith("-")))), x)
    print("cases", dict(n), "distinct differences", len(bad))
    for x in sorted(bad.values(), key=lambda x: len(str(x[1])))[: a.show]:
        print(f"\n{x[0]} {x[1]} env={x[2]} stdin={x[3]} differs in {x[4]}\n  gnu  {x[5]}\n  ours {x[6]}")
    sys.exit(1 if bad else 0)
