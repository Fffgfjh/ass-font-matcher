# Security policy

## Supported versions

Security fixes are made on the latest `main` branch until the project starts
publishing versioned releases.

## Reporting a vulnerability

Please do not open a public issue for a vulnerability that could expose
subtitle contents, local font files, host paths, or allow server-side request
forgery. Use GitHub's private security advisory feature for the repository.
If private advisories are unavailable, contact the repository owner through a
private channel listed on their GitHub profile.

Include the affected revision, reproduction steps, expected impact, and any
suggested mitigation. Do not include real credentials, private subtitles, or
copyrighted font files in the report.

## Deployment assumptions

- Keep the application bound to loopback and put a maintained HTTPS reverse
  proxy in front of it.
- Mount the font collection read-only and never mount a host root or home
  directory into either container.
- Keep `FONTMATCH_EXTERNAL_HOST_ALLOWLIST` narrow. The default permits only
  `pan.acgrip.com`; server-side fetches must enforce the same host policy after
  redirects.
- Treat font download links as untrusted input. The application must not
  accept `file:`, loopback, link-local, or private-network destinations.
- Add authentication at the reverse proxy if the site is not intended for
  public use, and keep application and base images patched.
