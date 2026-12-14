"""
sec_crawler.py: backward-compatibility shim for argus_crawler.py.

The crawler has been renamed to Argus (argus_crawler.py / `argus`). This shim keeps
legacy imports (`import sec_crawler`) and legacy CLI commands (`python3 sec_crawler.py ...`)
working seamlessly without breaking existing scripts or schedules.
"""
import sys
import argus_crawler as _argus

if __name__ == "__main__":
    _argus.main()
else:
    sys.modules[__name__] = _argus
