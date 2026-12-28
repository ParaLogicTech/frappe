# Agent instructions

This repository is **ParaLogic's fork of the Frappe Framework**, based on upstream Frappe v16. It is not stock
Frappe.

## Read FORK.md first

[FORK.md](FORK.md) lists every difference from upstream: changed upstream behaviour, different defaults, changed
function signatures, fork-only features and backports. Upstream documentation, Stack Overflow answers and your own
knowledge of Frappe describe stock Frappe. Where FORK.md says otherwise, FORK.md is right for this repository.
When FORK.md doesn't cover something, read the code in this repository rather than assuming upstream behaviour.

## Rules for changes

- **Branch** from `version-16` and target `version-16` in pull requests. Changes that also apply to v15 go to
  `version-15` first; version-16 gets them with the next merge of version-15.
- **Backports** from newer upstream branches stay as close to upstream as possible: no added comments, renames or
  style fixes, so later upstream merges don't conflict. Differ only to fix a bug in upstream's code or to fit v16,
  and list each difference in FORK.md. Diff against the upstream file to confirm.
- **Fork code** follows frappe's style: tabs, double quotes, ruff format and prettier, line length 110.
- **Tests**: the test suite is maintained and CI must pass. Add or update tests for every change, and run the
  affected ones with `bench --site <test-site> run-tests --module <dotted.module>` on a site with only frappe
  installed and `developer_mode` off, as in CI. For a CI-like slice of the whole suite:
  `bench --site <test-site> run-parallel-tests --app frappe --build-number N --total-builds M`. Leftover data on a
  reused local site can cause failures that CI's fresh sites don't have: CI is the reference.
- **FORK.md**: a change that adds a fork feature, changes upstream behaviour or backports upstream code updates
  FORK.md in the same pull request.
- **Commit messages** follow Conventional Commits (`fix: …`, `feat: …`, `docs: …`), one subject line.
- **No customer details**: don't name clients or quote client data in code, comments, commits or pull requests.
  Describe cases generically.
- **Version**: don't edit `__version__` by hand. Releases go through the Prepare Release workflow.

## Type hints on whitelisted methods

New or changed whitelisted methods get type hints. frappe validates them with pydantic on every request
(`frappe/utils/typing_validations.py`; how the fork differs from upstream is in [FORK.md](FORK.md)), so they must
match what callers actually send:

- JS `frappe.call` sends `null`/`undefined` as `""`, not as a missing argument. The fork passes that `""` as `None`
  when the hint takes `None` but not `str`, so add `None` to the hint of any value JS may leave unset:
  `float | None`, `bool | None`, `str | None` (a `str` hint keeps the `""`). `frm.call` doc methods and JSON clients
  send `null` as `None` and leave unset keys out. Objects and arrays arrive as JSON strings, so hint them
  `str | dict` / `str | list`.
- A default is used only when the argument is missing; it doesn't make `""` or `None` acceptable. Hint
  `bool | None = True`, not `bool = True`, when callers may send an empty or `null` value.
- `bool` accepts `0`/`1`/`"0"`/`"1"`/`"true"`/`"false"`, so use it for flags. `int` rejects `"true"`/`"false"`, so
  use it only when every caller sends numbers. `str` rejects `None` and numbers.
- A dict or list argument reaches the method as the caller's own object unless validation converted something in
  it, so a `frappe._dict` keeps attribute access and changes the method makes reach the caller. Hint it `dict` /
  `list`; no need for `frappe._dict` in the hint.
- `Document` hints only work for Python callers. Quoted hints and files with `from __future__ import annotations`
  are not validated at all.
- Check the callers in other apps too: they call frappe methods from Python with dicts and bools.

Existing methods without hints are a known backlog: don't add hints to them unless the change is about them.
