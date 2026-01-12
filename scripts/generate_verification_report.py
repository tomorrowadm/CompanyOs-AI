#!/usr/bin/env python3
"""
Generate Verification Report

Reads verification logs and generates a markdown report.
"""
import os
import sys
import json
import subprocess
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional

# Configuration
PROJECT_ROOT = Path(__file__).parent.parent
LOG_DIR = PROJECT_ROOT / "artifacts" / "verification_logs"
MANIFEST_FILE = LOG_DIR / "gate_manifest.json"
BENCHMARK_FILE = LOG_DIR / "benchmark.json"
REPORT_FILE = PROJECT_ROOT / "docs" / "verification_report.md"

# Status emoji mapping
STATUS_EMOJI = {
    "PASS": "✓",
    "FAIL": "✗",
    "WARN": "⚠"
}

# Status color mapping (for terminal, not markdown)
STATUS_COLOR = {
    "PASS": "green",
    "FAIL": "red",
    "WARN": "yellow"
}


def get_commit_hash() -> str:
    """Get current git commit hash"""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True
        )
        return result.stdout.strip()[:8]  # Short hash
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown"


def load_json_file(filepath: Path) -> Optional[Dict[str, Any]]:
    """Load JSON file, return None if not found"""
    if not filepath.exists():
        return None
    try:
        with open(filepath, 'r') as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"Warning: Failed to parse {filepath}: {e}", file=sys.stderr)
        return None


def format_duration(seconds: int) -> str:
    """Format duration in human-readable format"""
    if seconds < 60:
        return f"{seconds}s"
    minutes = seconds // 60
    secs = seconds % 60
    return f"{minutes}m {secs}s"


def generate_test_results_table(manifest: Dict[str, Any]) -> str:
    """Generate markdown table for test results"""
    lines = [
        "| Test | Status | Duration | Exit Code | Blocking |",
        "|------|--------|----------|-----------|----------|"
    ]
    
    for test in manifest.get("tests", []):
        name = test.get("name", "unknown")
        status = test.get("status", "UNKNOWN")
        duration = test.get("duration_seconds", 0)
        exit_code = test.get("exit_code", 0)
        is_blocking = test.get("is_blocking", False)
        
        emoji = STATUS_EMOJI.get(status, "?")
        blocking_str = "Yes" if is_blocking else "No"
        
        lines.append(
            f"| {name} | {emoji} {status} | {format_duration(duration)} | {exit_code} | {blocking_str} |"
        )
    
    return "\n".join(lines)


def generate_benchmark_summary(benchmark: Optional[Dict[str, Any]]) -> str:
    """Generate benchmark summary section"""
    if not benchmark:
        return "⚠ Benchmark results not available"
    
    lines = []
    
    # Indexing metrics
    if "indexing" in benchmark:
        idx = benchmark["indexing"]
        lines.append("### Indexing")
        lines.append(f"- **Total Time:** {format_duration(idx.get('total_seconds', 0))}")
        lines.append(f"- **Queue Drain Time:** {format_duration(idx.get('queue_drain_seconds', 0))}")
        lines.append(f"- **Artifacts Indexed:** {idx.get('artifacts_indexed', 0)}")
    
    # Retrieval metrics
    if "retrieval" in benchmark:
        ret = benchmark["retrieval"]
        lines.append("\n### Retrieval Latency")
        lines.append(f"- **Mean:** {ret.get('mean_ms', 0):.2f}ms")
        lines.append(f"- **p50:** {ret.get('p50_ms', 0):.2f}ms")
        lines.append(f"- **p95:** {ret.get('p95_ms', 0):.2f}ms")
        lines.append(f"- **p99:** {ret.get('p99_ms', 0):.2f}ms")
    
    # Thresholds
    if "thresholds" in benchmark:
        lines.append("\n### Thresholds")
        thresh = benchmark["thresholds"]
        for key, value in thresh.items():
            lines.append(f"- **{key}:** {value}")
    
    # Pass/Fail
    if "pass" in benchmark:
        pass_status = "✓ PASSED" if benchmark["pass"] else "✗ FAILED"
        lines.append(f"\n### Result: {pass_status}")
        if "reasons" in benchmark and benchmark["reasons"]:
            lines.append("\n**Reasons:**")
            for reason in benchmark["reasons"]:
                lines.append(f"- {reason}")
    
    return "\n".join(lines)


def generate_report() -> int:
    """Generate verification report"""
    # Load manifest
    manifest = load_json_file(MANIFEST_FILE)
    if not manifest:
        print(f"Error: Manifest file not found: {MANIFEST_FILE}", file=sys.stderr)
        print("Run 'make verify' first to generate the manifest.", file=sys.stderr)
        return 1
    
    # Load benchmark
    benchmark = load_json_file(BENCHMARK_FILE)
    
    # Generate report
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    commit_hash = get_commit_hash()
    
    summary = manifest.get("summary", {})
    gate_status = summary.get("status", "UNKNOWN")
    
    # Build report
    report_lines = [
        "# Verification Report",
        "",
        f"**Generated:** {timestamp}",
        f"**Commit:** {commit_hash}",
        f"**Gate Status:** {gate_status}",
        "",
        "## Summary",
        "",
        f"- **Total Tests:** {summary.get('total', 0)}",
        f"- **Passed:** {summary.get('passed', 0)}",
        f"- **Failed:** {summary.get('failed', 0)}",
        f"- **Warned:** {summary.get('warned', 0)}",
        f"- **Blocking Failed:** {summary.get('blocking_failed', 0)}",
        "",
        "## Test Results",
        "",
        generate_test_results_table(manifest),
        "",
        "## Benchmark Summary",
        "",
        generate_benchmark_summary(benchmark),
        "",
        "## Logs",
        "",
        f"- Gate Manifest: `{MANIFEST_FILE.relative_to(PROJECT_ROOT)}`",
        f"- Benchmark Results: `{BENCHMARK_FILE.relative_to(PROJECT_ROOT)}`",
        f"- Test Logs: `{LOG_DIR.relative_to(PROJECT_ROOT)}/*.log`",
        ""
    ]
    
    # Write report
    REPORT_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(REPORT_FILE, 'w') as f:
        f.write("\n".join(report_lines))
    
    print(f"✓ Report generated: {REPORT_FILE}")
    return 0


if __name__ == "__main__":
    sys.exit(generate_report())

