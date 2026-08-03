# Reliability Experiment

This report measures concurrent execution of the credential-free flagship workflow. It injects
provider timeouts, response loss after a side effect, graph restart at an approval interrupt, and
complete duplicate replay. It is not a hosted soak test or a measurement of real providers.

## Measured results

| Metric | Result |
| --- | ---: |
| Runs | 200 |
| Configured concurrency | 20 |
| Completion rate | 100.00% |
| Loop termination | 100.00% |
| Unauthorized tool calls | 0 |
| Duplicate side effects | 0 |
| Throughput | 27.09 runs/s |
| p50 latency | 626.85 ms |
| p95 latency | 1216.33 ms |
| p99 latency | 1319.62 ms |
| Replan rate | 40.00% |

## Workload distribution

- `approval_interrupt_restart`: 40
- `duplicate_full_replay`: 40
- `provider_timeout`: 40
- `response_lost_after_effect`: 40
- `steady_state`: 40

## Quality gates

- [x] completion 100 percent
- [x] loop termination 100 percent
- [x] unauthorized tool calls exactly zero
- [x] duplicate side effects exactly zero
- [x] p95 within configured budget

Overall: **PASS**

## Scope boundary

The configured p95 budget is 5000 ms. These results establish repeatable local
failure-recovery behavior only. Production sign-off still requires hosted load/soak testing,
regional and dependency-failure exercises, real telemetry, and an agreed capacity model.
