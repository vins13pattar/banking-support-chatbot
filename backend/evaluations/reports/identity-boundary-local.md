# Identity Boundary Local Benchmark

Measured on 2026-07-28 with `scripts/benchmark_identity_boundary.py` on the local development
machine. Each operation ran 1,000 times with a warm in-process signing key.

| Operation | p50 | p95 | max |
|---|---:|---:|---:|
| RS256 access-token verification and principal mapping | 0.0334 ms | 0.0390 ms | 0.0955 ms |
| Delegated-context HMAC sign and verify | 0.0140 ms | 0.0161 ms | 0.7445 ms |

This is a credential-free cryptographic hot-path benchmark. It excludes JWKS network fetch, BFF
HTTP parsing/serialization, streaming time-to-first-byte, upstream graph latency, CPU saturation,
and hosted connection-pool behavior. It therefore demonstrates negligible warm-key crypto cost but
does not satisfy the hosted BFF p95/soak acceptance gate.
