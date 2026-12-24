# Publishing to PyPI

Publishing a GitHub release builds, tests, and uploads the package through
[`publish.yml`](.github/workflows/publish.yml). It uses PyPI trusted publishing,
so no API token is stored anywhere.

## Once, before the first release

1. Create a PyPI account and turn on two-factor authentication.
2. Open <https://pypi.org/manage/account/publishing/> and add a pending GitHub publisher:

   | Field | Value |
   | --- | --- |
   | PyPI project name | `digital-works-compiler` |
   | Owner | `lunizura` |
   | Repository name | `digital-works-compiler` |
   | Workflow name | `publish.yml` |
   | Environment name | `pypi` |

   A pending publisher does not reserve the name, so publish soon afterwards.

## Every release

1. Set the new `version` in `pyproject.toml` and describe it in `CHANGELOG.md`.
   PyPI never accepts the same version twice.
2. Merge to `main` and wait for CI.
3. Publish a GitHub release whose tag is `v` plus the version, such as `v0.2.0`.
4. Check the project page, then try `pip install digital-works-compiler` in a
   fresh environment.
