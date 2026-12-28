# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""Published dimensions, sections and weights of the Golden Gate Bridge.

Sizes are written in feet, inches and kips, as in the sources, so that they can
be compared with them. The sources are:

- "Report": The Golden Gate Bridge, report of the Chief Engineer, 1937, with
  Plates I to XII and the sheets SI and SII of the bottom bracing of 1954.
- "1990": Golden Gate Bridge Seismic Evaluation, T. Y. Lin International, 1990.
- "Deck": R. Wolchuk, Applications of orthotropic decks in bridge
  rehabilitation, Engineering Journal, AISC, 1987.
"""

from __future__ import annotations

from femora.tools.bridges.members import BeamSection

FT = 0.3048
IN = 0.0254
KIP = 0.45359237  # tonnes that weigh one kip
KIP_PER_FT = KIP / FT  # tonnes per meter

# Main dimensions (Report, Plate I and pages 79-80).
MAIN_SPAN, SIDE_SPAN = 4200.0 * FT, 1125.41 * FT
PANEL, FIRST_PANEL, MAIN_PANELS, SIDE_PANELS = 25.0 * FT, 28.026 * FT, 166, 44  # the first one starts at a tower
CABLE_SPACING = 90.0 * FT
CABLE_AT_TOWER, CABLE_AT_MIDSPAN = 746.0 * FT, 276.0 * FT
ROAD_AT_MIDSPAN, ROAD_AT_PYLON = 266.70 * FT, 218.07 * FT
TRUSS_DEPTH = 25.0 * FT
ROAD_TO_CHORD = {"side": 37.0 * IN, "main": 39.375 * IN}  # Plate X

# Cables and hangers (Report, pages 87 and 112).
CABLE_AREA, HANGER_AREA = 832.0 * IN**2, 4.0 * 3.42 * IN**2
CABLE_MASS = 3.05 * KIP_PER_FT  # with bands and wrapping, so that cable and hangers weigh 3,330 lb per foot of bridge
ROPE_E = 1.38e8

# Cable ends: tie-down at the pylons (Plate IV) and anchorages, as distance beyond the deck and elevation.
TIE_DOWN = (12.55 * FT, 218.5 * FT)
TIE_DOWN_FOOT = 190.93 * FT
TIE_DOWN_AREA = 12.0 * 3.42 * IN**2
ANCHORAGES = ((583.0 * FT, 40.0 * FT), (215.0 * FT, 152.7 * FT))

# Links that carry the ends of the trusses (Plate XII).
LINK_AREA, LINK_LENGTH, LINK_FOOT_AT_PYLON = 80.0 * IN**2, 25.0 * FT, 162.95 * FT
STOP_GAPS = (18.0 * IN, 21.0 * IN)  # toward the tower and away from it

# Towers (Report, page 95, Figure 4), elevations from the base up.
TOWER_BASE = 44.67 * FT
LOWER_STRUTS = (76.33 * FT, 157.67 * FT, 239.0 * FT)
PORTAL_STRUTS = (  # section of the shafts there, bottom, top, panels
    ("E", 362.0 * FT, 392.0 * FT, 2),
    ("D", 492.0 * FT, 522.0 * FT, 2),
    ("B", 606.0 * FT, 628.0 * FT, 3),
    ("A", 705.0 * FT, 727.0 * FT, 3),
)
BETWEEN_STRUTS = (300.5 * FT, 442.0 * FT)
LOWER_WORK_POINT = 35.583 * FT  # 113 in inside the center of a shaft
TOWER_MASS = 2.0 * 22260.0 * KIP

# Shafts: half of the rows of 42 in cells of each section, center row first (Plate VI).
CELLS = {
    "base": (15, 15, 15, 9, 5), "E": (13, 13, 7, 3), "D": (11, 11, 5, 3), "C": (9, 9, 5), "B": (9, 9, 3), "A": (7, 7)
}
SHAFTS = (  # section and the elevation of its top
    ("base", 76.33 * FT), ("E", 392.0 * FT), ("D", 522.0 * FT), ("C", 564.0 * FT), ("B", 628.0 * FT), ("A", 746.0 * FT)
)
PUBLISHED_AREA = {"base": 12391.0 * IN**2, "A": 3659.0 * IN**2}

# Areas of rolled angles in square inches, by legs and thickness in sixteenths.
L = {
    (8, 8, 12): 11.44, (8, 8, 11): 10.53, (8, 8, 10): 9.61, (8, 6, 10): 8.36, (7, 4, 9): 5.87, (7, 4, 8): 5.25,
    (8, 8, 8): 7.75, (7, 4, 7): 4.62, (7, 4, 6): 3.98, (6, 6, 11): 7.78, (6, 6, 10): 7.11, (6, 6, 6): 4.36,
    (4, 4, 7): 3.31,
}


def shaft(name: str) -> BeamSection:
    """Return the section of a tower shaft from its cells.

    Args:
        name: Letter of the section on Plate VI, or ``"base"``.

    Returns:
        Section in meters, with ``Iy`` along the bridge. Where the report
        gives the gross area, the plates are thickened to match it.
    """
    size, web = 42.0, 15.0 / 16.0 if name == "base" else 7.0 / 8.0
    half = CELLS[name]
    rows = {sign * row: count for row, count in enumerate(half) for sign in (-1, 1)}
    plates, angles = [], []
    last = len(half) - 1
    for row in range(-last - 1, last + 1):
        count = max(rows.get(row, 0), rows.get(row + 1, 0))
        plates.append((web, count * size, (row + 0.5) * size, 0.0))
    for row, count in rows.items():
        for k in range(count + 1):
            plates.append((size, web, row * size, (k - 0.5 * count) * size))
        for k in range(count):
            along = (k - 0.5 * (count - 1)) * size
            angles += [
                (L[8, 8, 10], row * size + a * 18.8, along + b * 18.8) for a in (-1, 1) for b in (-1, 1)
            ]
    section = BeamSection.built_up(plates, angles, J=1.0, unit=IN)
    # The report (page 101) puts the torsion stiffness near half of that of a round section.
    section = BeamSection(section.area, section.Iy, section.Iz, 0.5 * (section.Iy + section.Iz))
    published = PUBLISHED_AREA.get(name)
    return section if published is None else section.scaled(published / section.area)


def shaft_width(name: str) -> float:
    """Return the distance from the center of a shaft to its face.

    Args:
        name: Letter of the section.

    Returns:
        Half-width across the bridge.
    """
    return (len(CELLS[name]) - 0.5) * 42.0 * IN


def boxed(webs: float, height: float, angle: float, width: float) -> BeamSection:
    """Return the section of a strut member with webs in two planes and eight angles.

    Args:
        webs: Total thickness of the webs, in inches.
        height: Height of the webs, in inches.
        angle: Area of one angle, in square inches.
        width: Distance between the two planes, in inches.

    Returns:
        Section in meters.
    """
    plates = [(0.5 * webs, height, side * 0.5 * width, 0.0) for side in (-1, 1)]
    corners = [(2.0 * angle, a * 0.5 * width, b * (0.5 * height - 2.2)) for a in (-1, 1) for b in (-1, 1)]
    return BeamSection.built_up(plates, corners, unit=IN)


def laced(area: float, height: float, width: float) -> BeamSection:
    """Return the section of a laced member with its area in four corners.

    Args:
        area: Total area, in square inches.
        height: Distance between the angles in height, in inches.
        width: Distance between them in width, in inches.

    Returns:
        Section in meters.
    """
    corners = [(0.25 * area, 0.5 * a * width, 0.5 * b * height) for a in (-1, 1) for b in (-1, 1)]
    return BeamSection.built_up([], corners, J=0.05 * area, unit=IN)


def chord(area: float, depth: float) -> BeamSection:
    """Return a chord of the stiffening trusses.

    Args:
        area: Total area, in square inches.
        depth: Depth of its webs, in inches.

    Returns:
        Section in meters: a cover plate, two webs and four angles.
    """
    webs = 2.0 * depth * 0.875
    corner = 0.25 * (area - 18.75 - webs)
    plates = [(30.0, 0.625, 0.0, 0.5 * depth + 0.3)] + [(0.875, depth, side * 14.0, 0.0) for side in (-1, 1)]
    corners = [(corner, a * 11.7, b * (0.5 * depth - 2.3)) for a in (-1, 1) for b in (-1, 1)]
    return BeamSection.built_up(plates, corners, unit=IN)


# Members of the suspended structure (Plates X and XI, sheets SI and SII).
CHORDS = {  # area of the top and bottom chord in square inches, from the end of a span to its middle
    "main": ((0.125, 124.0, 115.0), (0.375, 145.5, 132.0), (0.5, 124.0, 115.0)),
    "side": ((0.25, 82.0, 78.0), (0.5, 91.2, 88.2)),
}
CHORD_DEPTH = {"main": 36.0, "side": 24.0}
DIAGONAL = BeamSection.built_up(  # two channels C18x51.9
    [], [(7.625, side * 14.0, up * 6.41) for side in (-1, 1) for up in (-1, 1)], J=5.6, unit=IN)
POST_AT_HANGER = BeamSection.built_up(
    [(32.0, 0.375, 0.0, 0.0)], [(L[7, 4, 8], a * 15.0, b * 2.5) for a in (-1, 1) for b in (-1, 1)], unit=IN)
POST = BeamSection.built_up(
    [(32.0, 0.5, 0.0, 0.0)], [(L[7, 4, 9], a * 15.0, b * 2.5) for a in (-1, 1) for b in (-1, 1)], unit=IN)
FLOOR_BEAM = BeamSection.built_up(
    [(0.5, 102.0, 0.0, 0.0), (20.0, 1.0, 0.0, 51.75), (20.0, 0.9375, 0.0, -51.72)],
    [(L[8, 8, 10], a * 2.5, b * 49.0) for a in (-1, 1) for b in (-1, 1)], unit=IN)
FLOOR_BEAM_END = BeamSection.built_up(
    [(0.5, 102.0, 0.0, 0.0), (20.0, 0.5, 0.0, 51.5)],
    [(L[8, 8, 10], a * 2.5, b * 49.0) for a in (-1, 1) for b in (-1, 1)], unit=IN)
KNEE_BRACE = laced(2.0 * 7.35, 12.0, 12.0)
CENTER_STRUT = laced(4.0 * L[6, 6, 6], 33.0, 10.0)
TOP_BRACING = {  # bars that end at the pin of a tower or pylon, and the other ones
    "main": (laced(8.0 * L[8, 8, 8], 24.0, 24.0), laced(25.0, 24.0, 10.0)),
    "side": (laced(4.0 * L[8, 8, 8], 24.0, 16.0), laced(20.5, 24.0, 10.0)),
}
BOTTOM_BRACING = laced(4.0 * L[4, 4, 7], 24.0, 10.0)
BOTTOM_STRUT = laced(4.0 * L[7, 4, 7], 44.0, 8.0)
TRACK_GIRDER = laced(4.0 * L[7, 4, 6], 44.0, 8.0)
TRACK_HANGER = laced(11.8, 6.0, 8.0)
CROSS_FRAME = laced(2.0 * 9.97, 12.0, 12.0)
WINDLOCK_BRACE = laced(8.0 * L[8, 8, 8], 19.0, 24.0)
WINDLOCK_FOOT = (9.7 * FT, 30.3 * FT)  # where the braces of a tower's joints meet a shaft, from the tower's middle
WINDLOCK_AT_TOWER = 25.448 * FT  # from the middle of a tower to the pins of both spans

# Struts of the towers (Plates VII to IX): webs in two planes 10 ft apart, and eight angles.
STRUTS = {
    "large": {
        "chord": boxed(5.5, 36.0, L[8, 8, 12], 120.0),
        "diagonal": boxed(4.0, 36.0, L[8, 8, 12], 120.0),
        "post": boxed(2.75, 34.0, L[8, 8, 10], 120.0),
    },
    "small": {
        "chord": boxed(4.75, 28.0, L[6, 6, 11], 120.0),
        "diagonal": boxed(2.5, 24.0, L[6, 6, 10], 120.0),
        "post": boxed(2.0, 22.0, L[6, 6, 10], 120.0),
    },
}
LOWER_STRUT = boxed(2.0, 102.0, L[8, 8, 10], 160.0)

# Places across the floor.
KNEE = 30.0 * FT  # knee braces and track hangers meet the floor beams here
BEAM_MIDDLE = 3.84 * FT  # from the axis of the top chords down to the middle of the floor beams (Plate XI)
TRACK = 22.5 * FT  # tracks, and the crossings of the bracing with every second floor beam
UNIT = 14.25 * FT  # joints between the units of the steel deck
FLOOR_POINTS = (-0.5 * CABLE_SPACING, -KNEE, -UNIT, 0.0, UNIT, KNEE, 0.5 * CABLE_SPACING)

# Roadway: half-width, plate (E, nu, thickness) with its mass per area, ribs or stringers and their number.
ROAD_NOW = (  # Deck: 5/8 in plate with trapezoidal ribs of 11 in and 2 1/4 in of asphalt
    31.0 * FT, (2.0e8, 0.3, 0.625 * IN), 0.0536 * KIP / FT**2,
    BeamSection(11.2 * IN**2, 577.0 * IN**4, 280.0 * IN**4, 500.0 * IN**4), 26.0,
)
ROAD_1937 = (  # Report, page 87: 7 in of concrete on stringers 24B73.5
    30.0 * FT, (2.1e7, 0.2, 7.0 * IN), 6.47 * KIP_PER_FT / (60.0 * FT),
    BeamSection(21.6 * IN**2, 1950.0 * IN**4, 58.0 * IN**4, 2.0 * IN**4), 14.0,
)
ROAD_ABOVE_BEAMS, DECK_JOINT = 0.2 * FT, 0.75 * IN  # below the crown, and the gap between deck units

# Dead load per length of bridge, without the cables.
LOAD_1937 = {"main": 14.63 * KIP_PER_FT, "side": 14.83 * KIP_PER_FT}  # Report, page 87
LOAD_NOW = {"main": 13.3 * KIP_PER_FT, "side": 12.5 * KIP_PER_FT}  # 1990, Table 5.1
TRUSS_LOAD, TOP_BRACING_LOAD, BOTTOM_BRACING_LOAD = 3.33 * KIP_PER_FT, 0.60 * KIP_PER_FT, 1.40 * KIP_PER_FT
FLOOR_BEAM_LOAD = 46.0 / 25.0 * KIP_PER_FT  # one beam of 46 kips every 25 ft
