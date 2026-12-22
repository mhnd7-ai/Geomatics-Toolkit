# Regression results

On Linux, 105/105 standalone Python 3.12 tests and 85/85 Python 3.13 PyQGIS 3.40.6 tests passed with no skips or failures. The 101/82 baseline grew by four and three tests. One separate Tk test passed. The large exchange checks covered 100k XYZ, 100k controls and 150k GGA. See [unit](unit.txt), [PyQGIS](host.txt), [Tk](window.txt), [checks](checks.txt).

[Combined coverage](combined.txt) uses the prior standalone and PyQGIS combination. 7456 of 8961 statements, 83.20%, below the historical 90.15%. In particular network adapters, file dialogs and recovery branches are poorly covered by the deterministic suite. Separate geographic harness executions are not included in the figure.

An early local Desktop run exceeded the 90 second harness deadline under concurrent work. Repeated with a local 240 second guard without changing CI or assertions. The final extracted plugin passed [two cycles](cycles.txt) of 85 tests each, plugin menu and new window opening, Processing registration, reload and removal. [Desktop log](desktop.txt). The repeated suite is not added to the unique test count. See PR checks separately for hosted versions and Windows availability.
