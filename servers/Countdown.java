// Part of the plugin in mc_supervisor.py, made like Refused.java.
package cubby;

import java.util.HashSet;
import java.util.Set;
import java.util.Timer;
import java.util.TimerTask;
import java.util.UUID;
import org.bukkit.Bukkit;
import org.bukkit.entity.Player;

/**
 * "Restarts in 7:04:32", under the names when you press Tab. The supervisor types "cubby-end 25472 Restarts" in the console,
 * again when something changes. Minecraft has no command for this text.
 * It has its own timer, because Folia does not have the one of Bukkit.
 */
final class Countdown {
    private final Set<UUID> ours = new HashSet<>();
    private final Set<UUID> others = new HashSet<>(); // another plugin writes there already
    private Timer timer;
    private long end;
    private String word;
    private String shown = "";

    synchronized void start(long seconds, String word) {
        if (Bukkit.getPluginManager().getPlugin("TAB") != null) return;
        this.word = word;
        end = System.currentTimeMillis() + seconds * 1000;
        if (timer != null) return;
        timer = new Timer("Cubby countdown", true);
        timer.scheduleAtFixedRate(new TimerTask() {
            @Override
            public void run() {
                try {
                    show();
                } catch (Throwable e) {
                    cancel(); // an older server without this text
                }
            }
        }, 0, 200);
    }

    private synchronized void show() {
        long left = Math.max(0, Math.round((end - System.currentTimeMillis()) / 1000.0));
        String text = "\n\u00a77" + word + " in " + (left <= 60 ? "\u00a7e" : "\u00a7f") + (left >= 3600 ? String.format("%d:%02d:%02d", left / 3600, left / 60 % 60, left % 60) : String.format("%d:%02d", left / 60, left % 60));
        boolean isNew = !text.equals(shown); // it looks more than once a second, so no second is left out
        shown = text;
        for (Player player : Bukkit.getOnlinePlayers()) {
            UUID id = player.getUniqueId();
            if (!isNew && ours.contains(id)) continue;
            if (!ours.contains(id)) {
                String now = player.getPlayerListFooter();
                (now == null || now.isEmpty() ? ours : others).add(id);
            }
            if (!others.contains(id)) player.setPlayerListFooter(text);
        }
    }
}
