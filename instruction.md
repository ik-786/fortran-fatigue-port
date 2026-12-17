# Port a legacy Fortran fatigue program to Python

`/app/legacy/fatlif.f` is FATLIF 3.4, a Fortran 77 program from the early 1990s that estimates the
fatigue life of welded and machined steel details from measured stress histories (rainflow counting,
mean stress correction, a bilinear S-N curve and Miner's rule). Its user instructions are in
`/app/legacy/FATLIF.DOC`. Its reports have been used in design submissions, so they are the reference:
a replacement must print the same reports.

There is no Fortran compiler on this machine. Write a Python port, `/app/fatlif.py`, that reads an
input deck on standard input and writes the report on standard output:

```
python /app/fatlif.py < deck.dat > report.txt
```

For every valid input deck, the report must be identical, character for character, to the one the
Fortran program prints (compiled with gfortran, no optimisation, on x86-64). Reproduce what the
program does, including anything you think is a bug.

`/app/examples` holds two input decks with the reports the Fortran program printed for them. Your port
will be run on other decks that you have not seen, written in the same card format, with up to 4000
points per load case and several load cases. Each run must finish within 120 seconds.

Use only Python 3.11, its standard library and numpy. During grading the port runs with subprocesses,
`ctypes` and the network disabled, and any compiled module it imports must come from the standard
library or numpy.
