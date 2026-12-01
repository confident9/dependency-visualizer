"""Модуль визуализации графа зависимостей в формате Graphviz DOT и SVG."""

import os
import shutil
import subprocess
from typing import Optional

from src.graph import DependencyGraph

SUCCESS_CODE = 0


class VisualizerError(Exception):
    """Исключение при ошибках генерации или рендеринга графа."""


def generate_dot(graph: DependencyGraph) -> str:
    """Формирует текстовое описание графа на языке диаграмм Graphviz.

    Args:
        graph: Граф зависимостей.

    Returns:
        Строка с описанием графа на языке DOT.
    """
    lines = [
        "digraph dependencies {",
        "    rankdir=TB;",
        '    node [shape=box, style="rounded,filled", fillcolor="#e8f0fe"];',
    ]
    if graph.root in graph.nodes:
        lines.append(
            f'    "{graph.root}" [fillcolor="#a8d5e5", '
            'style="rounded,filled,bold"];'
        )
    for node in sorted(graph.nodes):
        if node != graph.root:
            lines.append(f'    "{node}";')
    for src in sorted(graph.adjacency.keys()):
        for dst in sorted(graph.adjacency[src]):
            if (src, dst) in graph.cycles:
                lines.append(
                    f'    "{src}" -> "{dst}" '
                    '[color="red", style="dashed", label="cycle"];'
                )
            else:
                lines.append(f'    "{src}" -> "{dst}";')
    lines.append("}")
    return "\n".join(lines)


def _render_svg_via_dot(dot_text: str, svg_path: str) -> None:
    """Рендерит SVG-изображение из DOT-текста с помощью Graphviz dot."""
    dot_bin = shutil.which("dot")
    if not dot_bin:
        raise VisualizerError(
            "Утилита Graphviz 'dot' не найдена в системе."
        )
    res = subprocess.run(
        [dot_bin, "-Tsvg", "-o", svg_path],
        input=dot_text,
        capture_output=True,
        text=True,
    )
    if res.returncode != SUCCESS_CODE:
        raise VisualizerError(
            f"Ошибка Graphviz dot: {res.stderr.strip()}"
        )


def export_graph(
    graph: DependencyGraph,
    output_svg_path: str,
    dot_output_path: Optional[str] = None,
) -> str:
    """Сохраняет описание графа в DOT и рендерит SVG через Graphviz.

    Args:
        graph: Граф зависимостей.
        output_svg_path: Путь для сохранения SVG файла.
        dot_output_path: Опциональный путь для сохранения DOT файла.

    Returns:
        Сообщение о результате сохранения графа.
    """
    dot_text = generate_dot(graph)
    if dot_output_path:
        out_dir = os.path.dirname(dot_output_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(dot_output_path, "w", encoding="utf-8") as file:
            file.write(dot_text)
    svg_dir = os.path.dirname(output_svg_path)
    if svg_dir:
        os.makedirs(svg_dir, exist_ok=True)
    _render_svg_via_dot(dot_text, output_svg_path)
    return f"Граф сохранен через Graphviz dot: {output_svg_path}"
