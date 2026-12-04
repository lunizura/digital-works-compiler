# Publishing to PyPI

Checklist for releasing `digital-works-compiler` on PyPI. Nothing here is
automated: publishing needs the maintainer's own PyPI account and API token.

## Before you start

- [ ] Create a PyPI account and enable two-factor authentication.
- [ ] Create a PyPI API token (account settings -> API tokens). Keep it
      secret; never commit it to this repository.
- [ ] Confirm the package name is still free. As of the last check,
      `https://pypi.org/pypi/digital-works-compiler/json` returned 404,
      which means no project with that name existed yet. A 404 does not
      reserve the name, so re-check right before uploading.

## Build and check

```bash
python -m pip install --upgrade build twine
rm -rf dist/
python -m build
python -m twine check dist/*
```

- [ ] `python -m build` produces both an sdist (`.tar.gz`) and a wheel
      (`.whl`) in `dist/`.
- [ ] `twine check` passes for both files.
- [ ] Optional but recommended: upload to TestPyPI first and install from
      there into a fresh virtual environment to smoke-test the package
      and the `dwm-compile` console script.

```bash
python -m twine upload --repository testpypi dist/*
python -m pip install --index-url https://test.pypi.org/simple/ digital-works-compiler
dwm-compile --help
```

## Upload

- [ ] Bump `version` in `pyproject.toml` if this version was already
      uploaded. PyPI never allows re-uploading the same version, even
      after deleting it.
- [ ] Upload to the real PyPI:

```bash
python -m twine upload dist/*
```

- [ ] Verify the project page renders the README correctly and that a
      clean install works:

```bash
python -m pip install digital-works-compiler
dwm-compile expr "SUM = A ^ B; CARRY = A & B" -o half_adder.dwm --truth-table
```

- [ ] Tag the release on GitHub to match the published version.
