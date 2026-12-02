"""CX Agent OS: an open framework for building B2B Customer Experience Agents.

Core design constraints:
  * The core runs on the Python standard library alone. Optional extras are lazy imported.
  * Nothing provider specific lives outside `cxagent.models.providers`.
  * Governance is enforced in code, never by prompt alone.
"""

__version__ = "1.1.0"
__all__ = ["__version__"]
