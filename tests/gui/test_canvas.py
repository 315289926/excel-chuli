from PySide6.QtCore import QPointF, Qt
from PySide6.QtWidgets import QMessageBox

import pandas as pd

from wanxiang_table.canvas.scene import CanvasScene
from wanxiang_table.core.context import ExecutionContext
from wanxiang_table.core.events import RunStatus
from wanxiang_table.core.executor import ExecutionReport
from wanxiang_table.core.workflow import Workflow
from wanxiang_table.ui.main_window import MainWindow
from wanxiang_table.ui.dialogs import NodeConfigDialog
from wanxiang_table.ui.preview import DataFrameTableModel
from wanxiang_table.ui.toolbox import Toolbox
from wanxiang_table.operators.definitions import definition_for


def test_canvas_adds_nodes_and_edge(qtbot) -> None:  # type: ignore[no-untyped-def]
    scene = CanvasScene(Workflow())
    source = scene.add_node("input.xlsx", QPointF(0, 0))
    target = scene.add_node("filter.equals", QPointF(250, 0))

    scene.pending_port = scene.node_items[source.id].output_port
    scene.port_clicked(scene.node_items[target.id].input_port)

    assert len(scene.workflow.nodes) == 2
    assert len(scene.workflow.edges) == 1
    assert len(scene.edge_items) == 1


def test_canvas_shows_connection_preview_and_supports_join_ports(qtbot) -> None:  # type: ignore[no-untyped-def]
    scene = CanvasScene(Workflow())
    source = scene.add_node("input.xlsx", QPointF(0, 0))
    join = scene.add_node("join.left", QPointF(250, 0))
    output = scene.node_items[source.id].output_port
    right_port = scene.node_items[join.id].input_ports["right"]

    scene.port_clicked(output)
    assert scene.preview_edge is not None
    initial_target = scene.preview_edge.path().elementAt(3)
    scene.port_mouse_moved(QPointF(500, 180))
    moved_target = scene.preview_edge.path().elementAt(3)
    assert moved_target.x != initial_target.x or moved_target.y != initial_target.y

    scene.port_clicked(right_port)
    assert scene.preview_edge is None
    assert scene.workflow.edges[0].target_port == "right"


def test_loading_workflow_replaces_scene_items(qtbot) -> None:  # type: ignore[no-untyped-def]
    scene = CanvasScene(Workflow())
    scene.add_node("input.xlsx", QPointF(0, 0))

    scene.load_workflow(Workflow())

    assert scene.node_items == {}
    assert scene.items() == []


def test_toolbox_exposes_all_cleaning_operators(qtbot) -> None:  # type: ignore[no-untyped-def]
    toolbox = Toolbox()
    qtbot.addWidget(toolbox)
    types = {
        toolbox.list.item(index).data(256)
        for index in range(toolbox.list.count())
        if toolbox.list.item(index).data(256)
    }

    assert len([type_name for type_name in types if type_name.startswith("clean.")]) == 16


def test_toolbox_uses_model_categories_and_names(qtbot) -> None:  # type: ignore[no-untyped-def]
    toolbox = Toolbox()
    qtbot.addWidget(toolbox)
    types = {
        toolbox.list.item(index).data(256)
        for index in range(toolbox.list.count())
        if toolbox.list.item(index).data(256)
    }
    assert {"sort", "compute", "join.left", "aggregate"}.issubset(types)
    assert definition_for("join.left").name == "左连接"
    assert definition_for("aggregate").name == "数据聚合"
    assert definition_for("clean.modify_columns").name == "字段调整"


def test_operator_dialog_defaults_to_visual_form(qtbot) -> None:  # type: ignore[no-untyped-def]
    from wanxiang_table.data.table_data import TableData
    from wanxiang_table.core.models import NodeSpec

    dialog = NodeConfigDialog(NodeSpec("sort", "sort", config={"sorts": [{"column": "金额", "order": "desc"}]}), input_data=TableData(pd.DataFrame({"金额": [1], "人员": ["A"]})))
    qtbot.addWidget(dialog)
    assert dialog.config_tabs is not None
    assert dialog.config_tabs.currentIndex() == 0
    assert dialog.editor is not None
    table = dialog.visual_rows["sorts"]
    assert table.cellWidget(0, 0).currentText() == "金额"
    assert dialog._collect_config()["sorts"] == [{"column": "金额", "order": "desc"}]


def test_left_join_dialog_uses_columns_from_connected_input_ports(qtbot) -> None:  # type: ignore[no-untyped-def]
    from wanxiang_table.core.models import NodeSpec
    from wanxiang_table.data.table_data import TableData

    dialog = NodeConfigDialog(
        NodeSpec("join", "join.left", config={"left_key": "订单号", "right_key": "客户ID"}),
        input_data={
            "left": TableData(pd.DataFrame({"订单号": [1], "客户ID": [2]})),
            "right": TableData(pd.DataFrame({"客户ID": [2], "等级": ["银"]})),
        },
    )
    qtbot.addWidget(dialog)

    assert dialog.visual_fields["left_key"].currentText() == "订单号"
    assert dialog.visual_fields["right_key"].currentText() == "客户ID"
    assert "right_path" not in dialog.fields


def test_left_join_dialog_loads_right_workbook_sheets(qtbot, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from wanxiang_table.core.models import NodeSpec

    right = tmp_path / "right.xlsx"
    with pd.ExcelWriter(right, engine="openpyxl") as writer:
        pd.DataFrame({"客户ID": [1]}).to_excel(writer, sheet_name="客户信息", index=False)
    dialog = NodeConfigDialog(NodeSpec("join", "join.left", config={"right_path": str(right)}))
    qtbot.addWidget(dialog)
    sheet = dialog.visual_fields["right_sheet"]
    assert sheet.count() == 1
    assert sheet.currentText() == "客户信息"
    assert dialog.visual_fields["right_key"].currentText() == "客户ID"
    dialog.fields["right_path"].setText(str(right))
    assert dialog._collect_config()["right_sheet"] == "客户信息"


def test_advanced_json_remains_compatible(qtbot) -> None:  # type: ignore[no-untyped-def]
    from wanxiang_table.core.models import NodeSpec

    dialog = NodeConfigDialog(NodeSpec("f", "clean.filter", config={"group": {"logic": "AND", "conditions": []}, "mode": "keep"}))
    qtbot.addWidget(dialog)
    dialog.editor.setPlainText('{"group":{"logic":"OR","conditions":[{"field":"状态","operator":"=","value":"完成"}]},"mode":"keep"}')
    assert dialog._collect_config()["group"]["logic"] == "OR"


def test_complex_legacy_config_opens_in_advanced_tab_without_rewrite(qtbot) -> None:  # type: ignore[no-untyped-def]
    from wanxiang_table.core.models import NodeSpec

    config = {"group": {"logic": "OR", "conditions": [{"conditions": [{"field": "状态", "operator": "=", "value": "完成"}]}]}, "mode": "keep"}
    dialog = NodeConfigDialog(NodeSpec("f", "clean.filter", config=config))
    qtbot.addWidget(dialog)
    assert dialog.config_tabs.currentIndex() == 1
    assert dialog._collect_config()["group"] == config["group"]


def test_visual_and_advanced_tabs_sync_in_both_directions(qtbot) -> None:  # type: ignore[no-untyped-def]
    from wanxiang_table.core.models import NodeSpec

    dialog = NodeConfigDialog(NodeSpec("s", "sort", config={"sorts": [{"column": "金额", "order": "asc"}]}))
    qtbot.addWidget(dialog)
    dialog.visual_rows["sorts"].cellWidget(0, 1).setCurrentIndex(1)
    dialog.config_tabs.setCurrentIndex(1)
    assert dialog._collect_config()["sorts"][0]["order"] == "desc"
    dialog.editor.setPlainText('{"sorts":[{"column":"金额","order":"asc"}]}')
    dialog.config_tabs.setCurrentIndex(0)
    assert dialog._collect_config()["sorts"][0]["order"] == "asc"


def test_copy_disable_delete_and_undo_round_trip(qtbot) -> None:  # type: ignore[no-untyped-def]
    window = MainWindow()
    qtbot.addWidget(window)
    node = window.scene.add_node("clean.select_columns", QPointF(0, 0))
    window.scene.node_items[node.id].setSelected(True)

    window.copy_selected()
    assert len(window.controller.workflow.nodes) == 2

    first_id = window.controller.workflow.nodes[0].id
    window.scene.node_items[first_id].setSelected(True)
    window.toggle_selected()
    assert window.controller.workflow.node(first_id).config["_enabled"] is False
    window.undo()
    assert window.controller.workflow.node(first_id).config.get("_enabled", True) is True

    window.scene.node_items[first_id].setSelected(True)
    window.delete_selected()
    assert len(window.controller.workflow.nodes) == 1
    window.undo()
    assert len(window.controller.workflow.nodes) == 2


def test_preview_renders_array_and_object_cells() -> None:
    model = DataFrameTableModel()
    model.set_frame(pd.DataFrame({"value": [[1, 2], {"a": 1}]}))

    assert model.data(model.index(0, 0), Qt.ItemDataRole.DisplayRole) == "[1, 2]"
    assert model.data(model.index(1, 0), Qt.ItemDataRole.DisplayRole) == "{'a': 1}"


def test_run_current_export_requires_overwrite_confirmation(qtbot, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    output = tmp_path / "existing.xlsx"
    output.write_bytes(b"original")
    window = MainWindow()
    qtbot.addWidget(window)
    node = window.scene.add_node("export.xlsx", QPointF(0, 0))
    node.config["path"] = str(output)
    called = False

    def should_not_run(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        nonlocal called
        called = True
        return None

    monkeypatch.setattr(window.controller, "run_until", should_not_run)
    monkeypatch.setattr(QMessageBox, "question", lambda *_args, **_kwargs: QMessageBox.StandardButton.No)

    assert window._run_current(node.id) is None
    assert called is False
    assert output.read_bytes() == b"original"


def test_apply_then_cancel_invalidates_old_result(qtbot, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    window = MainWindow()
    qtbot.addWidget(window)
    node = window.scene.add_node("clean.string", QPointF(0, 0))
    node.config.update({"field": "name", "rules": [{"operation": "trim"}]})
    context = ExecutionContext()
    context.operator_results[node.id] = object()  # type: ignore[assignment]
    context.results[node.id] = object()  # type: ignore[assignment]
    context.status[node.id] = RunStatus.SUCCESS
    window.controller.last_report = ExecutionReport(RunStatus.SUCCESS, context, 0)

    class ApplyThenCancel:
        def __init__(self, target, *_args, **_kwargs) -> None:  # type: ignore[no-untyped-def]
            self.target = target

        def exec(self) -> int:
            self.target.config["field"] = "changed"
            return 0

    monkeypatch.setattr("wanxiang_table.ui.main_window.NodeConfigDialog", ApplyThenCancel)

    window._edit_node(node.id)

    assert window.controller.operator_result(node.id) is None
    assert node.config["field"] == "changed"


def test_input_dialog_populates_sheet_combo_after_file_selection(qtbot, tmp_path) -> None:  # type: ignore[no-untyped-def]
    source = tmp_path / "source.xlsx"
    with pd.ExcelWriter(source, engine="openpyxl") as writer:
        pd.DataFrame({"值": [1]}).to_excel(writer, sheet_name="数据", index=False)
        pd.DataFrame({"值": [2]}).to_excel(writer, sheet_name="明细", index=False)
    second = tmp_path / "second.xlsx"
    with pd.ExcelWriter(second, engine="openpyxl") as writer:
        pd.DataFrame({"值": [3]}).to_excel(writer, sheet_name="新表", index=False)
    from wanxiang_table.core.models import NodeSpec

    dialog = NodeConfigDialog(NodeSpec("input", "input.xlsx", config={"path": str(source), "sheet": "Sheet1", "header_row": 1}))
    qtbot.addWidget(dialog)
    sheet = dialog.fields["sheet"]

    assert sheet.count() == 2
    assert [sheet.itemText(index) for index in range(sheet.count())] == ["数据", "明细"]
    assert sheet.currentText() == "数据"

    sheet.setCurrentText("明细")
    dialog.restore_defaults()
    assert sheet.count() == 0

    dialog.fields["path"].setText(str(second))
    assert dialog._collect_config()["sheet"] == "新表"
