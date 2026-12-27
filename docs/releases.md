# Publishing RB-DMX1 Art-Net Bridge

The [Release workflow](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/actions/workflows/release.yml)
uses [Trusted Publishing](https://docs.pypi.org/trusted-publishers/).
Only the two upload jobs can request an OpenID Connect token. Neither job
checks out code or builds packages. No API token is needed.

## One-time setup

Configure GitHub as a **pending publisher** separately on
[TestPyPI](https://test.pypi.org/manage/account/publishing/) and
[PyPI](https://pypi.org/manage/account/publishing/). Each site has its own
accounts. For an existing project use its Publishing settings instead.

| Field | TestPyPI | PyPI |
| --- | --- | --- |
| Project name | `rb-dmx1-artnet-bridge` | `rb-dmx1-artnet-bridge` |
| Owner | `rudnerbjoern` | `rudnerbjoern` |
| Repository | `rb-dmx1-artnet-bridge` | `rb-dmx1-artnet-bridge` |
| Workflow filename | `release.yml` | `release.yml` |
| Environment | `testpypi` | `pypi` |

In GitHub's repository settings, restrict both environments to the branch
`main` and tags matching `v*.*.*`. Limit tag creation to trusted maintainers.
A pending publisher creates the project on its first successful upload.
Until then the name remains unreserved.

## First upload of v0.1.0

This version predates index publishing. Keep the existing tag and release.
In **Actions → Release → Run workflow**, select `main` and choose `testpypi`.
The workflow downloads the original wheel and source archive and checks
both against fixed SHA-256 values before uploading them to the selected index.

Check the TestPyPI wheel in a fresh virtual environment. Install runtime
dependencies from PyPI first and keep TestPyPI isolated.

```sh
python -m pip install "hidapi>=0.16.0"
python -m pip install --no-deps --index-url https://test.pypi.org/simple/ rb-dmx1-artnet-bridge==0.1.0
python -m pip check
python -m rb_dmx1_artnet_bridge --help
```

Once verified, run the workflow on `main` again with `pypi`. Each manual run
targets exactly one index and only version 0.1.0. Use a fresh environment
to check the public installation.

```sh
python -m pip install rb-dmx1-artnet-bridge==0.1.0
python -m pip check
python -m rb_dmx1_artnet_bridge --help
```

Compare both file hashes on each index with the release's
[SHA256SUMS](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/releases/download/v0.1.0/SHA256SUMS).
The original packages retain the README and metadata shipped with v0.1.0.

## Subsequent versions

1. On a branch named `release/X.Y.Z` from `main`, update the version in `pyproject.toml`
   and run `uv lock`. Review the changes to both files and run the
   [local checks](https://github.com/rudnerbjoern/rb-dmx1-artnet-bridge/blob/main/README.md#run-the-ci-checks-locally).
2. Open a pull request to `main` in this repository. For example, branch
   `release/0.1.1` must set version `0.1.1`. Wait for the full CI matrix to pass.
3. After merge, CI checks the PR head, all 15 job results and a seven-day
   artifact whose name identifies the PR and tested Git tree. If the merged
   tree matches, only Ubuntu with Python 3.15 runs again. Otherwise CI runs
   the full matrix. Both paths build and test fresh packages on `main`.
4. The release workflow validates the release PR, version and successful
   `main` run before creating the GitHub release. The same Linux-built wheel
   and source archive from that `main` run go to
   TestPyPI first. PyPI runs only after the TestPyPI job succeeds.
5. Check the release notes, hashes and installation as above using the new
   version. Only the package files go to the indexes. GitHub also hosts the
   checksums.

## Recovery

If publishing fails, check the exact workflow filename, environment and
publisher on the affected index. Inspect the files already uploaded before
retrying. If no files landed on that index, rerun the failed jobs while
the original artifact is available (seven days). Do not recreate the tag,
overwrite a release or upload a different build under the same version.
If the package itself needs a correction, prepare a new patch release.
