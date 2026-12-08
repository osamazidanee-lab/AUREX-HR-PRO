import sys
if "--selftest" in sys.argv:
    from zkmanager.selftest import run
    run(sys.argv[sys.argv.index("--selftest") + 1])
else:
    from zkmanager.launcher import run
    run()
