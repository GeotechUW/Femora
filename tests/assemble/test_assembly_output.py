# =============================================================================
# Femora: Fast Efficient Meta-modeling for OpenSees-based Resilience Analysis
# Copyright 2026 Amin Pakzad and Pedro Arduino
# Developed at the UW Geotechnical Lab
# SPDX-License-Identifier: Apache-2.0
# =============================================================================

"""What assembly prints: the logo once per model, then one summary line."""

import io
import logging
import sys

import femora.components.element.std_brick  # noqa: F401 — register element types
import femora.components.material.nd  # noqa: F401 — register material types

from femora.core.model import Model
from femora.utils import banner

LOGO = "\u2588\u2580\u2580 \u2588\u2580\u2580 \u2588\u2580\u2584\u2580\u2588"


def _block(tmp_path, name):
    model = Model(model_name=name, model_path=str(tmp_path))
    material = model.material.nd.elastic_isotropic(user_name="soil", E=1.0, nu=0.3, rho=1.0)
    brick = model.element.brick.std(ndof=3, material=material)
    model.meshpart.volume.uniform_rectangular_grid(
        user_name="block", element=brick, x_min=0.0, x_max=1.0, y_min=0.0, y_max=1.0,
        z_min=0.0, z_max=1.0, nx=1, ny=1, nz=1,
    )
    return model


def test_logo_once_per_model_then_one_summary_line(tmp_path, capsys):
    model = _block(tmp_path, "first")
    model.assembler.create_section(meshparts=["block"], num_partitions=1)
    model.assembler.assemble()
    shown = capsys.readouterr().out
    assert shown.count(LOGO) == 1
    assert "Assembled in" in shown
    assert "8 points, 1 cell, 1 section, 1 partition" in shown
    assert "\033[" not in shown

    model.assembler.assemble()
    assert LOGO not in capsys.readouterr().out

    second = _block(tmp_path, "second")
    second.assembler.create_section(meshparts=["block"], num_partitions=1)
    assert capsys.readouterr().out.count(LOGO) == 1


def test_logo_falls_back_to_text_where_output_cannot_show_it(tmp_path, monkeypatch):
    model = _block(tmp_path, "legacy console")
    output = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", output)
    banner.show_logo(model)
    output.seek(0)
    assert output.read().startswith("FEMORA")


def test_assembly_leaves_logging_alone(tmp_path, monkeypatch):
    # As in a plain script, the root logger starts without handlers (pytest adds its own).
    root = logging.getLogger()
    monkeypatch.setattr(root, "handlers", [])
    monkeypatch.setattr(root, "level", logging.WARNING)
    before = (list(root.handlers), root.level)
    model = _block(tmp_path, "logging")
    model.assembler.create_section(meshparts=["block"], num_partitions=1)
    model.assembler.assemble()
    assert (list(root.handlers), root.level) == before
