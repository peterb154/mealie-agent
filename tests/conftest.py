"""Test env, set before any test module imports app or mcp_server.

Both read env at import time, and app.py refuses to start without MCP
configured, so this can't live in one test module: whichever module
pytest collects first would decide what every other one sees.
"""

import os

os.environ["MEALIE_API_TOKEN"] = "tok-brian"
os.environ["MCP_SHARED_SECRET"] = "sekrit"
