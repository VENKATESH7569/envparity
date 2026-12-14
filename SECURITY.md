# Security Policy

envparity reads `.env` files that may contain secrets, so its own behaviour matters.

- **No network access, no telemetry.** The tool never sends file contents anywhere.
- **Secrets stay out of output.** `init` blanks values; error messages only print variable names, never values.
- `--json` output includes variable names and issue messages, never real values.

## Reporting a vulnerability

Open a private advisory at
<https://github.com/mohamedkorsane/envparity/security/advisories/new>
and include the version, a minimal `.env`/`.env.example` pair with fake secrets, and the observed output.
Never paste a real `.env`.

Supported versions: latest release (`1.0.x`).
