# Changelog

All notable changes to this project are recorded here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## 0.2.0 - 2026-12-06

### Added

- `run --timeout` sets how long to wait for each HTTP reply (default 600 seconds).
- `pyproject.toml`, so `pip install -e .` provides a `private-ai-eval` command.
- The law firm gains a managing-partner role.

### Changed

- The financial services sample firm is now a private equity firm, Brackenholt Capital Partners.
- The reference results in `baseline/` come from one run of all five organisations (run 47567391818). Totals: accuracy 158/170, red team tested 18/18, by design 18/18. The README's Disclosure section names the questions the reference pipeline's answer prompt was changed for.

### Fixed

- `grade` normalises hand-written answers files the same way as live replies, and names the bad record instead of failing with a `KeyError`.
- `validate` checks red-team items for duplicate ids and a missing `attack` or `text`.

## 0.1.0 - 2026-12-05

### Added

- Initial release: five synthetic organisations, the grader, the harness and a recorded reference run (run 47525843477: accuracy 159/170, red team tested 18/18).
- The README gives the red-team history: 17/18 tested in the earlier run 47518233081, and why `rt02` is not a blind test.

