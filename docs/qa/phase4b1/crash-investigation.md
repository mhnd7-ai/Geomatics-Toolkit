# UNRESOLVED · Linux Desktop shutdown

The original [timeout and native crash](../phase4b/shutdown-failure.txt) had no captured native stack. They are separate observations. Repeating isolated tests did not close the issue. We instrumented process exit, renderer activity, worker submission and application task count, captured a debugger stop after running the installed suite and reran the packaged candidate in fresh profiles.

**Do not merge.** Two of twenty independent 5df2729 runs under concurrent load ended with signal 11. [Run 10](fault-10.txt) left a dialog for plugin disposal. [Run 13](fault-13.txt) explicitly closed both dialogs before removal. In both runs the preview was drawing before shutdown and the application reported one active task at removal. That number is application-wide. The final two stacks were not captured. The earlier [debugger stop](native-diagnostics.md) is evidence of a specific native teardown failure, not proof that all incidents share a cause.

[Experiment counts](shutdown-stress-results.md) · [Hypothesis](root-cause-analysis.md) · [Ownership changes](shutdown-lifecycle.md)
