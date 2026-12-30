# PyQt6 desktop example

Run from this directory with Python 3.10 or later.

```sh
python -m pip install -r requirements-qt6.txt
python musicdlgui6.py
python -m unittest test_gui6
```

The existing Qt 5 script and requirements remain independent. Press Enter to
search. The results stay visible during replacement searches. Cancel discards
late results. Network operations already running may finish in the background.
Transfers use a temporary file and an atomic hard link on the same filesystem.
A filesystem without hard links will report a failure instead of overwriting a file.
The last saved path is kept in local Qt settings. Use only authorized content.

Optional sibling modules can add a selection action or a diagnostics panel.
The GUI calls prepare and finish on the UI thread. The callable returned by
prepare wraps the search in the worker thread and must not touch widgets.
