# Contributing

Thanks for helping improve ASS Font Matcher.

## Development setup

Requirements:

- Python 3.11 or newer
- Node.js 22 or newer
- Docker with Compose v2 for integration checks

Create feature branches from `main`, keep changes focused, and add tests for
behavior changes. Never commit subtitles from third parties, font files,
private manifests, credentials, tokens, or production database files.

Run the local checks before opening a pull request:

```sh
make test
make compose-check
```

If `make` is unavailable, run the Python and Node commands from the GitHub
Actions workflows directly. Pull requests should explain the user-visible
behavior, tests performed, and any schema, security, or deployment impact.

## Design boundaries

- ASS/SSA parsing and font-name matching should be deterministic and covered
  by small fixtures that are safe to redistribute.
- External download hosts are deny-by-default and require an explicit
  allowlist entry.
- A fuzzy match is a hint, not proof that two fonts are equivalent.
- Keep the browser workflow useful without installing fonts into the visitor's
  operating system. OS-level temporary loading belongs in a separate, opt-in
  desktop helper.

## Licensing and provenance

Only contribute code and test assets you are allowed to redistribute. The
project is behaviorally inspired by subtitle-font inspection workflows such as
ListAssFonts, but it does not include or reuse ListAssFonts source code.
