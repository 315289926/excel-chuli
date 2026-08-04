from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any
from uuid import uuid4

from wanxiang_table import __version__
from wanxiang_table.core.exceptions import WorkflowError, WorkflowValidationError
from wanxiang_table.core.models import EdgeSpec, NodeSpec


SCHEMA_VERSION = 1


class Workflow:
    def __init__(self, nodes: list[NodeSpec] | None = None, edges: list[EdgeSpec] | None = None) -> None:
        self.nodes = list(nodes or [])
        self.edges = list(edges or [])

    def add_node(self, node: NodeSpec) -> None:
        if any(existing.id == node.id for existing in self.nodes):
            raise WorkflowValidationError(f"节点 ID 重复：{node.id}")
        self.nodes.append(node)

    def remove_node(self, node_id: str) -> None:
        self.nodes = [node for node in self.nodes if node.id != node_id]
        self.edges = [edge for edge in self.edges if node_id not in (edge.source, edge.target)]

    def add_edge(
        self,
        source: str,
        target: str,
        edge_id: str | None = None,
        source_port: str = "out",
        target_port: str = "in",
    ) -> EdgeSpec:
        edge = EdgeSpec(edge_id or f"edge-{uuid4().hex[:8]}", source, target, source_port, target_port)
        candidate = Workflow(self.nodes, [*self.edges, edge])
        candidate.validate_edges()
        self.edges.append(edge)
        return edge

    def node(self, node_id: str) -> NodeSpec:
        try:
            return next(node for node in self.nodes if node.id == node_id)
        except StopIteration as exc:
            raise WorkflowValidationError(f"节点不存在：{node_id}") from exc

    def predecessors(self, node_id: str) -> list[str]:
        return [edge.source for edge in self.edges if edge.target == node_id]

    def incoming_edges(self, node_id: str) -> list[EdgeSpec]:
        return [edge for edge in self.edges if edge.target == node_id]

    def validate_edges(self) -> None:
        node_ids = {node.id for node in self.nodes}
        if len(node_ids) != len(self.nodes):
            raise WorkflowValidationError("节点 ID 必须唯一")
        edge_ids: set[str] = set()
        pairs: set[tuple[str, str]] = set()
        incoming: set[tuple[str, str]] = set()
        for edge in self.edges:
            if edge.id in edge_ids:
                raise WorkflowValidationError(f"连线 ID 重复：{edge.id}")
            edge_ids.add(edge.id)
            if edge.source not in node_ids or edge.target not in node_ids:
                raise WorkflowValidationError(f"连线 {edge.id} 引用了不存在的节点")
            if edge.source_port != "out" or not edge.target_port.strip():
                raise WorkflowValidationError("连线端口方向必须是 out → in（目标端口可为具体输入端口）")
            if edge.source == edge.target:
                raise WorkflowValidationError("不允许节点连接自身")
            if (edge.source, edge.target) in pairs:
                raise WorkflowValidationError("不允许重复连线")
            pairs.add((edge.source, edge.target))
            incoming_key = (edge.target, edge.target_port)
            if incoming_key in incoming:
                raise WorkflowValidationError("每个输入端口只能连接一次")
            incoming.add(incoming_key)
        self.topological_order()

    def topological_order(self) -> list[str]:
        node_ids = [node.id for node in self.nodes]
        indegree = {node_id: 0 for node_id in node_ids}
        outgoing = {node_id: [] for node_id in node_ids}
        for edge in self.edges:
            if edge.source in outgoing and edge.target in indegree:
                outgoing[edge.source].append(edge.target)
                indegree[edge.target] += 1
        ready = [node_id for node_id in node_ids if indegree[node_id] == 0]
        ordered: list[str] = []
        while ready:
            node_id = ready.pop(0)
            ordered.append(node_id)
            for target in outgoing[node_id]:
                indegree[target] -= 1
                if indegree[target] == 0:
                    ready.append(target)
        if len(ordered) != len(node_ids):
            raise WorkflowValidationError("工作流中存在环路")
        return ordered

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "app_version": __version__,
            "nodes": [node.to_dict() for node in self.nodes],
            "edges": [edge.to_dict() for edge in self.edges],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Workflow":
        if value.get("schema_version") != SCHEMA_VERSION:
            raise WorkflowValidationError("不支持的工作流版本")
        try:
            workflow = cls(
                [NodeSpec.from_dict(node) for node in value.get("nodes", [])],
                [EdgeSpec.from_dict(edge) for edge in value.get("edges", [])],
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise WorkflowValidationError("工作流 JSON 结构无效") from exc
        workflow.validate_edges()
        return workflow

    def save(self, path: str | Path) -> None:
        destination = Path(path)
        payload = json.dumps(self.to_dict(), ensure_ascii=False, indent=2)
        temporary: str | None = None
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                "w", encoding="utf-8", dir=destination.parent, delete=False, suffix=".tmp"
            ) as stream:
                temporary = stream.name
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, destination)
        except OSError as exc:
            if temporary:
                Path(temporary).unlink(missing_ok=True)
            raise WorkflowError(f"无法保存工作流：{exc}") from exc

    @classmethod
    def load(cls, path: str | Path) -> "Workflow":
        try:
            value = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise WorkflowError(f"无法读取工作流：{exc}") from exc
        if not isinstance(value, dict):
            raise WorkflowValidationError("工作流根节点必须是对象")
        return cls.from_dict(value)
