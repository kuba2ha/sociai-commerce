"""Test isolation from demo flags left in the developer's shell.

Import setUpModule and tearDownModule into a test module. Tests that need a
flag set it themselves with patch.dict.
"""
import os
from unittest.mock import patch

_saved=None

def setUpModule():
    global _saved
    _saved=patch.dict(os.environ)
    _saved.start()
    for key in [k for k in os.environ if k.startswith("SOCIAI_") or k=="OPENAI_API_KEY"]:
        del os.environ[key]

def tearDownModule():
    _saved.stop()
