"""Simulated camera photos of printed charts, for the camera printer Beta's
tests (DESIGN §4c).

A port of the 2026-12-13 feasibility study's renderer, printer model and
camera (``camspec/render.py``, ``printer_model.py``, ``camera.py``), on numpy
alone. Every spectrum here is ChromIQ's own or made at test time:

* the CIE 1931 2° observer and the illuminants D50, D65 and A come from
  ``workflow/cie_data.py``;
* the camera sensitivities are SYNTHETIC smooth Gaussian sets
  (:data:`spectra.CAMERAS`). The Jiang et al. camera database the study used
  states no licence and is not in the repository; the thresholds in the tests
  were checked once against three of its cameras on Basti's Mac
  (``~/Desktop/ChromIQ-work/2026-12-13_camera_printer_build/jiang_check/``,
  not committed);
* the printer is a synthetic spectral Yule-Nielsen Neugebauer model with
  smooth ink densities (:mod:`printer`), not anybody's measurement;
* a "bought chart" is a set of synthetic pigment-like reflectances made from
  other colourants than the printer's (:func:`spectra.bought_chart`).
"""
