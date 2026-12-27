# Regression results

On Linux, 105/105 standalone Python 3.12 tests and 85/85 Python 3.13 PyQGIS 3.40.6 tests passed with no skips or failures. The 101/82 baseline grew by four and three tests. One separate Tk test passed. The large exchange checks covered 100k XYZ, 100k controls and 150k GGA. See [unit](unit.txt), [PyQGIS](host.txt), [Tk](window.txt), [checks](checks.txt).

[Combined coverage](combined.txt) uses the prior standalone and PyQGIS combination. 7472 of 8966 statements, 83.34%, below the historical 90.15%. In particular network adapters, file dialogs and recovery branches are poorly covered by the deterministic suite. Separate geographic harness executions are not included in the figure.

An early local Desktop run exceeded the 90 second harness deadline under concurrent work. Repeated with a local 240 second guard without changing CI or assertions. The final extracted plugin passed [three isolated cycles](cycles.txt) of 85 tests each, plugin menu and new window opening, Processing registration, reload and removal. [Desktop log](desktop.txt). The repeated suite is not added to the unique test count. See PR checks separately for hosted versions and Windows availability.

## Native shutdown investigation

**FAILED once on the final preview build.** Under simultaneous coverage, regional replay and rendering jobs the native 3.40.6 process produced [a passing test and unload log](before-shutdown-failure.txt) and then [a fatal signal 11](shutdown-failure.txt). The shell orchestration finished but the native process did not exit successfully and its cycle was not counted. No core was available (core limit zero, no debugger installed). The native call site is unknown. This cannot be attributed to the plugin or dismissed as infrastructure from that evidence.

Isolated repeats are recorded in [cycles.txt](cycles.txt) with actual process exits. A separate fresh Desktop session explicitly verified pending task disposal, removal of the Processing provider and SIP destruction of each dialog 20 times and exited zero. These narrow the failure but do not resolve it. Keep shutdown stability as a merge and release blocker pending a native trace or an established cause. No physical testing requested.
