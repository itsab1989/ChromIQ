# Derived from ArgyllCMS, Copyright Graeme W. Gill, AGPLv3; see NOTICE.
"""ChromIQ profile engine (#122) — a pure-Python ICC printer-profile builder.

An **optional alternative to Argyll's colprof, never the default**. colprof
remains the engine for everything it covers; this package's unique value is
what colprof structurally cannot do: CMYK+N output profiles (colprof handles
Gray/RGB/CMY/CMYK only).

DERIVED FROM ARGYLLCMS. This package was written with AI tools that were
trained on, and compared against, ArgyllCMS by Graeme W. Gill
(https://www.argyllcms.com/), and several of its modules say outright that they
port named ArgyllCMS source files. It is not a clean-room implementation and is
likely to contain material copied from ArgyllCMS. Copyright in that material is
held by Graeme W. Gill, and the package is licensed under the GNU Affero
General Public License v3 (AGPLv3). See NOTICE at the root of the repository
(ChromIQ issue #218).

Layering (pure functions, numpy-only, no Qt):

* :mod:`icc_writer`   — ICC v2 ``mft2`` byte writer (tags, aliases, header)
* :mod:`ti3_data`     — COLOR_REP-agnostic ``.ti3`` reader (device n-D + Lab)
* :mod:`forward_model`— regularised grid fit device→Lab with input shapers
* :mod:`b2a`          — Lab-grid → device inversion (Gauss–Newton + ink policy)
* :mod:`gamut`        — gamut surface mesh, volume, out-of-gamut distance
* :mod:`cam02`        — CIECAM02 forward/inverse (perceptual mapping space)
* :mod:`gamut_map`    — perceptual/saturation gamut mapping (guide + warp)
* :mod:`builder`      — ``build_profile()`` orchestration
"""
from workflow.profile_engine.builder import (  # noqa: F401
    BuildSettings,
    EngineError,
    build_profile,
)
