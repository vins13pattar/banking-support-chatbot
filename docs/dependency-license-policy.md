# Dependency license policy

The repository permits permissive dependencies under MIT, BSD, ISC, Apache, PSF, CC0, and MPL
terms. LGPL libraries are accepted when consumed through normal dynamic Python or JavaScript package
loading. Strong copyleft, source-available business licenses, and Commons Clause dependencies fail
the automated review unless legal approves an explicit, time-bounded exception.

Reviewed exceptions:

- `langgraph-api` and `langgraph-runtime-inmem`: Elastic License 2.0, used only for the private
  self-hosted reference Agent Server. Hosted-product licensing remains an external acceptance gate.
- `psycopg`, `psycopg-binary`, and `psycopg-pool`: LGPL 3.0, dynamically loaded database clients.
- npm `format@0.2.2`: its npm metadata omits the license field, while the archived upstream source
  repository contains an MIT license.

CI generates Python and npm CycloneDX SBOMs and runs
`backend/scripts/check_dependency_licenses.py`. Any new exception requires a documented owner,
rationale, and review date rather than a blanket scanner suppression.
