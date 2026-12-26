# `street_runner` Package

This folder is the installable Python package. Each module has a subpackage under `modules/`, with an implementation file and a folder-specific README.

## Files

- `__init__.py`: marks `street_runner` as a Python package and exposes its version.
- `modules/`: CLI and domain packages. See [modules/README.md](modules/README.md) for the architecture and the individual subfolder READMEs for details.

Run the CLI from the repository root with `python -m street_runner.modules.cli <command>`, or install the project to use the `street-runner` command. The registered command is configured in the root `pyproject.toml`.
