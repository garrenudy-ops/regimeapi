"""regimeapi — Zero-dependency Python SDK & MCP server for Quant Signals."""

from .client import RegimeAPIClient, RegimeAPIError

__all__ = ["RegimeAPIClient", "RegimeAPIError"]
__version__ = "0.2.0"
