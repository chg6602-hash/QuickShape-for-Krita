"""Settings actions must not retain Krita's temporary Window wrappers."""

import gc
import unittest
import weakref
from types import SimpleNamespace
from unittest.mock import Mock, patch

try:
    from PyQt5.QtWidgets import QAction
    from tingbi.extension import TingbiExtension
except ImportError:
    NATIVE = False
else:
    NATIVE = True


@unittest.skipUnless(NATIVE, "Requires Krita's Python/Qt runtime")
class SettingsActionTests(unittest.TestCase):
    def test_action_does_not_keep_the_startup_window_wrapper(self):
        action = QAction(None)
        window = Mock()
        window.createAction.return_value = action
        reference = weakref.ref(window)
        owner = SimpleNamespace(show_panel=Mock())
        with patch('tingbi.extension.QTimer'), patch('tingbi.extension.runtime'):
            TingbiExtension.createActions(owner, window)
        del window
        gc.collect()
        self.assertIsNone(reference())
        action.trigger()
        owner.show_panel.assert_called_once_with(False)

    def test_each_click_uses_the_current_window(self):
        first, second = Mock(), Mock()
        first_panel, second_panel = Mock(), Mock()
        first_panel.objectName.return_value = 'tingbi_panel'
        second_panel.objectName.return_value = 'tingbi_panel'
        first.dockers.return_value = [first_panel]
        second.dockers.return_value = [second_panel]
        with patch('tingbi.extension.Krita') as app:
            app.instance.return_value.activeWindow.side_effect = [first, second]
            TingbiExtension.show_panel(object())
            TingbiExtension.show_panel(object())
        first_panel.show.assert_called_once()
        second_panel.show.assert_called_once()

    def test_hidden_native_docker_is_shown_and_raised_by_registered_id(self):
        other, panel = Mock(), Mock()
        other.objectName.return_value = 'other_panel'
        panel.objectName.return_value = 'tingbi_panel'
        with patch('tingbi.extension.Krita') as app:
            app.instance.return_value.activeWindow.return_value.dockers.return_value = [other, panel]
            TingbiExtension.show_panel(object(), True)
        other.show.assert_not_called()
        panel.show.assert_called_once()
        panel.raise_.assert_called_once()

    def test_no_active_window_is_a_safe_noop(self):
        with patch('tingbi.extension.Krita') as app:
            app.instance.return_value.activeWindow.return_value = None
            TingbiExtension.show_panel(object())
