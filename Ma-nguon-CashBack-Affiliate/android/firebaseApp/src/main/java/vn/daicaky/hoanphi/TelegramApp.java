package vn.daicaky.hoanphi;

import android.content.ActivityNotFoundException;
import android.content.Intent;

/** Opens Telegram on this phone. The app does not know the bot's name, so it cannot open the chat itself. */
final class TelegramApp {
    private static final String[] PACKAGES = {"org.telegram.messenger","org.telegram.messenger.web","org.thunderdog.challegram"};

    private TelegramApp() {}

    /** Null when no Telegram is installed. */
    static Runnable find(Ui ui) {
        for (String app : PACKAGES) {
            Intent open = ui.a.getPackageManager().getLaunchIntentForPackage(app);
            if (open != null) return () -> {
                try { ui.a.startActivity(open); }
                catch (ActivityNotFoundException removed) {
                    ui.info("Mở Telegram","Không mở được Telegram. Hãy tự mở Telegram rồi vào chat với bot.");
                }
            };
        }
        return null;
    }
}
