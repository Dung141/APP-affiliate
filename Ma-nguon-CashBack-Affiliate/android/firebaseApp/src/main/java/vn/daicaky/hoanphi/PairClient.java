package vn.daicaky.hoanphi;

import android.os.SystemClock;
import android.util.Base64;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.Proxy;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.KeyStore;
import java.security.cert.CertificateFactory;
import java.security.cert.X509Certificate;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.TrustManagerFactory;
import org.json.JSONObject;

/** Talks to the owner's computer, over the cable or their private network. See {@link Route}. */
final class PairClient {
    static JSONObject request(String method, String token) throws Exception {
        return send(method, token, "/v1/telegram", null, null);
    }

    static JSONObject products(String token, String cursor, String product) throws Exception {
        if (cursor != null && !LinkText.validCursor(cursor)) throw new IOException();
        String path = "/v1/products" + (cursor == null ? "" : "?cursor=" + cursor);
        if (!product.isEmpty()) {
            if (cursor == null || !LinkText.validProduct(product)) throw new IOException();
            path += "&item_id=" + product;
        }
        return send("GET", token, path, null, null);
    }

    static JSONObject links(String token, String cursor, String link, String key, String group) throws Exception {
        if (cursor != null && !cursor.matches("[1-9][0-9]{0,18}")) throw new IOException();
        if ("notification".equals(group) && cursor != null && link == null) {
            return send("GET", token, "/v1/notifications/" + cursor, null, null);
        }
        if (link == null && group != null && group.matches("wallet/(cash|in|out)")) {
            return send("GET", token, "/v1/wallet?group=" + group.substring("wallet/".length())
                    + (cursor == null ? "" : "&cursor=" + cursor), null, null);
        }
        if (group != null) {
            if (link != null || !group.matches("all|processing|completed|cancelled")) throw new IOException();
            return send("GET", token, "/v1/orders?group=" + group +
                    (cursor == null ? "" : "&cursor=" + cursor), null, null);
        }
        String path = "/v1/links" + (cursor == null ? "" : "?cursor=" + cursor);
        return send(link == null ? "GET" : "POST", token, path, link, key);
    }

    static JSONObject push(String token, JSONObject body) throws Exception {
        return send("POST", token, "/v1/push", null, null, body);
    }

    static JSONObject trial(String token, JSONObject body) throws Exception {
        return send(body == null ? "GET" : "POST", token, "/v1/test-wallet", null, null, body);
    }

    static JSONObject leaderboard(String token, String period) throws Exception {
        if (!period.matches("current|previous")) throw new IOException();
        return send("GET", token, "/v1/leaderboard?period=" + period, null, null);
    }

    static JSONObject recipient(String token, JSONObject body) throws Exception {
        String path = body == null || body.has("action") ? "/v1/withdrawals" : "/v1/recipient";
        return send(body == null ? "GET" : "POST", token, path, null, null, body);
    }

    static JSONObject support(String token, String action, JSONObject body, String cursor) throws Exception {
        if (cursor != null && !cursor.matches("[1-9][0-9]{0,18}")) throw new IOException();
        String path = switch (action) {
            case "lookup" -> "/v1/support/lookup";
            case "create", "attach" -> "/v1/support/tickets";
            case "history" -> "/v1/support/tickets" + (cursor == null ? "" : "?cursor=" + cursor);
            default -> throw new IOException();
        };
        return send(action.equals("history") ? "GET" : "POST", token, path, null, null, body);
    }

    private static JSONObject send(String method, String token, String path, String link, String key) throws Exception {
        return send(method, token, path, link, key, null);
    }

    private static final Route ROUTE = new Route(!BuildConfig.USB_CERT.isEmpty(), !BuildConfig.APP_HOST.isEmpty(),
            PairClient::cableAnswers, SystemClock::elapsedRealtime);

    /** This build knows at least one way to the computer. */
    static boolean ready() { return ROUTE.ready(); }

    private static JSONObject send(String method, String token, String path, String link, String key, JSONObject payload) throws Exception {
        if (!ready()) throw new IOException();
        boolean usb = ROUTE.usb();
        try { return send(usb,method,token,path,link,key,payload); }
        catch (IOException failure) {
            if (!Route.repeatable(method,failure)) { ROUTE.forget(); throw failure; }
            if (!ROUTE.moved(usb)) throw failure;
            return send(!usb,method,token,path,link,key,payload);
        }
    }

    /** Refused at once when there is no cable. Another app on this port cannot show the laptop's certificate. */
    private static boolean cableAnswers() {
        HttpsURLConnection http = null;
        try {
            http = open(true,"/health");
            http.setInstanceFollowRedirects(false);
            http.setConnectTimeout(700);
            http.setReadTimeout(2500);
            http.setUseCaches(false);
            return http.getResponseCode() == 200;
        } catch (Exception none) { return false; }
        finally { if (http != null) http.disconnect(); }
    }

    /** The private network has a public certificate for its name, so the platform checks apply unchanged. */
    private static HttpsURLConnection open(boolean usb, String path) throws Exception {
        if (!usb) return (HttpsURLConnection) new URL("https://" + BuildConfig.APP_HOST + path).openConnection(Proxy.NO_PROXY);
        KeyStore trust = KeyStore.getInstance(KeyStore.getDefaultType());
        trust.load(null, null);
        byte[] pem = Base64.decode(BuildConfig.USB_CERT, Base64.DEFAULT);
        X509Certificate cert = (X509Certificate) CertificateFactory.getInstance("X.509")
                .generateCertificate(new ByteArrayInputStream(pem));
        cert.checkValidity();
        trust.setCertificateEntry("usb", cert);
        TrustManagerFactory factory = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm());
        factory.init(trust);
        SSLContext ssl = SSLContext.getInstance("TLS");
        ssl.init(null, factory.getTrustManagers(), null);
        HttpsURLConnection http = (HttpsURLConnection)
                new URL("https://127.0.0.1:" + BuildConfig.USB_PORT + path).openConnection(Proxy.NO_PROXY);
        http.setSSLSocketFactory(ssl.getSocketFactory());
        return http;
    }

    private static JSONObject send(boolean usb, String method, String token, String path, String link, String key,
                                   JSONObject payload) throws Exception {
        HttpsURLConnection http = open(usb,path);
        try {
            http.setInstanceFollowRedirects(false);
            // Mobile data is slower than the cable, above all for the first request.
            http.setConnectTimeout(usb ? 4000 : 10000);
            http.setReadTimeout(path.equals("/v1/push") ? 40000 : link != null ? 60000 : usb ? 12000 : 25000);
            http.setUseCaches(false);
            http.setRequestMethod(method);
            http.setRequestProperty("Authorization", "Bearer " + token);
            if ("POST".equals(method)) {
                http.setDoOutput(true);
                if (link != null) payload = new JSONObject().put("url", link);
                byte[] body = payload == null ? new byte[0] : payload.toString().getBytes(StandardCharsets.UTF_8);
                if (payload != null) http.setRequestProperty("Content-Type", "application/json");
                if (key != null) http.setRequestProperty("Idempotency-Key", key);
                http.setFixedLengthStreamingMode(body.length);
                try (java.io.OutputStream out = http.getOutputStream()) { out.write(body); }
            }
            int status = http.getResponseCode();
            if (status != 200) return new JSONObject().put("status", status);
            try (InputStream in = http.getInputStream()) {
                ByteArrayOutputStream buffer = new ByteArrayOutputStream();
                byte[] chunk = new byte[1024];
                int n;
                while ((n = in.read(chunk)) != -1) {
                    if (buffer.size() + n > 65536) throw new IOException();
                    buffer.write(chunk, 0, n);
                }
                JSONObject data = new JSONObject(buffer.toString(StandardCharsets.UTF_8.name()));
                return data.put("status", status);
            }
        } finally {
            http.disconnect();
        }
    }
}
