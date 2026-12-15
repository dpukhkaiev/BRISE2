import threading

from reconfiguration.reconfiguration_module import ReconfigurationModule


class TestApplyOnConfigurationSelectionThread:

    def test_pending_request_is_applied_before_the_prediction(self, make_reconf_module, get_workers):
        # Test case 1 has no transfer learning, so the call predicts without the database
        reconf_module, cs = make_reconf_module(1)
        window_sizes_at_prediction = []
        predict = cs.predictor.predict

        def predict_and_record(*args, **kwargs):
            window_sizes_at_prediction.append(cs.predictor.window_size)
            return predict(*args, **kwargs)

        cs.predictor.predict = predict_and_record
        reconf_module.change_attributes("Predictor", {"WindowSize": 0.5})

        cs.send_new_configurations_to_measure(None, None, None, get_workers)

        assert window_sizes_at_prediction == [0.5]


class TestLock:

    def test_apply_waits_for_a_batch_that_another_thread_has_open_and_then_applies_it(self, reconf_module: ReconfigurationModule, cs):
        batch_is_open = threading.Event()
        close_batch = threading.Event()
        applied = []

        def make_batch():
            with reconf_module.batch():
                reconf_module.change_attributes("Predictor", {"WindowSize": 0.5})
                batch_is_open.set()
                close_batch.wait(timeout=10)

        def apply():
            applied.append(reconf_module.check_for_reconfiguration())

        batch_thread = threading.Thread(target=make_batch)
        apply_thread = threading.Thread(target=apply)
        batch_thread.start()
        try:
            assert batch_is_open.wait(timeout=10)

            apply_thread.start()
            apply_thread.join(timeout=0.5)
            assert apply_thread.is_alive()
            assert cs.predictor.window_size == 1.0
        finally:
            close_batch.set()
            batch_thread.join(timeout=10)
        apply_thread.join(timeout=10)

        assert applied == [True]
        assert cs.predictor.window_size == 0.5
