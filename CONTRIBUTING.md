# Contributing

## Development setup

```bash
python -m venv .venv
```

Activate the environment and install:

```bash
python -m pip install -e ".[full]"
```

Before committing:

```bash
pytest
ruff check src tests
```

## Architecture rules

- Do not import PySide6 or PyVista from `core`, `physics`, `propagation`, or `services`.
- Propagation backends consume `MissionDefinition` and return `TrajectorySolution`.
- Do not construct trajectory graphics independently of the returned numerical states.
- Add a test for every physics correction or file-format change.
- Long-running operations must support cooperative cancellation.
- Every Qt worker thread must have a descriptive object name and a deterministic shutdown path.

## Branches and commits

Use a short feature branch name, for example:

```text
feature/lambert-targeting
fix/thread-shutdown
```

Prefer focused commits that leave the test suite passing.
