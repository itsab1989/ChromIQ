"""The example Run Description shown in the field, its (i) help and the welcome
window.

Knut, 2026-12-01: the old example ("PhotoRag Baryta, gloss, large chart") was
too simple to keep runs apart; he suggested a naming scheme of paper, substrate,
weight, media setting, quality, measure mode, patch count and date, and this
example of it. On 2026-12-04 he added the quality the profile is built at
("Profile-High", after the measure mode). It is a file-name-like string, so it is never translated; only
the words around it are.
"""

RUN_DESCRIPTION_EXAMPLE = (
    "Brilliant_Supreme_Matte_230gsm_Media-EM_HighQ_M0_Profile-High_1944p_2026.10.21")

#: The field itself is too narrow for the whole example (measured on screen,
#: 2026-12-01: the Create Chart pane cut it after "Media-E…"), so its
#: placeholder shows a shorter one in the same scheme; the (i) help and the
#: welcome window show the whole one.
RUN_DESCRIPTION_SHORT_EXAMPLE = "Brilliant_Matte_230gsm_M0_2026.10.21"
