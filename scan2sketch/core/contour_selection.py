"""Dependency-free selection helpers for lasso and rectangular contour tools."""


def point_in_polygon(point, polygon):
    x, y = point
    inside = False
    previous = polygon[-1]
    for current in polygon:
        x0, y0 = previous
        x1, y1 = current
        if ((y0 > y) != (y1 > y)) and (
            x < (x1 - x0) * (y - y0) / (y1 - y0) + x0
        ):
            inside = not inside
        previous = current
    return inside


def largest_cyclic_selection(indices, count):
    selected = set(indices)
    if not selected or count <= 0:
        return []
    runs = []
    visited = set()
    starts = [
        index for index in selected
        if (index - 1) % count not in selected
    ]
    if not starts:
        return sorted(selected)
    for start in starts:
        run = []
        current = start
        while current in selected and current not in visited:
            visited.add(current)
            run.append(current)
            current = (current + 1) % count
        runs.append(run)
    return max(runs, key=len) if runs else []
