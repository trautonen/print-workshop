import shapely
from conftest import import_render

section_drawing_module = import_render("section_drawing")


def test_the_number_of_a_narrow_gap_stays_clear_of_the_long_edges_it_measures():
    edges = [shapely.LineString([(x, 0), (x, 1000)]) for x in (700, 730)]

    box = section_drawing_module.place_number((110, 30), ((700.0, 500.0), (730.0, 500.0)), edges, (1440, 1000))

    assert shapely.box(0, 0, 1440, 1000).covers(shapely.box(*box))
    assert not any(shapely.box(*box).intersects(edge) for edge in edges)
