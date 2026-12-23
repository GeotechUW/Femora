# Authoring Examples

Examples are complete reference models organized by engineering application.
Unlike tutorials, they do not form a required learning sequence and should use
descriptive names rather than numbers.

## Canonical Files

Use one lowercase category directory and one descriptive slug:

```text
examples/site_response/layered_elastic_soil_column.py
examples/site_response/layered_elastic_soil_column_postprocess.py
website/docs/examples/layered-elastic-soil-column.md
website/docs/assets/examples/layered-elastic-soil-column/
```

The model and optional companion post-processing files own all executable
behavior. The Markdown page embeds named sections from those sources. Do not
maintain a separate implementation for the website.

## Example Structure

Write examples as linear scripts divided into percent-format cells (`# %%`),
following the same section-marker convention used by tutorials:

```python
# %% [markdown]
# ## Assemble and constrain the domain

# %%
# --8<-- [start:assembly-and-constraints]
model.assembler.create_section(...)
model.assembler.assemble(...)
model.constraint.sp.fix_macro_z_min(...)
# --8<-- [end:assembly-and-constraints]
```

An application example should normally include:

- A compact configuration block and explicit unit system.
- Descriptive engineering data rather than unexplained constants.
- Current `Model` manager APIs only.
- Controlled output below `example_outputs/`.
- Input files kept in `examples/inputs/` and read with
  `fm.examples.input("...")`, so the script runs in any installation.
- Optional solver execution through `FEMORA_OPENSEES`.
- An interactive visualization that can be regenerated from the canonical
  model.

## Post-Processing Companions

When an example includes documented results, keep its plotting in a companion
file beside the model, named `<slug>_postprocess.py`. The companion remains
independently executable and provides two entry points:

```python
def generate_results() -> tuple[Path, ...]:
    """Generate normal plots and other inexpensive outputs."""


def generate_animations() -> tuple[Path, ...]:
    """Generate optional, comparatively expensive animations."""
```

`generate_results()` runs as part of the normal workflow; `generate_animations()`
is run only when the animations are wanted.

## Website Page

An example page should contain:

1. A **View source** action.
2. A compact table describing the application, behavior, analysis, output, and
   execution mode.
3. An interactive model visualization.
4. The engineering inputs required to understand the model.
5. A concise explanation of important modeling decisions.
6. Embedded source sections rather than duplicated code.
7. Local execution instructions.
8. Expected model size and generated outputs.

Examples should be concise application references. Move foundational teaching
and detailed API explanations to Concepts or Tutorials and link to them.

## Migration Checklist

When migrating a legacy numbered example:

- Replace the number with a descriptive engineering name.
- Move the canonical source into a lowercase application directory.
- Convert singleton or module-level managers to a local `Model`.
- Replace legacy factory and camel-case calls with current APIs.
- Remove working-directory mutation and machine-specific paths.
- Review units, material properties, loading, and analysis staging.
- Declare and implement a companion post-processing file when results are shown.
- Generate and commit the interactive asset.
- Add the page to the example gallery and MkDocs navigation.
- Run the Python source and the documentation build.
