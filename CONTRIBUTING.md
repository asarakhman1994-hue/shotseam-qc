# Contributing to ShotSeam QC

Thank you for helping improve video diagnostics. Please keep contributions focused on reproducible evidence, not automatic judgments about creative quality.

1. Use synthetic fixtures or media you have the right to inspect.
2. Run the tests and both demos locally:

       python -B check.py
       python -B demo_report.py
       python -B demo_timeline.py

3. Record the environment, exact fixture, expected result and observed result.
4. Add a regression test covering changed behavior; do not lower uncertainty gates merely to obtain a pass.
5. Keep generated artifacts outside a release source archive. Avoid personal paths, user content and credentials in reports.
6. Treat uncertainty as a first-class result. A test report never authorizes an edit.

For bugs and feature requests, use the repository issue tracker with a small reproducible example. For proposed changes, explain the reason, test coverage and any limits in a pull request.
