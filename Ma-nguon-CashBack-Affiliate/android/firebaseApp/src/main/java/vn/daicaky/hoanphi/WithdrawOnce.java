package vn.daicaky.hoanphi;

import android.content.SharedPreferences;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.List;
import java.util.UUID;

/**
 * Remembers a withdrawal whose answer never came, also after the app was closed.
 * Asking for the same amount again then repeats that request, so the server returns the first payout
 * instead of holding the money twice.
 */
final class WithdrawOnce {
    private final SharedPreferences store;
    private final String scope, slot;

    WithdrawOnce(SharedPreferences store, String scope) {
        this.store = store;
        this.scope = scope;
        slot = "withdraw_"+scope;
    }

    /** The key to send, or null when it could not be put on disk first. Then nothing may be sent. */
    String key(long amount, String revision) {
        String[] open = open();
        if (open != null && open[1].equals(Long.toString(amount)) && open[2].equals(revision)) return open[0];
        String before = store.getString(slot,null), key = UUID.randomUUID().toString().replace("-","");
        if (store.edit().putString(slot,key+" "+amount+" "+revision).commit()) return key;
        // A failed write still stays in memory. The next try must not take it for a saved one.
        if (before == null) store.edit().remove(slot).commit();
        else store.edit().putString(slot,before).commit();
        return null;
    }

    /** The server answered the request itself, so nothing is open any more. */
    void answered() { store.edit().remove(slot).commit(); }

    /** Which payout of a fresh list the open request made, or -1. It is only told once. */
    int arrived(List<String> requests) {
        String[] open = open();
        int found = open == null ? -1 : requests.indexOf(request(scope,open[0]));
        if (found >= 0) answered();
        return found;
    }

    /** Key, amount and revision. */
    private String[] open() {
        String[] parts = store.getString(slot,"").split(" ",-1);
        return parts.length == 3 && parts[0].matches("[0-9a-f]{32}") ? parts : null;
    }

    /** The name the server gives a request, the same as digest(scope + ':' + key) there. */
    static String request(String scope, String key) {
        try {
            StringBuilder hex = new StringBuilder();
            for (byte b : MessageDigest.getInstance("SHA-256").digest((scope+":"+key).getBytes(StandardCharsets.UTF_8)))
                hex.append(String.format("%02x",b));
            return hex.toString();
        } catch (NoSuchAlgorithmException everyAndroidHasIt) { throw new IllegalStateException(everyAndroidHasIt); }
    }

    /**
     * The server looks for the key first, so these two mean that no payout carries it.
     * Silence, a server error or a refused session say nothing about an earlier try.
     */
    static boolean refused(int status) { return status == 409 || status == 422; }
}
