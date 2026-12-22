"""Validate tabular exports locally before they reach downstream systems."""

from .core import ContractError, Report, validate_csv

__all__ = ["ContractError", "Report", "validate_csv"]
__version__ = "0.1.0"
