"""The addresses under /api. Every file has a `make_router(cubby)` with the addresses of one subject.

What is listed in PUBLIC needs no login: those addresses have a secret code in them, or check the login themselves.
"""

from . import backups, credits, desktops, end_of_run, faces, files, friends_link, join_to_start, logs, minekube, move, pictures, players, playit, plugins, power, servers, world_import

PRIVATE = (servers, power, credits, players, faces, backups, logs, plugins, world_import, playit, minekube, pictures, files, desktops, friends_link, join_to_start, move)
PUBLIC = (friends_link, join_to_start, end_of_run)
