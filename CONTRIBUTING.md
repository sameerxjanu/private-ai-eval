# Contributing

Thank you for helping.

- **Bugs**: open an issue with the command you ran, what you expected and what happened.
- **New organisations or questions**: send a pull request with the data folder. Run `python3 -m private_ai_eval validate` first. All content must be synthetic: no real people, firms, clients, case numbers, addresses or phone numbers.
- **Grader changes**: a change to `grade.py` changes every published score, so explain why in the pull request and add a test in `tests/`.
- **Code**: standard library only, Python 3.10 or later. Run `ruff check .` and `python3 -m unittest discover -s tests` before sending.
- **Security issues**: do not open a public issue. See `SECURITY.md`.

By sending a contribution you agree it is licensed under Apache-2.0, as set out in section 5 of the `LICENSE`.
