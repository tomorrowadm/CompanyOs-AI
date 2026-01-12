# Verification Report

**Generated:** 2026-01-12 16:58:20 UTC
**Commit:** unknown
**Gate Status:** GO

## Summary

- **Total Tests:** 10
- **Passed:** 10
- **Failed:** 0
- **Warned:** 0
- **Blocking Failed:** 0

## Test Results

| Test | Status | Duration | Exit Code | Blocking |
|------|--------|----------|-----------|----------|
| verify-e2e | ✓ PASS | 3m 8s | 0 | No |
| verify-artifacts | ✓ PASS | 13s | 0 | Yes |
| verify-indexer | ✓ PASS | 29s | 0 | Yes |
| verify-retrieve | ✓ PASS | 17s | 0 | No |
| verify-tenant | ✓ PASS | 16s | 0 | Yes |
| verify-policy | ✓ PASS | 12s | 0 | No |
| verify-dlp | ✓ PASS | 0s | 0 | No |
| verify-approvals | ✓ PASS | 12s | 0 | No |
| verify-perf | ✓ PASS | 1m 34s | 0 | No |
| verify-restart | ✓ PASS | 5m 38s | 0 | Yes |

## Benchmark Summary


### Thresholds
- **indexing:** {'max_indexing_seconds': 600, 'max_queue_drain_seconds': 600}
- **retrieval:** {'max_p50_ms': 50, 'max_p95_ms': 200, 'max_p99_ms': 500}
- **containers:** {'max_restarts': 0}
- **queue:** {'max_final_size': 0}
- **overall:** {'max_time_minutes': 10}

### Result: ✓ PASSED

## Logs

- Gate Manifest: `artifacts/verification_logs/gate_manifest.json`
- Benchmark Results: `artifacts/verification_logs/benchmark.json`
- Test Logs: `artifacts/verification_logs/*.log`
