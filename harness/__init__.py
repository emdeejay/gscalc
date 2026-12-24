"""What the calculator's tests share.  The emulator is driven by gstest
(https://github.com/emdeejay/gstest): nothing here does that.

    calc.py       the window tests' side: disks, the Apple menu, the label
                  map, CalcProbe and Buttons (on gstest.desktop)
    calctest.py   the console tests' side (on gstest's guest runner)
    disk.py       the boot disks, with the NDA installed
    gstestdep.py  which gstest is needed, and what to say if it is not there
    daemon.py     one booted calculator kept for experiments
"""
