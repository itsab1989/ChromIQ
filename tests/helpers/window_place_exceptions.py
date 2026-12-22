"""The window classes of ui/ that the placing rule's test does not open, each with its reason."""

NOT_OPENED = {
    "TablePopup": "the i1iO table's pop-ups open beside the chart preview, over the left column, "
                  "because the person looks at the preview while answering; they remember where "
                  "they were dragged (docs/design/i1io_table_support.md)",
    "_ToolDialogBase": "the base class of the Tools windows, never opened itself",
    "PatchCubeDialog": "holds a web view, which cannot run in this probe; measured on screen, "
                       "2026-12-22: centred",
    "DriftPlotDialog": "holds a web view and needs a finished plot file; it sets no place of its "
                       "own, so Qt centres it",
}
