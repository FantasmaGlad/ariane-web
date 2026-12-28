# Contributing

Contributions are accepted under the [MIT license](../LICENSE). Vulnerabilities: [SECURITY.md](SECURITY.md).

Open an issue before a large change. One subject per pull request, a title such as `feat(core): add the lock file`, and a test that failed before a fix. Everything is written in English.

## Checks

```bash
python3 -m unittest discover --start-directory scripts
python3 scripts/check_site.py public
```
