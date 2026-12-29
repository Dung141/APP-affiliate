package vn.daicaky.hoanphi;

import java.util.function.Consumer;
import org.json.JSONObject;

/** The signed-in customer, the server and this phone, as LinkHome needs them. The gallery answers with made-up data. */
interface HomeServer {
    /** Still signed in as the same person. */
    boolean active();
    /** Answers with null when the session could not be checked. */
    void token(boolean renew, Consumer<String> done);
    ProfilePanel.Owner owner();
    void connectAlerts(String scope);

    // Called on a worker thread. Every reply carries its "status".
    JSONObject pair(String token) throws Exception;
    JSONObject links(String token, String cursor, String link, String key, String group) throws Exception;
    JSONObject products(String token, String cursor, String product) throws Exception;
    JSONObject trial(String token, JSONObject body) throws Exception;
    JSONObject leaderboard(String token, String period) throws Exception;
    JSONObject recipient(String token, JSONObject body) throws Exception;
    JSONObject support(String token, String action, JSONObject body, String cursor) throws Exception;

    void copy(String label, String text);
    /** Null unless exactly one piece of text was copied. */
    CharSequence copied();
    /** Shopee, or the browser. False when nothing can open the link. */
    boolean shopee(String url);
    void choosePhoto(SupportPanel panel);
}
