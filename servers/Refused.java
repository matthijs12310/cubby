// Source of REFUSED_CLASS in mc_supervisor.py: javac --release 8 with the Paper server and Netty, then zlib and base64.
package cubby;

import com.destroystokyo.paper.event.profile.ProfileWhitelistVerifyEvent;
import org.bukkit.command.ConsoleCommandSender;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.event.server.ServerCommandEvent;
import org.bukkit.plugin.java.JavaPlugin;

public final class Refused extends JavaPlugin implements Listener {
    private final Countdown countdown = new Countdown();

    @Override
    public void onEnable() {
        getServer().getPluginManager().registerEvents(this, this);
        getLogger().info("Ready");
        try {
            if (!getServer().isEnforcingSecureProfiles()) ChatPopup.hide();
        } catch (Throwable e) {
            // an older server: it has other names for all this
        }
    }

    /** "cubby-end 272 Restarts", typed by the supervisor. Not a real command, so players never see it. */
    @EventHandler
    public void onCommand(ServerCommandEvent e) {
        String[] parts = e.getCommand().split(" ");
        if (!parts[0].equals("cubby-end") || !(e.getSender() instanceof ConsoleCommandSender)) return;
        e.setCancelled(true);
        if (parts.length > 2) countdown.start(Long.parseLong(parts[1]), parts[2]);
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onCheck(ProfileWhitelistVerifyEvent e) {
        if (e.isWhitelistEnabled() && !e.isWhitelisted())
            getLogger().info("Refused " + e.getPlayerProfile().getName() + " " + e.getPlayerProfile().getId());
    }
}
