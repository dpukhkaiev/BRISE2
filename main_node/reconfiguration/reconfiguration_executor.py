from typing import Dict, List, Optional, Union

from reconfiguration.effector import EffectorRegistry


class ReconfigurationExecutor():
    """Handle reconfiguration requests with the use of effectors. Owns the registry of the effectors of its experiment."""

    def __init__(self):
        self.registry = EffectorRegistry()

    def change(self, variability_point: str, new_description: Union[List[Dict], Dict], full_description: Dict, identifiers: Optional[List]):
        """Change the components of the given variability point according to the ``new_description``.
        Raise a KeyError if no effector of the variability point matches the identifiers."""
        matching_effectors = self.registry.matching(variability_point, identifiers)
        if len(matching_effectors) == 0:
            if identifiers:
                raise KeyError(f"No effector for the variability point {variability_point} with the identifiers {identifiers} found!")
            raise KeyError("No effector for the variability point " + variability_point + " found!")

        for effector in matching_effectors:
            description = full_description if effector.full_description else new_description
            self.registry.register(effector, lambda effector=effector, description=description: effector.change(description))

    def has_effector(self, variability_point: str, identifiers: Optional[List]) -> bool:
        """Return True if an effector of the variability point matches the identifiers (none given: any effector of it)"""
        return len(self.registry.matching(variability_point, identifiers)) > 0
