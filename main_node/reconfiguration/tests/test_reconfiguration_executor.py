import pytest

from reconfiguration.reconfiguration_executor import ReconfigurationExecutor
from reconfiguration.effector import Effector


class TestReconfigurationExecutor:

    @pytest.fixture(scope="function")
    def executor(self):
        return ReconfigurationExecutor()

    def test_change_gives_an_effector_the_description_it_asks_for(self, executor: ReconfigurationExecutor):
        """Test that a change gives an effector the changed part of the description, and the full description when the effector asks for it"""
        class PartClass:
            def __init__(self):
                self.effector_registry = executor.registry
                self._init_test_variability_point({})

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description):
                self.value = description

        class FullClass:
            def __init__(self):
                self.effector_registry = executor.registry
                self._init_test_variability_point({})

            @Effector.effector("test-vp", full_description=True)
            def _init_test_variability_point(self, description):
                self.value = description

        part_class = PartClass()
        full_class = FullClass()
        part = {"txt": "Hallo Welt"}
        full_description = {"full": "description"}

        executor.change("test-vp", part, full_description, None)

        assert part_class.value == part
        assert full_class.value == full_description

    def test_change_identifiers(self, executor: ReconfigurationExecutor):
        """Test that a change without identifiers reaches every effector, and a change with identifiers only the effectors that have exactly those"""
        class TestClass1:
            def __init__(self):
                self.effector_registry = executor.registry
                self._init_test_variability_point({})

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description):
                self.value = description

        class TestClass2:
            def __init__(self):
                self.effector_registry = executor.registry
                self.some_id = "test-id"
                self._init_test_variability_point({})

            @Effector.effector("test-vp", identifiers="some_id")
            def _init_test_variability_point(self, description):
                self.value = description

        class TestClass3:
            def __init__(self):
                self.effector_registry = executor.registry
                self.some_ids = ["test-id", "test-id-2"]
                self._init_test_variability_point({})

            @Effector.effector("test-vp", identifiers="some_ids")
            def _init_test_variability_point(self, description):
                self.value = description

        test_class_1 = TestClass1()
        test_class_2 = TestClass2()
        test_class_3 = TestClass3()

        classes = [test_class_1, test_class_2, test_class_3]

        # Change without the identifer -> change all values
        new_val = {"x": 10}
        executor.change("test-vp", new_val, new_val, None)

        for c in classes:
            assert c.value == new_val

        # Change with test-id one -> only class 2 should be effected
        new_val = {"x": 12}
        executor.change("test-vp", new_val, new_val, ["test-id"])

        assert test_class_1.value != new_val
        assert test_class_2.value == new_val
        assert test_class_3.value != new_val

        # Change with test-id and test-id-2 -> only class 3 should be effected
        new_val = {"x": 15}
        executor.change("test-vp", new_val, new_val, ["test-id", "test-id-2"])

        assert test_class_1.value != new_val
        assert test_class_2.value != new_val
        assert test_class_3.value == new_val

    def test_has_effector_matches_the_variability_point_and_the_identifiers(self, executor: ReconfigurationExecutor):
        class TestClass:
            def __init__(self):
                self.effector_registry = executor.registry
                self.some_id = "test-id"
                self._init_test_variability_point({})

            @Effector.effector("test-vp", identifiers="some_id")
            def _init_test_variability_point(self, description):
                self.value = description

        TestClass()

        assert executor.has_effector("test-vp", None)
        assert executor.has_effector("test-vp", ["test-id"])
        assert not executor.has_effector("test-vp", ["other-id"])
        assert not executor.has_effector("other-vp", None)

    def test_change_of_a_variability_point_without_an_effector_raises(self, executor: ReconfigurationExecutor):
        with pytest.raises(KeyError):
            executor.change("test-vp", {}, {}, None)

    def test_change_with_identifiers_that_no_effector_has_raises(self, executor: ReconfigurationExecutor):
        class TestClass:
            def __init__(self):
                self.effector_registry = executor.registry
                self.some_id = "test-id"
                self._init_test_variability_point({})

            @Effector.effector("test-vp", identifiers="some_id")
            def _init_test_variability_point(self, description):
                self.value = description

        test_class = TestClass()

        with pytest.raises(KeyError, match="other-id"):
            executor.change("test-vp", {"x": 1}, {}, ["other-id"])
        assert test_class.value == {}

    def test_change_of_a_component_replaces_the_effectors_of_the_components_it_built(self, executor: ReconfigurationExecutor):
        """Test that after a change of a master component, a change of the sub variability point reaches the new sub component and the old one keeps its value"""
        class SubComp:
            def __init__(self, description):
                self.effector_registry = executor.registry
                self._init_test_variability_point(description)

            @Effector.effector("test-vp-sub")
            def _init_test_variability_point(self, description):
                self.value = description

        class MasterComp:
            def __init__(self):
                self.effector_registry = executor.registry
                self._init_sub_comp({})

            @Effector.effector("test-vp-master")
            def _init_sub_comp(self, description):
                self.sub_comp = SubComp(description)

        master_comp = MasterComp()

        executor.change("test-vp-sub", {"txt": "From sub"}, {}, None)
        assert master_comp.sub_comp.value == {"txt": "From sub"}

        old_sub_comp = master_comp.sub_comp
        executor.change("test-vp-master", {"txt": "From master"}, {}, None)
        assert master_comp.sub_comp is not old_sub_comp
        assert master_comp.sub_comp.value == {"txt": "From master"}

        executor.change("test-vp-sub", {"txt": "From sub again"}, {}, None)
        assert master_comp.sub_comp.value == {"txt": "From sub again"}
        assert old_sub_comp.value == {"txt": "From sub"}

    def test_change_passes_initial_false_to_the_method_and_keeps_the_arguments_of_the_registration(self, executor: ReconfigurationExecutor):
        """Test that `initial` is False for the calls of a change, and the next change still gets the arguments of the registration"""
        class TestClass:
            def __init__(self):
                self.effector_registry = executor.registry
                self.calls = []
                self._init_test_variability_point({}, arg=1)

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description, arg=None, initial=True):
                self.calls.append((arg, initial))

        test_class = TestClass()

        executor.change("test-vp", {}, {}, None)
        executor.change("test-vp", {}, {}, None)

        assert test_class.calls == [(1, True), (1, False), (1, False)]
        assert executor.registry.get_all()[0].args == {"arg": 1}
