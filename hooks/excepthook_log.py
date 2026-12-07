import os
import sys
import time
import traceback


def _log_hook(exc_type, exc, tb):
    try:
        log = os.path.join(os.environ.get("TEMP", "."), "biliflow_frozen_err.log")
        with open(log, "a", encoding="utf-8") as f:
            f.write("\n===== %s =====\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
            traceback.print_exception(exc_type, exc, tb, file=f)
    except Exception:
        pass
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _log_hook
