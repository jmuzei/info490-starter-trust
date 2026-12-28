"""Connectors to financial sandboxes.

Each connector works in two modes:
- Demo mode (no key set): returns a realistic simulated response, marked "simulated": True.
- Sandbox mode (test key set in secrets): calls the provider's sandbox or test-mode API.

Safety: the connectors only talk to sandbox or test-mode addresses and refuse
live keys. No real money can move through this code.
"""


class SandboxError(Exception):
    pass
