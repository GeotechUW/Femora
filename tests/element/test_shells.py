# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""The shell elements."""

import pytest

from femora.core.model import Model


def _model():
    model = Model()
    section = model.section.shell.elastic_membrane_plate(user_name="wall", E=3.0e7, nu=0.2, h=0.25, rho=2.4)
    return model, section


@pytest.mark.parametrize(
    "kind, command, nodes", [("four_node", "ASDShellQ4", [1, 2, 3, 4]), ("three_node", "ASDShellT3", [1, 2, 3])]
)
def test_the_tcl_command(kind, command, nodes):
    model, section = _model()
    shell = getattr(model.element.shell, kind)(ndof=6, section=section)
    text = " ".join(map(str, nodes))
    assert shell.get_section() is section and shell.get_ndof() == 6 and shell.local_axis is None
    assert shell.to_tcl(9, nodes) == f"element {command} 9 {text} 1"
    turned = getattr(model.element.shell, kind)(ndof=6, section="wall", local_axis=(0, 1, 0))
    assert turned.to_tcl(9, nodes) == f"element {command} 9 {text} 1 -local 0.0 1.0 0.0"
    with pytest.raises(ValueError, match=f"requires {len(nodes)} nodes"):
        shell.to_tcl(9, nodes[:-1])


def test_invalid_inputs():
    model, section = _model()
    beam = model.section.beam.elastic(user_name="beam", E=2e8, A=0.01, Iz=1e-4, Iy=1e-4, G=8e7, J=2e-4)
    with pytest.raises(ValueError, match="requires 6 DOFs"):
        model.element.shell.four_node(ndof=3, section=section)
    with pytest.raises(ValueError, match="not a shell section"):
        model.element.shell.three_node(ndof=6, section=beam)
    with pytest.raises(ValueError, match="not found"):
        model.element.shell.four_node(ndof=6, section="slab")
    for axis in ([0, 0, 0], [1, 0], [1, 0, float("nan")]):
        with pytest.raises(ValueError, match="local_axis"):
            model.element.shell.four_node(ndof=6, section=section, local_axis=axis)
