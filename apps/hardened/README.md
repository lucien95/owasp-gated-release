# Expense Claims API — HARDENED

The same API as [`../vulnerable`](../vulnerable), with every planted flaw fixed. Chapter 5 of the course explains each fix: [`docs/learn/ch-05-fix-it.md`](../../docs/learn/ch-05-fix-it.md).

`tests/test_attacks.py` replays each Chapter 1 attack as a test. Run against this app, every attack must fail; run against the vulnerable app, every attack succeeds.

Needs `JWT_SECRET` (at least 32 bytes) and `DATABASE_URL` in the environment.
