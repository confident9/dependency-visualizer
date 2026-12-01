"""Тесты для модуля визуализации графа зависимостей (Этап 5)."""

import os
import tempfile
import unittest
from unittest.mock import patch

from src.graph import DependencyGraph
from src.visualizer import VisualizerError, export_graph, generate_dot

EMPTY_SIZE = 0


def _make_sample_graph() -> DependencyGraph:
    """Создает тестовый граф для проверок."""
    graph = DependencyGraph(root="A")
    graph.add_edge("A", "B")
    graph.add_edge("B", "C")
    graph.add_edge("C", "A")
    graph.add_cycle("C", "A")
    return graph


class TestVisualizer(unittest.TestCase):
    """Набор тестов для генератора Graphviz DOT и экспорта SVG."""

    def test_generate_dot_structure(self) -> None:
        """Проверяет общую структуру сгенерированного DOT файла."""
        graph = _make_sample_graph()
        dot = generate_dot(graph)
        self.assertIn("digraph dependencies {", dot)
        self.assertIn('"A" [fillcolor="#a8d5e5"', dot)
        self.assertIn('"A" -> "B";', dot)
        self.assertIn('"B" -> "C";', dot)
        self.assertIn('color="red"', dot)
        self.assertIn('style="dashed"', dot)
        self.assertIn('label="cycle"', dot)

    def test_export_graph_creates_files(self) -> None:
        """Проверяет создание файлов DOT и SVG через Graphviz dot."""
        graph = _make_sample_graph()
        with tempfile.TemporaryDirectory() as tmp_dir:
            dot_path = os.path.join(tmp_dir, "graph.dot")
            svg_path = os.path.join(tmp_dir, "graph.svg")
            msg = export_graph(graph, svg_path, dot_path)
            self.assertIn("Graphviz dot", msg)
            self.assertTrue(os.path.exists(dot_path))
            self.assertTrue(os.path.exists(svg_path))
            self.assertGreater(os.path.getsize(dot_path), EMPTY_SIZE)
            self.assertGreater(os.path.getsize(svg_path), EMPTY_SIZE)
            with open(svg_path, "r", encoding="utf-8") as file:
                svg_content = file.read()
                self.assertIn("<svg", svg_content)
                self.assertIn("</svg>", svg_content)

    def test_missing_dot_raises_error(self) -> None:
        """Проверяет ошибку при отсутствии утилиты Graphviz dot."""
        graph = _make_sample_graph()
        with tempfile.TemporaryDirectory() as tmp_dir:
            svg_path = os.path.join(tmp_dir, "graph.svg")
            with patch("shutil.which", return_value=None):
                with self.assertRaises(VisualizerError):
                    export_graph(graph, svg_path)


if __name__ == "__main__":
    unittest.main()
