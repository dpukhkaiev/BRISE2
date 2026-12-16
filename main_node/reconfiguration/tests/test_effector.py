import pytest

from reconfiguration.effector import Effector, EffectorRegistry


class TestEffector:

    @pytest.fixture(scope="function")
    def registry(self):
        return EffectorRegistry()

    def test_decorated_method_registers_one_effector_per_variability_point(self, registry):
        """Test that a decorated method registers one effector per variability point
        of an object it runs on, also when it runs twice, and that every object has its own"""

        class TestClass:
            def __init__(self):
                self.effector_registry = registry
                self._init_test_variability_point({})
                self._init_test_variability_point({})  # Call init method twice!

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description):
                self.value = description

        TestClass()

        assert len(registry.get_all()) == 1
        effector = registry.get_all()[0]
        assert effector.vp == "test-vp"

        TestClass()
        assert len(registry.get_all()) == 2

    def test_effector_stores_its_identifiers_and_full_description_flag(self, registry):
        """Test that an effector stores its identifiers (none, one or several)
        and its full-description flag"""

        # No special arguments
        class TestClass1:
            def __init__(self):
                self.effector_registry = registry
                self._init_test_variability_point({})

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description):
                self.value = description

        TestClass1()
        assert len(registry.get_all()) == 1

        effector = registry.get_all()[0]
        assert effector.full_description is False
        assert effector.identifiers == []

        # Add single identifier -> make list out of it
        class TestClass2:
            def __init__(self):
                self.effector_registry = EffectorRegistry()
                self.some_id = "test-id"
                self._init_test_variability_point({})

            @Effector.effector("test-vp", identifiers="some_id")
            def _init_test_variability_point(self, description):
                self.value = description

        test_class_2 = TestClass2()
        assert len(test_class_2.effector_registry.get_all()) == 1

        effector = test_class_2.effector_registry.get_all()[0]
        assert effector.identifiers == ["test-id"]

        # Add multiple identfiers
        class TestClass3:
            def __init__(self):
                self.effector_registry = EffectorRegistry()
                self.some_ids = ["id-1", "id-2"]
                self._init_test_variability_point({})

            @Effector.effector("test-vp", identifiers="some_ids", full_description=True)
            def _init_test_variability_point(self, description):
                self.value = description

        test_class_3 = TestClass3()
        assert len(test_class_3.effector_registry.get_all()) == 1

        effector = test_class_3.effector_registry.get_all()[0]
        assert effector.full_description is True
        assert sorted(effector.identifiers) == ["id-1", "id-2"]

    def test_running_a_method_again_replaces_the_effectors_it_registered_before(self, registry):
        """Test that the effectors of the components that a method built are replaced when the method runs again"""
        class SubComp:
            def __init__(self, description):
                self.effector_registry = registry
                self._init_test_variability_point(description)

            @Effector.effector("test-vp-sub")
            def _init_test_variability_point(self, description):
                self.value = description

        class MasterComp:
            def __init__(self):
                self.effector_registry = registry
                self._init_sub_comp({})

            @Effector.effector("test-vp-master")
            def _init_sub_comp(self, description):
                self.sub_comp = SubComp(description)

        master_comp = MasterComp()
        first_sub_comp = master_comp.sub_comp
        assert sorted(e.vp for e in registry.get_all()) == ["test-vp-master", "test-vp-sub"]

        master_comp._init_sub_comp({"txt": "From master"})

        assert master_comp.sub_comp is not first_sub_comp
        assert sorted(e.vp for e in registry.get_all()) == ["test-vp-master", "test-vp-sub"]
    def test_same_variability_point_with_other_identifiers_is_another_effector(self, registry):
        """Test that a method can register the same variability point several times, each time with the identifier it sets right before the registration"""
        class TestClass:
            def __init__(self):
                self.effector_registry = registry
                self._init_test_variability_point({})

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description):
                self.some_map = {}

                for x in range(3):
                    self.current_sub_id = x  # Dynamically change the id that the effector will be registered with
                    self._init_sub_vp({"key": x, "value": x * 2})

            @Effector.effector("test-vp", identifiers="current_sub_id")
            def _init_sub_vp(self, description):
                self.some_map[description["key"]] = description["value"]

        TestClass()
        assert len(registry.get_all()) == 4

        # Assert all sub ids are registered
        sub_ids = []
        for e in registry.get_all():
            sub_ids.extend(e.identifiers)

        assert sorted(sub_ids) == [0, 1, 2]

    def test_vpoint_argument_names_the_variability_point(self, registry):
        """Test that the `vpoint` argument of the call names the variability point of the effector and that the method still runs"""
        class TestClass:
            def __init__(self):
                self.effector_registry = registry
                self._init_test_variability_point({}, vpoint="dynamic-vp")

            @Effector.effector("Defined by vpoint arg")
            def _init_test_variability_point(self, description, vpoint=None):
                self.value = description

        test_class = TestClass()
        assert [e.vp for e in registry.get_all()] == ["dynamic-vp"]
        assert test_class.value == {}

    def test_effector_stores_the_arguments_of_its_registration(self, registry):
        """Test that an effector stores the arguments of the call that registered it"""
        class TestClass:
            def __init__(self):
                self.effector_registry = registry
                self._init_test_variability_point({}, arg_1=None, arg_2=2)

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description, arg_1=None, arg_2=None):
                self.value = description

        TestClass()

        assert len(registry.get_all()) == 1
        effector = registry.get_all()[0]

        assert effector.args.get("arg_1") is None
        assert effector.args.get("arg_2") == 2

    def test_decorated_method_of_an_object_without_a_registry_runs_and_registers_nothing(self, registry):
        """Test that a decorated method runs as a plain method when its object has no registry"""
        class TestClass:
            def __init__(self):
                self.effector_registry = None
                self._init_test_variability_point({"txt": "plain"}, vpoint="dynamic-vp")

            @Effector.effector("test-vp")
            def _init_test_variability_point(self, description, vpoint=None):
                self.value = description

        test_class = TestClass()

        assert test_class.value == {"txt": "plain"}
        assert registry.get_all() == []
