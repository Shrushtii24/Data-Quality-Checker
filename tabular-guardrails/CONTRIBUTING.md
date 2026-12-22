# Contributing

Thank you for helping improve practical data quality tooling.

## Report a real problem

Open an issue with the Python version, operating system, expected
behavior, observed behavior and a minimal synthetic CSV and contract.
Never include production data, credentials, customer records, or employer
exports. If you cannot share a reproducible example, create fictional
data with the same structure.

## Propose a change

1. Before a broad design change, describe the use case in an issue.
2. Fork the project and create a branch for your fix.
3. Install the package locally and run the test suite.
4. Add regression tests for the reported behavior.
5. Open a pull request describing what changed, why, and the test results.

Prioritize real improvements: clear errors, correctness on edge cases,
memory efficiency, better contract documentation, and integrations with
existing workflows. Do not submit repetitive or cosmetic changes merely
to increase activity metrics.

By submitting a contribution, you agree to license it under the
project's MIT license. Review code you submit, including AI-assisted code.

## Suggested future work

- A configurable minimum/maximum record count for recurring exports.
- Streaming duplicate-key validation via an optional SQLite-backed store.
- Human-friendly summaries of schema changes between versions.
- Configurable warning vs error severity and issue-specific thresholds.

These are proposals and are not implemented in the current release.
