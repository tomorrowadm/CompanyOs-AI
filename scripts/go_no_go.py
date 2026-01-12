#!/usr/bin/env python3
"""
Go/No-Go Decision Script

Reads gate manifest and benchmark results to determine if system is ready for release.
"""
import os
import sys
import json
from pathlib import Path
from typing import Dict, Any, Optional

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
LOG_DIR = PROJECT_ROOT / "artifacts" / "verification_logs"
MANIFEST_FILE = LOG_DIR / "gate_manifest.json"
BENCHMARK_FILE = LOG_DIR / "benchmark.json"
OUTPUT_FILE = LOG_DIR / "go_no_go.json"

# Status definitions
STATUS_GO = "GO"
STATUS_GO_WITH_WARN = "GO_WITH_WARN"
STATUS_NO_GO = "NO_GO"


def load_json_file(filepath: Path) -> Optional[Dict[str, Any]]:
    """Load JSON file, return None if not found"""
    if not filepath.exists():
        return None
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse {filepath}: {e}", file=sys.stderr)
        return None


def determine_go_no_go(manifest: Dict[str, Any], benchmark: Optional[Dict[str, Any]]) -> tuple[str, list[str]]:
    """
    Determine go/no-go status based on manifest and benchmark.
    
    Returns:
        (status, reasons)
    """
    reasons = []
    
    # Check manifest status
    summary = manifest.get("summary", {})
    blocking_failed = summary.get("blocking_failed", 0)
    failed = summary.get("failed", 0)
    warned = summary.get("warned", 0)
    status = summary.get("status", "UNKNOWN")
    
    # Rule 1: NO-GO if blocking tests failed
    if blocking_failed > 0:
        reasons.append(f"{blocking_failed} blocking test(s) failed")
        return STATUS_NO_GO, reasons
    
    # Rule 2: Check benchmark if available
    if benchmark:
        benchmark_pass = benchmark.get("pass", False)
        if not benchmark_pass:
            reasons.append("Benchmark thresholds not met")
            if "reasons" in benchmark:
                reasons.extend(benchmark["reasons"])
            return STATUS_NO_GO, reasons
    
    # Rule 3: GO if all blocking pass and benchmark pass
    if blocking_failed == 0 and (not benchmark or benchmark.get("pass", False)):
        if warned > 0:
            reasons.append(f"{warned} non-blocking test(s) had warnings")
            return STATUS_GO_WITH_WARN, reasons
        else:
            return STATUS_GO, reasons
    
    # Rule 4: GO_WITH_WARN if only warnings
    if failed == 0 and warned > 0:
        reasons.append(f"{warned} non-blocking test(s) had warnings")
        return STATUS_GO_WITH_WARN, reasons
    
    # Default: NO_GO
    reasons.append("Unknown state - cannot determine go/no-go")
    return STATUS_NO_GO, reasons


def main() -> int:
    """Main go/no-go decision"""
    # Load manifest
    manifest = load_json_file(MANIFEST_FILE)
    if not manifest:
        print(f"Error: Manifest file not found: {MANIFEST_FILE}", file=sys.stderr)
        print("Run 'make verify' first to generate the manifest.", file=sys.stderr)
        return 1
    
    # Load benchmark (optional)
    benchmark = load_json_file(BENCHMARK_FILE)
    
    # Determine status
    status, reasons = determine_go_no_go(manifest, benchmark)
    
    # Create output
    output = {
        "status": status,
        "timestamp": manifest.get("timestamp", ""),
        "commit_hash": manifest.get("commit_hash", "unknown"),
        "reasons": reasons,
        "manifest_summary": manifest.get("summary", {}),
        "benchmark_pass": benchmark.get("pass", None) if benchmark else None
    }
    
    # Save output
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_FILE, 'w') as f:
        json.dump(output, f, indent=2)
    
    # Print summary
    print("=" * 60)
    print("Go/No-Go Decision")
    print("=" * 60)
    print()
    print(f"Status: {status}")
    print()
    
    if reasons:
        print("Reasons:")
        for reason in reasons:
            print(f"  - {reason}")
        print()
    
    # Print manifest summary
    summary = manifest.get("summary", {})
    print("Test Summary:")
    print(f"  Total: {summary.get('total', 0)}")
    print(f"  Passed: {summary.get('passed', 0)}")
    print(f"  Failed: {summary.get('failed', 0)}")
    print(f"  Warned: {summary.get('warned', 0)}")
    print(f"  Blocking Failed: {summary.get('blocking_failed', 0)}")
    print()
    
    if benchmark:
        print("Benchmark:")
        print(f"  Pass: {benchmark.get('pass', 'N/A')}")
        if "reasons" in benchmark:
            for reason in benchmark["reasons"]:
                print(f"    - {reason}")
        print()
    
    print(f"Output saved to: {OUTPUT_FILE}")
    print()
    
    # Exit code
    if status == STATUS_NO_GO:
        print("✗ NO-GO: System is not ready for release")
        return 1
    elif status == STATUS_GO_WITH_WARN:
        print("⚠ GO WITH WARNINGS: System is ready but has warnings")
        return 0
    else:
        print("✓ GO: System is ready for release")
        return 0


if __name__ == "__main__":
    sys.exit(main())

