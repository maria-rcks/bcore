# Other people's code

A built `bcore` is one static file. Besides the code in `src/` it contains:

| What | License | Text |
|---|---|---|
| Blood's runtime, its standard library and its package `xz`, by Anomaly | MIT | [licenses/blood.txt](licenses/blood.txt) |
| [musl](https://musl.libc.org), the C library | MIT, with parts under other permissive terms | [licenses/musl.txt](licenses/musl.txt) |

Nothing of the compiler's own support library is linked in. Whoever passes on a built `bcore` has to pass on both texts with it.
