"""Undo must restore a live painting node without stealing later selections."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock,patch
try:
    import krita
    from tingbi.history import Group,StrokeGroups
except ImportError:
    NATIVE=False
else:NATIVE=True

@unittest.skipUnless(NATIVE,"Requires Krita's Python/Qt runtime")
class UndoSelectionTests(unittest.TestCase):
    def setup_group(self):
        doc=Mock();before=Mock();before.uniqueId.return_value='before'
        after=Mock();after.uniqueId.return_value='after'
        nodes={'before':before,'after':after}
        doc.nodeByUniqueID.side_effect=lambda uid:nodes.get(uid)
        doc.activeNode.return_value=None
        return Group(doc,2,10,20,'before','after'),doc,before,after

    def test_undo_and_redo_restore_the_corresponding_live_layer(self):
        group,doc,before,after=self.setup_group()
        group.restore_layer(-1);doc.setActiveNode.assert_called_with(before)
        group.restore_layer(1);doc.setActiveNode.assert_called_with(after)

    def test_stale_detached_active_node_is_replaced(self):
        group,doc,before,after=self.setup_group()
        detached=Mock();detached.uniqueId.return_value='removed'
        doc.activeNode.return_value=detached
        group.restore_layer(-1,only_if_missing=True)
        doc.setActiveNode.assert_called_once_with(before)

    def test_retry_does_not_replace_a_new_valid_user_selection(self):
        group,doc,before,after=self.setup_group()
        doc.activeNode.return_value=after
        group.restore_layer(-1,only_if_missing=True)
        doc.setActiveNode.assert_not_called()

    def test_missing_target_never_selects_an_unrelated_layer(self):
        group,doc,before,after=self.setup_group()
        group.before_layer_uid='deleted'
        group.restore_layer(-1)
        doc.setActiveNode.assert_not_called()

    def test_group_completion_repairs_after_finishing_both_undo_steps(self):
        group,doc,before,after=self.setup_group();group.locate=Mock(return_value=(3,5))
        history=Mock();history.cursor.return_value=4
        manager=StrokeGroups();manager.groups=[group]
        with patch('tingbi.history.Krita') as app,patch('tingbi.history.History',return_value=history):
            app.instance.return_value.activeDocument.return_value=doc
            manager._complete(-1,doc)
        history.goto.assert_called_once_with(3)
        doc.setActiveNode.assert_called_once_with(before)
        self.assertFalse(manager.busy)

    def test_delayed_completion_repairs_a_missing_endpoint_node(self):
        group,doc,before,after=self.setup_group();group.locate=Mock(return_value=(3,5))
        history=Mock();history.cursor.return_value=3
        manager=StrokeGroups();manager.groups=[group]
        with patch('tingbi.history.Krita') as app,patch('tingbi.history.History',return_value=history):
            app.instance.return_value.activeDocument.return_value=doc
            manager._complete(-1,doc)
        history.goto.assert_not_called();doc.setActiveNode.assert_called_once_with(before)

    def test_another_document_is_never_reactivated_by_pending_undo(self):
        group,doc,before,after=self.setup_group();manager=StrokeGroups();manager.groups=[group]
        with patch('tingbi.history.Krita') as app,patch('tingbi.history.History') as history:
            app.instance.return_value.activeDocument.return_value=object()
            manager._complete(-1,doc)
        history.assert_not_called();doc.setActiveNode.assert_not_called()
