import unittest
from unittest.mock import Mock, patch

import acquire


class ScopeReconnectTests(unittest.TestCase):
    def setUp(self):
        self.cfg = acquire.Config(protocol=1, bodyguard_port='unused',
                                  scope_resource='USB::test', scope_retry_delay=0)

    def test_healthy_session_reused(self):
        scope = Mock()
        scope.idn.return_value = 'R&S,RTB2004'
        with patch.object(acquire, 'setup_scope') as setup:
            self.assertIs(acquire.ensure_scope(self.cfg, scope), scope)
            setup.assert_not_called()

    def test_disconnection_closes_and_reconfigures(self):
        old, new = Mock(), Mock()
        old.idn.side_effect = OSError('USB removed')
        with patch.object(acquire, 'setup_scope', side_effect=[None, new]) as setup:
            self.assertIs(acquire.ensure_scope(self.cfg, old), new)
            self.assertEqual(setup.call_count, 2)
            setup.assert_called_with(self.cfg)
        old.close.assert_called_once()

    def test_retries_are_bounded(self):
        with patch.object(acquire, 'setup_scope', return_value=None) as setup:
            with self.assertRaises(acquire.ScopeConnectionError):
                acquire.ensure_scope(self.cfg, None)
            self.assertEqual(setup.call_count, 5)

    def test_disabled_scope_does_not_connect(self):
        self.cfg.scope_resource = None
        with patch.object(acquire, 'setup_scope') as setup:
            self.assertIsNone(acquire.ensure_scope(self.cfg, None))
            setup.assert_not_called()

    def test_partial_capture_never_published(self):
        scope = Mock()
        scope.wait_complete.return_value = True
        scope.read_channel.side_effect = [([0], [1]), OSError('disconnected')]
        meta = {}
        acquire._capture_scope_traces(scope, self.cfg, meta)
        self.assertEqual(meta, {})

    def test_wait_exception_does_not_abort_board_readout(self):
        scope = Mock()
        scope.wait_complete.side_effect = OSError('invalid VISA session')
        meta = {}
        acquire._capture_scope_traces(scope, self.cfg, meta)
        self.assertEqual(meta, {})
        scope.read_channel.assert_not_called()

    def test_constructor_failure_closes_resource_manager(self):
        visa = Mock()
        visa.ResourceManager.return_value.open_resource.side_effect = OSError('offline')
        with patch.object(acquire, 'pyvisa', visa):
            with self.assertRaises(OSError):
                acquire.Scope('USB::test')
        visa.ResourceManager.return_value.close.assert_called_once()

    def test_arm_communication_error_is_not_suppressed(self):
        scope = object.__new__(acquire.Scope)
        scope.instr = Mock()
        scope.instr.query.side_effect = OSError('offline')
        with self.assertRaises(OSError):
            scope.arm()


if __name__ == '__main__':
    unittest.main()
