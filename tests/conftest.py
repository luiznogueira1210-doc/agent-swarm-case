"""
tests/conftest.py
Global test configuration — sets DISABLE_AUTH=true so all tests run without OAuth.
"""
import os

os.environ.setdefault("DISABLE_AUTH", "true")
