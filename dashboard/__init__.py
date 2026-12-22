"""The web app: login, pages and the API that the pages talk to.

Where to find what:

  app.py              puts everything together
  login.py            passphrase, cookie, too many attempts
  pages.py            the HTML pages, the static files and the color theme
  errors.py           ApiError: raise it anywhere, the page shows its text

  cubby.py            what all the code below shares: the saved settings, the Volume and the Modal functions
  state_cache.py      the Modal Dict, with a copy in memory so the page is fast
  server_settings.py  checks the settings of a Minecraft server
  server_runs.py      finds, calls and ends the machine of a server that is on
  server_status.py    what the page shows about a server: status, progress, join address
  server_power.py     start, restart and stop
  versions.py         which Minecraft versions there are
  pictures.py         server icons and backgrounds
  playit_setup.py     connecting a server to playit.gg, step by step

  routes/             the addresses under /api, one file per subject

The code that runs on the other machines (Minecraft, Windows) is in the servers/ folder.
"""
