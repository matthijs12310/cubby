// Source of REFUSED_CLASS in mc_supervisor.py: javac --release 8 with the Paper API, then zlib and base64.
package cubby;

import com.destroystokyo.paper.event.profile.ProfileWhitelistVerifyEvent;
import org.bukkit.event.EventHandler;
import org.bukkit.event.EventPriority;
import org.bukkit.event.Listener;
import org.bukkit.plugin.java.JavaPlugin;

public final class Refused extends JavaPlugin implements Listener {
    @Override
    public void onEnable() {
        getServer().getPluginManager().registerEvents(this, this);
        getLogger().info("Ready");
    }

    @EventHandler(priority = EventPriority.MONITOR)
    public void onCheck(ProfileWhitelistVerifyEvent e) {
        if (e.isWhitelistEnabled() && !e.isWhitelisted())
            getLogger().info("Refused " + e.getPlayerProfile().getName() + " " + e.getPlayerProfile().getId());
    }
}
