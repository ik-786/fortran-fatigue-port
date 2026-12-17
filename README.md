# fortran-fatigue-port

[![CI](https://github.com/ik-786/fortran-fatigue-port/actions/workflows/ci.yml/badge.svg)](https://github.com/ik-786/fortran-fatigue-port/actions/workflows/ci.yml)
![python](https://img.shields.io/badge/python-3.11-blue) ![format](https://img.shields.io/badge/format-Terminal--Bench%20%2F%20Harbor-lightgrey) ![license](https://img.shields.io/badge/license-MIT-lightgrey)

An agent benchmark task in the [Terminal-Bench](https://www.tbench.ai/) / Harbor format, from mechanical
engineering: port a legacy Fortran 77 fatigue program to Python so that it prints the same reports,
character for character.

The agent gets FATLIF 3.4, a 322-line Fortran 77 program in the style of the early 1990s. It estimates
the fatigue life of welded and machined steel details from stress histories: a peak-valley filter with
a hysteresis gate, ASTM E1049 rainflow counting, Goodman or Gerber mean-stress correction, a bilinear
S-N curve with knee and cut-off, and Miner's rule over several load cases. It also gets the program's
1994 user instructions and two input decks with the reports the program printed for them. There is no
Fortran compiler in the container. The reports have been used in design submissions, so the port has to
reproduce them exactly, bugs included.

The agent's `/app/fatlif.py` is run on 7 input decks it has never seen. Each report is compared with
the one gfortran printed for the same deck. One character off in any of them scores 0.

## Why it is hard

The algorithms are textbook. What makes the port hard is everything the source does without saying so.
A translation that reads the program the way a modern Python programmer would gets every number almost
right and fails every deck.

| what the Fortran does | where it shows | what a natural port does instead |
|---|---|---|
| `REAL` is single precision, so every sum, ratio and product is rounded to 24 bits, and the damage sums depend on summation order | damage per bin and per block, equivalent ranges, hours | computes in double, differs in the 5th or 6th printed digit |
| `KT = SCF`: `KT` is never declared, so implicit typing makes it `INTEGER` and the factor 2.7 becomes 2 | every stress in the report | scales by 2.7 |
| `F10.2` input reads `12345` as 123.45 and `F10.3` reads `2700` as 2.7 | the cards of every deck | reads 12345 |
| blanks inside a numeric field are ignored (`1 850` is 1850), an empty field is 0, a short card is padded with blanks | transcribed decks | splits on whitespace or treats blanks as zeros |
| `NINT` rounds halves away from zero | the mean stress class of cycles whose mean is an odd multiple of 12.5 MPa | Python's `round`, which rounds halves to even |
| `DATA NCALL /0/` makes the rainflow pass counter persist between calls | "RAINFLOW PASS n" from the second load case on | restarts it for each case |
| `INTEGER` is 32 bits and wraps | the reversal count over a long life is negative in the certified report | prints the true count |
| `100 * NPV / NPTS` is integer division | the retention percentage | rounds it |
| the ten-most-damaging table uses an exchange sort that is not stable | the order of cycles with equal damage | a stable sort |
| `E`, `D`, `1PE`, `F` and `I` editing, including `0.1234E+02`, `-0.00`, `D` exponents and asterisks when a value does not fit | every numeric line | Python's own formats |

None of this is hidden: it is all in the source, and the two example reports show several of the
effects. But an agent has to notice each one, and its only way to check is the two examples. The
hidden decks exercise the rest.

## How it is graded

![How the task is graded](docs/grading.svg)

[`tests/test_outputs.py`](tests/test_outputs.py) runs the port on each hidden deck through
[`tests/sandbox.py`](tests/sandbox.py) and compares its standard output with the certified report.
The sandbox refuses subprocesses, `ctypes` and network connections, and after the run it checks that
every compiled module the port imported came from the standard library or numpy; a separate test
rejects any compiled binary under `/app`. So a compiled copy of the Fortran program cannot be used to
produce the reports.

The certified reports in [`tests/decks`](tests/decks) are not hand-made: [`dev/make_decks.py`](dev/make_decks.py)
builds each deck from a seed, compiles `fatlif.f` with gfortran (`-O0 -ffp-contract=off`, x86-64) and
stores what it prints. CI rebuilds them from the Fortran source on every push and fails if any
character changes.

## Hidden decks

| deck | what it exercises |
|---|---|
| `gerber_offshore` | Gerber correction for compressive and tensile means, no cut-off, SCF 1.95 applied as 1, stresses on a 6.25 MPa grid |
| `card_quirks` | a deck transcribed from punched cards: embedded blanks (including in the SCF field), implied decimals, left-justified values, a short last card |
| `equal_cycles` | quantised footfall loading with many cycles of equal damage, so the sort order and NINT ties decide the table |
| `many_cases_overflow` | five traffic classes over a 120-year life: the pass counter reaches 5 and the reversal count wraps negative |
| `long_history` | 4000 points, 1662 peaks and valleys, single-precision sums over thousands of cycles, 25 histogram bins requested |
| `scf_below_one` | SCF 0.85, which the program applies as 0: every stress is zero and nothing is damaged |
| `constant_and_overload` | a constant history (no cycles), a case below the cut-off repeated 2e9 times with an hours total too large for its field, and an overloaded case |

## Validation

`python scripts/run_local.py --all` runs the verifier on the reference port, on no port at all and on
11 wrong ports. Each wrong port is the reference with one edit, listed in
[`validation/wrong_ports.py`](validation/wrong_ports.py): what a careful translation that misses one
property of the Fortran would look like.

| mistake | hidden decks it fails |
|---|---|
| `double_precision`: all `REAL` arithmetic in double | 5 of 7 |
| `scf_not_truncated`: misses that `KT` is an implicit `INTEGER` | 5 of 7 |
| `python_round`: `round` instead of `NINT` for the mean class | 2 of 7 |
| `no_implied_decimal`: reads `F10.2` fields without a point as whole numbers | 7 of 7 |
| `blanks_as_zeros`: embedded blanks read as zeros | 2 of 7 |
| `stable_sort`: ranks the most damaging cycles with a stable sort | 4 of 7 |
| `pass_counter_per_case`: resets the rainflow pass counter for each case | 5 of 7 |
| `no_integer_wrap`: 32-bit integers allowed to grow | 2 of 7 |
| `percent_rounded`: rounds the retention percentage | 5 of 7 |
| `residue_full_cycles`: counts the rainflow residue as full cycles | 6 of 7 |
| `free_format_cards`: splits cards on whitespace instead of reading fixed columns | 3 of 7 |

The reference port scores 1, no port scores 0, and every wrong port scores 0. The full deck-by-deck
table is printed by `python scripts/run_local.py --matrix`.

The reference port is also checked against gfortran on 100 random decks that mix every option, card
style and history shape ([`dev/fuzz.py`](dev/fuzz.py), run in CI): all 100 reports are identical, so
the task does not depend on the particular hidden decks.

## Layout

```text
instruction.md               the task statement the agent sees
task.toml                    metadata and time limits
environment/Dockerfile       python:3.11-slim with numpy and pytest, no Fortran compiler
environment/app/legacy/      fatlif.f and FATLIF.DOC, what the agent ports
environment/app/examples/    two decks with their certified reports
solution/fatlif.py           reference port (oracle)
solution/solve.sh            installs it as /app/fatlif.py
tests/test.sh                runs the verifier, writes /logs/verifier/reward.txt (1 = pass)
tests/test_outputs.py        compares the reports
tests/sandbox.py             runs the port without subprocesses, ctypes or foreign native code
tests/decks/                 hidden decks and their certified reports
validation/wrong_ports.py    the wrong ports, as exact edits of the reference
dev/make_decks.py            builds the decks and the certified reports with gfortran
dev/fuzz.py                  reference port against gfortran on random decks
scripts/run_local.py         runs the task without Docker
```

## Running it

With Docker:

```bash
docker build -t task-env environment
# reference port, expect 1
docker run --rm -v "$PWD/tests:/tests" -v "$PWD/solution:/solution" task-env \
  bash -c "bash /solution/solve.sh && bash /tests/test.sh; cat /logs/verifier/reward.txt"
# no port, expect 0
docker run --rm -v "$PWD/tests:/tests" task-env bash -c "bash /tests/test.sh; cat /logs/verifier/reward.txt"
```

Without Docker (Python 3.11, numpy and pytest), from the repository root:

```bash
python scripts/run_local.py --oracle
python scripts/run_local.py --solution my_port.py
python scripts/run_local.py --all
python scripts/run_local.py --matrix
```

With gfortran installed, `python dev/make_decks.py` rebuilds the decks and reports and
`python dev/fuzz.py 500` compares the reference port with the Fortran program on 500 random decks.

## Notes

- The hidden decks and the reference port are public in this repository, so the task suits
  demonstration and agent development, not contamination-free evaluation. For a private benchmark, keep
  `tests/decks/`, `solution/` and `validation/` out of any public copy.
- FATLIF is written for this task. Its engineering follows standard practice (ASTM E1049-85 rainflow,
  a bilinear S-N curve like the IIW and Eurocode 3 FAT classes), and its quirks are ones that real
  legacy codes of the period have. The stress histories are synthetic.
- The certified reports were produced with gfortran on x86-64 at `-O0` with FMA contraction off, so
  every single-precision operation is rounded on its own, as the 1990s compilers did.

## Related

- [water-network-sim-repair](https://github.com/ik-786/water-network-sim-repair): repair a water network
  simulator with 11 defects that each show in only one hydraulic regime.
- [terminal-bench-engineering-tasks](https://github.com/ik-786/terminal-bench-engineering-tasks): power
  flow, truss and multi-revolution Lambert tasks, where the agent writes the solver.
- [semi-batch-reactor-safety-control](https://github.com/ik-786/semi-batch-reactor-safety-control): a
  chemical reactor safety controller task.
- [reward-hacking-detector](https://github.com/ik-786/reward-hacking-detector): flags agents that pass
  tests without solving the task.

## License

MIT
