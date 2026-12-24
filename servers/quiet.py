"""Lines that nobody needs in the log: known warnings that change nothing, and every small step of a start or a stop.
mc_host.supervisor_code() sends this file along. Standard library only.

Only lines that are known to be harmless are here. Something new, like a warning of a plugin, always stays.
"""

import re

TIME = r"\[[0-9:]{8} (?:INFO|WARN)\]: "  # Paper. A chat message has a name after this, so it never looks like one below
NOT_NEEDED = re.compile("|".join((
    # Java, about code in the server and in Geyser. The first line, and the ones after it
    r"WARNING: (?:A restricted method|A terminally deprecated method|Use --enable-native-access|Restricted methods will be)",
    r"WARNING: (?:java\.lang\.foreign\.|java\.lang\.System::|sun\.misc\.Unsafe::)",
    r"WARNING: Please consider reporting this to the maintainers of",
    r"\S+ main WARN Advanced terminal features are not available",
    # playit.gg: Modal has no IPv6, and it connects again by itself. It also writes the IP address of every player
    r"\[playit\] \S+ +WARN playitd::linux: IPC socket group is missing",
    r"\[playit\] \S+ +ERROR \S+: failed to send initial ping .*NetworkUnreachable.* addr=\[",
    r"\[playit\] \S+ +WARN \S+: control session expired; reconnecting reason=SessionNotSetup",
    r"\[playit\] \S+ +INFO (?:playitd::daemon: Starting playitd|\S+: New TCP Client )",
    # Geyser and Floodgate
    TIME + r"\[floodgate\] en_ is not a supported Floodgate language",
    TIME + r"\[Geyser-Spigot\] ?(?:\**$|Config option \[.*\] set from environment variable|Registered \d+ custom |Loading extensions|Loaded 0 ext)",
    # Paper: how it starts
    TIME + r"\[(?:ca\.spottedleaf|com\.destroystokyo)\.[^\]]*\] ",
    TIME + r"\[spark\] This server bundles the spark profiler",
    TIME + r"\[PluginInitializerManager\] Initializ(?:ing|ed) ",
    TIME + r"(?:Paper: Using |Using \d+ threads for Netty|Server Ping Player Sample Count|Loading 0 persistent chunks|Prepared spawn area in 0 ms)",
    TIME + r"\[MoonriseCommon\] ",
    # and how it stops
    TIME + r"\[ChunkHolderManager\] (?:Waiting \d+s|Halted|Saving all chunkholders|Saved \d)",
    TIME + r"(?:Waiting for all RegionFile|All RegionFile) I/O tasks to complete",
    # the countdown before the longest run is over
    r"\[[^\]]*\](?: \[[^\]]*\])*: Showing new actionbar title for ",
)))
PING_FAILED = re.compile(r"\[playit\] \S+ +ERROR \S+: failed to ping tunnel server$")  # comes after "failed to send"


class Quiet:
    def __init__(self):
        self.last_was_hidden = False

    def hides(self, line: str) -> bool:
        """Call it with every line, in the right order."""
        line = line.rstrip()
        goes_along = self.last_was_hidden and (not line or bool(PING_FAILED.match(line)))
        self.last_was_hidden = goes_along or bool(NOT_NEEDED.match(line))
        return self.last_was_hidden
