"""Dynamic check discovery and registry (C9)."""
import importlib
import inspect
import pkgutil

from app.checks.base import BaseCheck
from app.core.logging import logger


class CheckRegistry:
    """Registry that auto-discovers and manages Check plugins."""

    def __init__(self) -> None:
        self._checks: dict[str, BaseCheck] = {}
        self._discovered = False

    def discover_checks(self) -> None:
        """Scan app.checks package and instantiate all BaseCheck implementations."""
        if self._discovered:
            return

        import app.checks as checks_pkg
        for _, module_name, is_pkg in pkgutil.iter_modules(checks_pkg.__path__):
            if is_pkg or module_name in ("base", "registry"):
                continue

            full_module = f"app.checks.{module_name}"
            try:
                mod = importlib.import_module(full_module)
                for _, obj in inspect.getmembers(mod, inspect.isclass):
                    if issubclass(obj, BaseCheck) and obj is not BaseCheck:
                        instance = obj()
                        self._checks[instance.id] = instance
                        logger.debug(f"Registered check: {instance.name} ({instance.id})")
            except Exception as exc:
                logger.error(f"Failed to load check module {full_module}: {exc}")

        self._discovered = True

    def get_checks_for_extension(self, extension: str) -> list[BaseCheck]:
        """Return all registered checks applicable to the specified file extension."""
        self.discover_checks()
        selected = [c for c in self._checks.values() if c.can_handle(extension)]
        return sorted(selected, key=lambda c: (c.priority, c.id))

    def get_all_checks(self) -> list[BaseCheck]:
        """Return all registered checks."""
        self.discover_checks()
        return list(self._checks.values())


registry = CheckRegistry()
