from __future__ import annotations

import argparse
import sys

from evals.harness.runner import main as harness_main


def main(argv: list[str] | None = None) -> int:
    """Compatibility wrapper forwarding legacy `evals.run_eval` invocations to `evals.harness`."""
    parser = argparse.ArgumentParser(description="Whitz Agent Eval (delegates to Unified Eval Harness)")
    parser.add_argument("--dry-run", action="store_true", help="Run offline agent_core suite via Unified Eval Harness.")
    parser.add_argument("--suites", default="", help="Comma-separated harness suites (defaults to agent_core or all).")
    parser.add_argument("--report-url", default="", help="Optional Whitz server /api/admin/quant/evals/report URL.")
    parser.add_argument("--token", default="", help="Optional Bearer token for --report-url.")
    args, unknown = parser.parse_known_args(argv)

    suites = args.suites or ("agent_core" if args.dry_run else "rag,guardrails,cache,agent_core")
    harness_args = ["--suites", suites, *unknown]
    if args.report_url:
        harness_args.extend(["--report-url", args.report_url])
    if args.token:
        harness_args.extend(["--token", args.token])
    return harness_main(harness_args)


if __name__ == "__main__":
    sys.exit(main())
