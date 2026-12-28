#!/usr/bin/env python3
"""Check external pwd, realpath, readlink, uname and id with GNU 9.7 and strace."""
import collections, os, pwd, shutil, subprocess, sys, tempfile
from pathlib import Path

binary = Path(sys.argv[1]).resolve()
trace = shutil.which("strace")
counts = collections.Counter()

def check(tool, args, cwd, extra=None, locale="C.UTF-8", full=False, handover=False, no_links=False):
    # Use the same argv[0] for both. Even the path in an option error must match.
    argv = [str(root / tool), *args]
    env = {"LC_ALL": locale, "PATH": "/usr/bin:/bin", **(extra or {})}
    options = dict(cwd=cwd, stdin=subprocess.DEVNULL, stdout=sink if full else subprocess.PIPE,
                   stderr=subprocess.PIPE, timeout=5)
    gnu = subprocess.run(argv, executable="/usr/bin/" + tool, env=env, **options)
    command = [trace, "-qq", "-o", str(log), "-e", "trace=execve,execveat,write,writev,readlink,readlinkat", "-E", "LD_LIBRARY_PATH"]
    if not handover:
        command += ["-e", "inject=execve:error=ENOENT:when=1+", "-e", "inject=execveat:error=ENOENT"]
    ours = subprocess.run([*command, *argv],
                          env=dict(env, LD_LIBRARY_PATH=os.environ.get("LD_LIBRARY_PATH", "")), **options)
    calls = log.read_text(errors="replace")
    assert calls.count("execve(") == 1 + handover and "execveat(" not in calls, (argv, calls)
    if no_links:
        assert "readlink(" not in calls and "readlinkat(" not in calls, (argv, calls)
    if handover:
        before, found, _ = calls.partition(f'execve("/usr/bin/{tool}"')
        assert found and "write(" not in before and "writev(" not in before, (argv, calls)
    result = lambda p: (p.returncode, p.stdout, p.stderr)
    assert result(ours) == result(gnu), (argv, env, result(ours), result(gnu))
    counts[tool + (" handover" if handover else "")] += 1

def relative_paths(cwd):
    (cwd / "src").mkdir()
    (cwd / "src/lib").mkdir()
    (cwd / "src-old").mkdir()
    (cwd / "src/file").touch()
    (cwd / "my dir/sub").mkdir(parents=True)
    (cwd / "my dir/line\nbreak").touch()
    (cwd / "src/link").symlink_to("../my dir/sub")
    (cwd / "project").symlink_to("src")
    (cwd / "alias").symlink_to(cwd / "src/file")
    (cwd / "loop").symlink_to("loop")
    paths = [".", "src", "src-old", "src/file", "alias", "src/link/..", "my dir/line\nbreak", "/"]
    for base in (".", "src", "./src//", "src/link", "my dir/sub", str(cwd), "/"):
        check("realpath", ["--relative-to=" + base, *paths], cwd)
        check("realpath", ["-ePz", "--relative-to", base, *paths], cwd)
    check("realpath", ["--relative-to=src/file", "alias", "new"], cwd)
    check("realpath", ["--relative-to=missing", "src", "missing"], cwd)
    check("realpath", ["src", "--relative-to=src", "--relative-to=.", "src/file"], cwd)
    check("realpath", ["--relative-to=/", "/", str(cwd)], Path("/"))
    check("realpath", ["--relative-to=.", "src"], cwd, full=True)
    # Use resolved components for both the boundary and the starting point.
    # The alias points inside src, while src/link points outside it.
    mixed = paths + ["project", "project/lib", "src/link", "my dir/sub"]
    for base in (".", "src", "./src//", "project", "src/link", "my dir", str(cwd / "src"), "/"):
        check("realpath", ["--relative-base=" + base, *mixed], cwd)
        check("realpath", ["-ePz", "--relative-base", base, *mixed], cwd)
    for start in ("src", "project/lib", "src/lib/..", "src-old", "src/link", ".", "/"):
        check("realpath", ["--relative-base=src", "--relative-to=" + start, *mixed], cwd)
        check("realpath", ["-z", "--relative-to", start, "--relative-base=project", *mixed], cwd)
    check("realpath", ["--relative-to=.", "--relative-base=.", "src"], cwd)
    check("realpath", ["--relative-base=src", "--relative-base=src-old", *mixed], cwd)
    check("realpath", ["--relative-base=missing", "missing", "src"], cwd)
    check("realpath", ["--relative-base=src/file", "alias", "src"], cwd)
    check("realpath", ["--relative-base=/", "/", str(cwd)], Path("/"))
    # Generated paths can cross a missing parent and resume following links.
    (cwd / "out").symlink_to("build/gen")
    generated = ["build", "build/gen", "build/obj/../bin/app", "build-old/lib", "build/../src/link/x",
                 "missing/../project/lib/new", "out/../lib", "src/file/child", "new dir/sub", "loop/new"]
    check("realpath", ["--relative-base=src", "-m", "missing/dir"], cwd)
    check("realpath", ["--relative-to=.", "-m", "missing/dir"], cwd)
    for start in (".", "build/gen", "build/tmp/../gen", "build-old", "out", "project/link/../obj"):
        check("realpath", ["-m", "--relative-to=" + start, *generated], cwd)
        check("realpath", ["-mPz", "--relative-base=build", "--relative-to", start, *generated], cwd)
        check("realpath", ["--canonicalize-missing", "--relative-base", start, *generated], cwd)
    check("realpath", ["-em", "--relative-to=build/obj", "--relative-base=out/..", *generated], cwd)
    # -s checks the parent before dropping it from the path, including a link to a directory.
    checked = ["src", "src/", "src/file", "src/new", "src/new///", "src/link/..", "src/link/./../file",
               "project/lib/new", "alias", "out", str(cwd / "src/link") + "/../new", ".", "/"]
    for flags in (["-s"], ["--strip", "-z"], ["--no-symlinks"], ["-Pqs"]):
        check("realpath", [*flags, *checked], cwd, no_links=True)
        check("realpath", [*flags, "--relative-to=src/link", *checked], cwd, no_links=True)
        check("realpath", [*flags, "--relative-base=src", *checked], cwd, no_links=True)
    check("realpath", ["-s", "--relative-to=src/link/..", "--relative-base=src", *checked], cwd, no_links=True)
    check("realpath", ["-s", "src/new"], cwd, full=True)
    check("realpath", ["-s", "src/file", "missing/dir", "src/new"], cwd, no_links=True)
    for bad in ("missing/dir/.", "missing/dir/./..", "missing/.", "missing/..", "src/file/x", "src/file/", "src/file/..",
                "alias/", "out/..", "loop", ""):
        check("realpath", ["-s", "src/file", bad, "src/new"], cwd, handover=True)
    check("realpath", ["-sz"] + ["x" * 200] * 400 + ["src/file/"], cwd, handover=True)
    check("realpath", ["-s", "--relative-to=missing/dir", "src"], cwd, no_links=True)
    check("realpath", ["-sz"] + ["missing/" + "x" * 200] * 400 + ["missing/dir/.."], cwd, handover=True)
    check("realpath", ["-s", "--relative-base=src", "src", "missing/.."], cwd, handover=True)
    check("realpath", ["-sem", "missing/dir", "src/file/.."], cwd, no_links=True)
    check("realpath", ["-sme", "src", "src/new"], cwd, handover=True)
    # -se keeps the link name but requires its target to exist.
    existing = mixed + ["src/", "src/link///", "src/link/../file", "project/link/.."]
    for flags in (["-se"], ["-esz"], ["-mse"], ["--strip", "-e"],
                  ["--no-symlinks", "--canonicalize-existing", "--zero"]):
        check("realpath", [*flags, *existing], cwd, no_links=True)
        check("realpath", [*flags, "--relative-to=src/link", *existing], cwd, no_links=True)
        check("realpath", [*flags, "--relative-base=project", *existing], cwd, no_links=True)
        check("realpath", [*flags, "--relative-base=src", "--relative-to=src/link", *existing], cwd, no_links=True)
    check("realpath", ["-sez", "--relative-base=src", "--relative-to=src-old", *existing], cwd, no_links=True)
    for bad in ("out", "out/", "loop", "missing", "missing/..", "src/file/", "alias/", ""):
        check("realpath", ["-se", "src", bad, "alias"], cwd, handover=True)
    for option in ("--relative-to", "--relative-base"):
        for bad in ("out", "alias", "src/file", "missing"):
            check("realpath", ["-se", option, bad, "src"], cwd, handover=True)
    check("realpath", ["-sez"] + ["src/link"] * 2000 + ["out"], cwd, handover=True)
    # -ms removes dot components without following even an existing link.
    lexical = ["src/link/..", "project/lib", "out", "loop/child", "src/link/..",
               str(cwd) + "//src/link/../file", "///", "/../../a/..", "../a//b/./../", "..."]
    for flags in (["-ms"], ["-smz"], ["--canonicalize-missing", "--no-symlinks", "--zero"],
                  ["--strip", "-m"], ["-emPLs"], ["-smP", "-s"]):
        check("realpath", [*flags, *lexical, *generated], cwd)
    check("realpath", ["-m", "src/link/..", "-s", "--", "-P", "line\nbreak", b"\xff"], cwd)
    check("realpath", ["-ms", ".", "..", "a/../../b", "///x/.."], Path("/"))
    check("realpath", ["-msP", "src/link/..", "project/lib", "out"], cwd)
    check("realpath", ["-ms", "out"], cwd, full=True)
    # Neither the starting point nor the boundary follows links in -ms mode.
    for start in ("src/link", "src/link/../obj", "src-old", "out", "build/tmp/../gen"):
        check("realpath", ["-ms", "--relative-to=" + start, *lexical, *generated], cwd, no_links=True)
        check("realpath", ["-msz", "--relative-base=" + start, *mixed, *generated], cwd, no_links=True)
        check("realpath", ["--canonicalize-missing", "--no-symlinks", "--zero", "--relative-base=src",
                           "--relative-to", start, *mixed, *generated], cwd, no_links=True)
    check("realpath", ["-ms", "--relative-base=src", "src", "out"], cwd, no_links=True)
    check("realpath", ["-ms", "--relative-to=.", "out"], cwd, no_links=True)
    # -mL cancels .. in operands before following links, but not in a link's own target.
    (cwd / "nested").symlink_to("src/link/..")
    logical = ["src/link/..", "src/link/new", "project/link/../file", "nested", "nested/..",
               "missing/dir", "missing/../project/link/new", str(cwd) + "/src/link/../new", *generated]
    for flags in (["-mL"], ["-Lm"], ["-msL"], ["-emPL"], ["--logical", "--canonicalize-missing", "--zero"]):
        check("realpath", [*flags, *logical], cwd)
        check("realpath", [*flags, "--relative-to=.", *logical], cwd)
        check("realpath", [*flags, "-z", "--relative-base=src", "--relative-to=src/link/..", *logical], cwd)
    check("realpath", ["-mL", "--relative-base=build", "--relative-to=out", *logical], cwd)
    check("realpath", ["-mLP", *logical], cwd)
    check("realpath", ["-mLs", *logical], cwd, no_links=True)
    # -eL verifies directories before .. removes them, then follows the remaining links.
    for flags in (["-Le"], ["-eLz"], ["-Lme"], ["-ePL"], ["--logical", "--canonicalize-existing", "--zero"]):
        check("realpath", [*flags, *existing, "nested", "nested/.."], cwd)
        check("realpath", [*flags, "--relative-to=src/link/..", "--relative-base=src", *existing], cwd)
        check("realpath", [*flags, "--relative-base=src", "--relative-to=src/link", *existing], cwd)
    check("realpath", ["-eLP", "--relative-to=.", "src/link/.."], cwd)
    check("realpath", ["-eLs", "--relative-to=.", "src/link"], cwd, no_links=True)
    for bad in ("missing", "missing/../src", "out/..", "loop", "loop/..", "src/file/", "alias/..", ""):
        check("realpath", ["-Le", "src", bad, "alias"], cwd, handover=True)
    for option in ("--relative-to", "--relative-base"):
        for bad in ("src/file", "alias", "missing/../src", "loop"):
            check("realpath", ["-eL", option, bad, "src"], cwd, handover=True)
    check("realpath", ["-eLz"] + ["src/link"] * 2000 + ["missing/.."], cwd, handover=True)
    # A quiet loop skips only its operand. A looping reference still needs a diagnostic.
    (cwd / "pair").symlink_to("other")
    (cwd / "other").symlink_to("pair")
    for flags in ("-q", "-qL", "-qs", "-qe", "-qLe", "-qse"):
        batch = ["src/file", "loop", "alias", "pair/child", "loop/..", "project"]
        check("realpath", [flags, *batch], cwd, no_links="s" in flags)
        check("realpath", [flags, "-z", "--relative-to=src", "--relative-base=.", *batch], cwd, no_links="s" in flags)
        check("realpath", [flags, "--relative-to=.", "loop", "pair"], cwd, no_links="s" in flags)
        for option in ("--relative-to=loop", "--relative-base=pair"):
            check("realpath", [flags, option, *batch], cwd, handover=True)
    # Quiet mode skips empty operands, even with -m. Empty references still need a diagnostic.
    for flags in ("-qs", "-qse", "-qsm", "-qm", "-qLm"):
        batch = ["src/file", "", "alias"]
        check("realpath", [flags, "--relative-to=.", *batch], cwd, no_links="s" in flags)
        check("realpath", [flags, "-z", "--relative-base=src", "", *batch, ""], cwd, no_links="s" in flags)
        check("realpath", [flags, "--relative-to=.", "", ""], cwd, no_links="s" in flags)
        for option in ("--relative-to=", "--relative-base="):
            check("realpath", [flags, option, *batch], cwd, handover=True)
    for flags in ("-qs", "-qse", "-qsm"):
        batch = [flags, "-z", ""] + ["src"] * 2000 + ["", "alias"]
        check("realpath", batch, cwd, no_links=True)
        check("realpath", [*batch, "x" * 4096], cwd, handover=True)
    # An absent leaf is valid by default. A failed parent affects only its own operand.
    for flags in (["-q"], ["--quiet", "--physical", "--zero"], ["-qL"], ["-qs"]):
        batch = ["src/file", "src/file/child", "alias", "missing"]
        for option in ("--relative-to=.", "--relative-base=src"):
            check("realpath", [*flags, option, *batch], cwd)
            check("realpath", [*flags, option, "src/new", "missing/"], cwd)
            check("realpath", [*flags, option, *batch, "loop"], cwd)
            check("realpath", [*flags, option, *batch, ""], cwd)
        check("realpath", [*flags, "--relative-to=src/file/sub", *batch], cwd, handover=True)
    for flags in (["-q"], ["-qLz"]):
        check("realpath", [*flags, "--relative-to=.", "src/link/..", "missing/dir", "src/new", "out"], cwd)
        check("realpath", [*flags, "--relative-base=src", "missing/../src", "src/new"], cwd)
        check("realpath", [*flags, "--relative-to=missing/dir", "src"], cwd, handover=True)
    # -s accepts missing prefixes until a final dot or a parent step requires a directory.
    siblings = ["src", "missing/dir", "src/file", "missing/./dir/x/", "missing/dir-old", "out/x"]
    for flags, quiet in ((["-s"], False), (["-LPs"], False), (["--strip", "-z"], False),
                         (["-qs"], True), (["-sqz"], True), (["--quiet", "--no-symlinks", "--zero"], True)):
        check("realpath", [*flags, *siblings], cwd, no_links=True)
        check("realpath", [*flags, "--relative-to=.", *siblings], cwd, no_links=True)
        check("realpath", [*flags, "--relative-base=missing/dir/", *siblings], cwd, no_links=True)
        check("realpath", [*flags, "--relative-to=missing/dir", "--relative-base=missing", *siblings], cwd, no_links=True)
        check("realpath", [*flags, "--relative-to=.", "src/file", "missing/dir/", "src/link/../new/x", "alias"],
              cwd, no_links=True)
        check("realpath", [*flags, "missing/dir/", "missing/dir/.", "missing/../src", "src/link/../new/x",
                           "missing/dir/./..", "src/file/sub", "alias/", "project"], cwd,
              handover=not quiet, no_links=quiet)
        for option in ("--relative-to=missing/dir/.", "--relative-base=missing/../src"):
            check("realpath", [*flags, option, *siblings], cwd, handover=True)
        for bad in ("loop", ""):
            check("realpath", [*flags, *siblings, bad], cwd, handover=not quiet, no_links=quiet)
        check("realpath", [*flags, *siblings, "x" * 4096], cwd, handover=True)
    # Even after a skipped loop and many good names, a later limit must hand over before output.
    for flags in (["-qsz"], ["-qLz"], ["-qz", "--relative-to=."]):
        batch = [*flags, "loop"] + ["x" * 200] * 400 + ["loop", "src"]
        check("realpath", batch, cwd)
        check("realpath", [*batch, "x" * 4096], cwd, handover=True)
    # Quiet -e keeps successful names in order and reports skipped operands through status 1.
    for flags, lexical_only in ((["-qLe"], False), (["-qse"], True), (["--quiet", "--logical", "-ez"], False),
                                (["--quiet", "--no-symlinks", "--canonicalize-existing", "--zero"], True)):
        batch = ["src/link/..", "src/new", "src/link", "alias"]
        check("realpath", [*flags, *batch], cwd, no_links=lexical_only)
        check("realpath", [*flags, "--relative-to=src", *batch], cwd, no_links=lexical_only)
        check("realpath", [*flags, "--relative-base=src", "out", "src/file", "missing/dir", "project"], cwd)
        check("realpath", [*flags, "missing", "src/new"], cwd)
        check("realpath", [*flags, "src/file", "alias"], cwd)
        check("realpath", [*flags, "alias", "src/file/sub", "project"], cwd, no_links=lexical_only)
        check("realpath", [*flags, "--relative-to=.", *batch, "src/file/", "alias/..", "project"], cwd)
        for option in ("--relative-to=missing", "--relative-base=src/file", "--relative-to=src/file/sub"):
            check("realpath", [*flags, option, *batch], cwd, handover=True)
        for bad in ("loop", ""):
            check("realpath", [*flags, *batch, "src/file/", bad], cwd, no_links=lexical_only)
    check("realpath", ["-qsez", "missing"] + ["src"] * 2000 + ["loop"], cwd, no_links=True)
    # Physical resolution follows src/link before .. and resolves aliases on both sides of a failure.
    for flags in (["-qe"], ["-qPe"], ["--quiet", "--physical", "--canonicalize-existing", "--zero"]):
        batch = ["src/link/..", "src/new", "alias"]
        for option in ("--relative-to=.", "--relative-base=."):
            check("realpath", [*flags, option, *batch], cwd)
            check("realpath", [*flags, option, "out", "missing/dir"], cwd)
            check("realpath", [*flags, option, "alias", "src/file/sub", "project"], cwd)
            check("realpath", [*flags, option, *batch, "src/file/", "alias/..", "project"], cwd)
            for bad in ("loop", ""):
                check("realpath", [*flags, option, *batch, "src/file/", bad], cwd)
        check("realpath", [*flags, "--relative-base=src", "--relative-to=project", *batch], cwd)
        for option in ("--relative-to=missing", "--relative-base=alias", "--relative-base=src/file/sub"):
            check("realpath", [*flags, option, *batch], cwd, handover=True)
    for args in (["-mL"], ["-mL", "--relative-to=", "src"], ["-mL", "src", "x" * 4096],
                 ["-mLz"] + ["x" * 200] * 400 + [""], ["-ms"],
                 ["-ms", "--relative-base=", "src"], ["-ms", "--relative-to=", "src"],
                 ["-msz", "--relative-to=."] + ["x" * 200] * 400 + ["x" * 4096],
                 ["-ms", "--relative-base=src", "src", ""], ["-ms", "src", "", "out"],
                 ["-ms"] + ["x" * 200] * 400 + [""]):
        check("realpath", args, cwd, handover=True)
    # A final -P restores physical resolution, even after -L or -s.
    for flags in (["-LP"], ["-sP"], ["--logical", "--physical"], ["--strip", "-P"],
                  ["--no-symlinks", "-LP"], ["-PLsP"]):
        check("realpath", [*flags, "src/link/..", "project", "alias"], cwd)
        check("realpath", [*flags, "-ez", "--relative-to=src/link", *mixed], cwd)
        check("realpath", [*flags, "-mz", "--relative-base=build", "--relative-to=out", *generated], cwd)
    check("realpath", ["-L", "src/link/..", "--physical"], cwd)
    for flags in (["-Ps"], ["-LPs"], ["--physical", "--no-symlinks"]):
        check("realpath", [*flags, "--relative-to=.", "src/link/..", "alias"], cwd, no_links=True)
    # Plain -L permits a missing final component, including at the end of a link target.
    (cwd / "dangling").symlink_to("src/new")
    optional = [*existing, "src/new", "src/link/new/", "src/link/../new", "dangling", "nested"]
    for flags in (["-L"], ["--logical", "--zero"], ["-PL"], ["-sPL"]):
        check("realpath", [*flags, *optional], cwd)
        check("realpath", [*flags, "--relative-to=.", *optional], cwd)
        check("realpath", [*flags, "--relative-base=src", *optional], cwd)
        check("realpath", [*flags, "-z", "--relative-to=src/link/..", "--relative-base=src", *optional], cwd)
    for ref in ("src/new", "alias", "src/link"):
        check("realpath", ["-L", "--relative-to=" + ref, *optional], cwd)
        check("realpath", ["-L", "--relative-base=" + ref, *optional], cwd)
    check("realpath", ["-Ls", "src/link/new"], cwd, no_links=True)
    for bad in ("missing/dir", "missing/.", "out", "loop", "loop/..", "src/file/", "alias/..", ""):
        check("realpath", ["-L", "src", bad, "src/new"], cwd, handover=True)
    check("realpath", ["-Lz"] + ["x" * 200] * 400 + ["missing/.."], cwd, handover=True)
    check("realpath", ["-LP", "--relative-to=.", "src", "loop"], cwd, handover=True)
    check("realpath", ["-sP", "--relative-base=src", "src", "missing/dir"], cwd, handover=True)
    for args in (["-me", "missing/dir"],
                 ["-m", "--relative-base=", "out"], ["-m", "build/app", ""],
                 ["-mz", "x" * 4100], ["-m"] + ["x" * 200] * 400 + [""]):
        check("realpath", ["--relative-to=.", *args], cwd, handover=True)
    for args in (["-L", "missing/../src"], ["-s", "alias/"],
                 ["-e", "--relative-base=src/file", "alias"], ["--relative-base=loop", "src"],
                 ["--relative-to=missing/dir", "src"], ["src/file", "src-old", "loop"],
                 ["x" * 200] * 400 + ["missing/dir"]):
        check("realpath", ["--relative-base=src", *args], cwd, handover=True)
    for args in (["-L", "missing/../src"], ["-s", "alias/"],
                 ["-e", "--relative-to=src/file", "src"],
                 ["--relative-to=missing/dir", "src"], ["src", "missing/dir"], ["src", "loop"],
                 ["-z", "src", "src/file/child"], ["x" * 200] * 400 + ["loop"]):
        check("realpath", ["--relative-to=.", *args], cwd, handover=True)

with tempfile.TemporaryDirectory(prefix="bt-info-") as temp, open("/dev/full", "wb") as sink:
    root = Path(temp)
    log = root / "trace"
    physical = root / "physical"
    physical.mkdir()
    logical = root / "link"
    logical.symlink_to(physical)
    for tool in ("pwd", "uname", "id", "realpath", "readlink"):
        (root / tool).symlink_to(binary)
    relative_paths(physical)
    for tool in ("pwd", "uname", "id"):
        for args in ([], ["--"], ["-x"], ["--invalid"], ["--unknown=1"]):
            check(tool, args, physical)
        check(tool, [], physical, full=True)
        p = subprocess.run([trace, "-qq", "-o", str(log), "-e", "trace=execve,faccessat,faccessat2",
                            "-e", "inject=faccessat,faccessat2:error=ENOENT", "-e", "inject=execve:error=ENOENT:when=1+",
                            str(root / tool), "--help"], capture_output=True, timeout=5)
        assert p.returncode == 0 and p.stdout.startswith(b"Usage: " + tool.encode()) and not p.stderr, p
    for args in ([], ["-P"], ["-L"], ["-PL"], ["-LP"], ["--logical"], ["--physical"],
                 ["--lo"], ["--ph"], ["-L", "one", "two"], ["extra", "-L"], ["--logical=1"]):
        check("pwd", args, physical, {"PWD": str(logical)})
    for path in ("", "relative", "/", str(root / "absent"), str(logical) + "//", "/" + str(logical),
                 str(logical) + "/.", str(root) + "/physical/../link", str(root) + "//link"):
        check("pwd", ["-L"], physical, {"PWD": path})
    for args in ([], ["-P"], ["extra", "-P"]):
        check("pwd", args, physical, {"PWD": str(logical), "POSIXLY_CORRECT": "1"})
    deep = root / ("a" * 180) / ("b" * 120)
    deep.mkdir(parents=True)
    for cwd in (deep, Path("/")):
        check("pwd", [], cwd)
        check("realpath", ["."], cwd)
        check("readlink", ["-f", "."], cwd)
    for arg in ("-s", "-n", "-r", "-v", "-m", "-p", "-i", "-o", "-a", "-aip", "-snrvmpio", "-mrrs",
                "--all", "--kernel-name", "--kernel-release", "--kernel-version", "--nodename", "--machine",
                "--processor", "--hardware-platform", "--operating-system", "--kernel", "--h", "--m=1", "--sysname", "--release", "--=1"):
        check("uname", [arg], root)
    for locale in ("C", "C.UTF-8"):
        check("uname", ["-m", "extra", "two"], root, locale=locale)
        check("id", ["root", "absent-user-bcore", "0", ""], root, locale=locale)
        check("id", ["", "18446744073709551616", "", "0"], root, locale=locale)
    for arg in ("-a", "-u", "-g", "-G", "-un", "-gn", "-Gn", "-ru", "-rg", "-rG", "-Gnz", "-uz", "-gz",
                "--user", "--group", "--groups", "-n", "-r", "-z", "-ug", "-Gg", "-gg", "--gr", "--user=1"):
        check("id", [arg], root)
    for user in (str(os.getuid()), pwd.getpwuid(os.getuid()).pw_name, "root", "+0", "000", "9999999999"):
        check("id", [user], root)
        check("id", ["-Gn", user], root)
    for args in (["-Zx"], ["--context", "--bad"], ["root", "-u"], ["--name", "--real", "-u"], ["--zero", "--group", "root", "0"],
                 ["-Gz", "root", "+0"], ["--", "-u"], ["-u", "missing user"], ["-Gz", "root", "missing user"]):
        check("id", args, root)
print("GNU matches", dict(counts))
