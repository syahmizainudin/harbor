"""Harbor's modules: Convert, Download, Library, Games, Video and Debrid (``docs/plan-modules.md``).

Each file holds one module's glue around its tool. Modules connect only through ``harbor.events``;
the handlers here are what ``app.build`` and the modules' declarations subscribe.
"""

# Priorities on each event, lower first. ``tests/test_modules.py`` pins this table.
SAVED_GAMES, SAVED_CONVERT = 10, 20  # download.saved: a game zip goes to Games instead of Convert
AFTER_GAMES, AFTER_CONVERT = 10, 20  # download.check_after: Games' answer wins over Convert's
KEPT_LIBRARY = 10  # file.kept
CONVERTED_LIBRARY = 10  # convert.changed
ADDED_LIBRARY = 10  # download.added
KEPT_VIDEO = 20  # file.kept: after Library; both only index, neither claims
CHECK_DOWNLOAD = QUEUE_DOWNLOAD = 10  # download.check, download.queue: only Download answers
URL_DEBRID = 10  # download.url: the real address of a download, at each attempt
REMOTE_VIDEO = 10  # video.remote, video.remotes, video.remote_remove: only Video answers
