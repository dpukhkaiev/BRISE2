from typing import Callable, List, Mapping, Optional, Tuple


class Effector:
    """Store the effector method for the variability point along with additional information.
    Allow to call the method with a new description and therefore configure the variability point."""

    def __init__(self, vp: str, instance, func: Callable, identifiers: List, args: Mapping, full_description: bool):
        self.vp = vp
        self._instance = instance
        self._func = func
        self.identifiers = identifiers
        self.args = args
        self.full_description = full_description
        # One effector per variability point of an instance, and per set of identifiers
        self.key = (id(instance), func.__name__, vp, tuple(identifiers))

    def change(self, description):
        """Call the effector method of the instance with the given description, 
        as a reconfiguration (`initial=False`). The stored arguments stay as registered."""
        if len(self.args) > 0:
            self._func(self._instance, description, **{**self.args, "initial": False})  # Indicate that the change is a reconfiguration
            return

        self._func(self._instance, description)

    @staticmethod
    def effector(vp: str, identifiers: str = None, full_description: bool = False):
        """Decorator to register a method as an effector of a variability point.

        A call of the method registers its effector in `self.effector_registry`, the registry of the instance's experiment,
        and runs the method. If `self.effector_registry` is None, it registers nothing and runs the method.

        :param vp: name of the variability point of the effector
        :param identifiers: name of the attribute of the instance that holds the identifier(s) of the effector
        :param full_description: True: a change gives the method the full description of the experiment; False: the changed part of it"""
        def decorator(func):
            def inner(self, *args, **kwargs):
                if self.effector_registry is None:
                    return func(self, *args, **kwargs)

                found_identifiers = getattr(self, identifiers) if identifiers is not None else []
                if not isinstance(found_identifiers, list):
                    found_identifiers = [found_identifiers]

                # The variability point is `vp`, or the `vpoint` argument of the call if it has one: a name that is only known
                # when the method is called, for example "Surrogate_" + str(i)
                effector = Effector(kwargs.get("vpoint", vp), self, func, list(found_identifiers),
                                    args=kwargs, full_description=full_description)
                return self.effector_registry.register(effector, lambda: func(self, *args, **kwargs))
            return inner
        return decorator


class EffectorRegistry:
    """The effectors of one experiment, one per variability point of an instance (and set of identifiers).

    The effectors that are registered from within the method of an effector are removed when that method runs again."""

    def __init__(self):
        self._effectors = {}  # key -> effector, in the order of registration
        self._registered_by = {}  # key -> keys of the effectors registered by its method
        self._call_stack = []  # keys of the effectors whose methods have been called and not returned yet, the innermost last

    def register(self, effector: Effector, call: Callable):
        """Register the effector using its key, replacing the one with the same key, and run `call`, its method.
        What the method registered the last time is removed first."""
        key = effector.key
        self._remove_registered_by(key)

        self._effectors[key] = effector
        self._registered_by[key] = []
        if len(self._call_stack) > 0:
            parent_registered = self._registered_by[self._call_stack[-1]]
            if key not in parent_registered:
                parent_registered.append(key)

        self._call_stack.append(key)
        try:
            return call()
        finally:
            self._call_stack.pop()

    def get_all(self) -> List[Effector]:
        """Return all effectors"""
        return list(self._effectors.values())

    def matching(self, variability_point: str, identifiers: Optional[List]) -> List[Effector]:
        """Return the effectors of the variability point whose identifiers match: all of them if no identifiers are given"""
        return [e for e in self._effectors.values() if e.vp == variability_point and self._identifiers_match(e, identifiers)]

    @staticmethod
    def _identifiers_match(effector: Effector, identifiers: Optional[List]) -> bool:
        if identifiers is None or len(identifiers) == 0:
            return True

        return len(effector.identifiers) != 0 and set(effector.identifiers) == set(identifiers)

    def _remove_registered_by(self, key: Tuple):
        """Remove the effectors that the method of the effector registered, including nested."""
        for registered_key in self._registered_by.pop(key, []):
            self._remove_registered_by(registered_key)
            self._effectors.pop(registered_key, None)
