package vn.daicaky.hoanphi;

import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** One checked answer about TEST-01. A broken answer never reaches the screen. */
final class TrialState {
    final String revision;
    final long balance, held, paid, loaded = System.currentTimeMillis()/1000;
    /** Only the chosen customer may withdraw and only the admin may add money. Others just look. */
    final boolean tester, admin;
    /** Newest first. */
    final List<TrialText.Entry> entries = new ArrayList<>();
    /** Withdrawals that still hold money come first. */
    final List<JSONObject> orders = new ArrayList<>(), accounts = new ArrayList<>();

    TrialState(JSONObject result, String scope) throws JSONException {
        if (!"TEST".equals(result.getString("mode")) || !"TEST-01".equals(result.getString("account"))
                || !scope.equals(result.getString("account_scope"))) throw new JSONException("scope");
        revision = result.getString("revision");
        balance = result.getLong("balance_vnd");
        held = result.getLong("held_vnd");
        paid = result.getLong("paid_vnd");
        admin = result.getBoolean("can_manage");
        tester = result.getBoolean("can_request") && !admin;
        if (!revision.matches("[0-9a-f]{24}") || held < 0 || paid < 0 || balance > TrialText.MAX - held)
            throw new JSONException("wallet");
        history(result.getJSONArray("items"));
        JSONArray places = result.getJSONArray("destinations"), rows = result.getJSONArray("withdrawals");
        for (int i=0; i<places.length(); i++) {
            JSONObject place = places.getJSONObject(i);
            // Never show a real bank account here.
            if (!place.getString("number").matches("TEST-[0-9]{4}") || !place.getString("key").matches("demo[0-9]+"))
                throw new JSONException("not a demo destination");
            accounts.add(place);
        }
        if (tester && accounts.isEmpty()) throw new JSONException("no destination");
        for (int i=0; i<rows.length(); i++) {
            order(rows.getJSONObject(i));
            orders.add(rows.getJSONObject(i));
        }
    }

    private void history(JSONArray rows) throws JSONException {
        if (rows.length() < 1 || rows.length() > 10) throw new JSONException("history");
        long expected = balance, previous = Long.MAX_VALUE;
        for (int i=0; i<rows.length(); i++) {
            JSONObject row = rows.getJSONObject(i);
            TrialText.Entry entry = new TrialText.Entry(row.getLong("id"),row.getString("kind"),row.getLong("delta_vnd"),
                    row.getLong("balance_vnd"),row.getLong("happened"),row.optLong("request_id"));
            if (entry.id() < 1 || entry.id() >= previous || entry.happened() <= 0 || entry.balance() != expected
                    || !TrialText.valid(entry.kind(),expected-entry.delta(),entry.delta(),expected))
                throw new JSONException("history");
            expected -= entry.delta();
            previous = entry.id();
            entries.add(entry);
        }
    }

    private static void order(JSONObject row) throws JSONException {
        String state = row.getString("state");
        if (row.getLong("amount") <= 0 || row.getLong("id") < 1 || !row.getString("number").matches("TEST-[0-9]{4}")
                || row.getLong("before_vnd") - row.getLong("amount") != row.getLong("after_vnd")
                || !state.matches("pending|processing|declined|paid|cancelled")) throw new JSONException("request");
        JSONArray events = row.optJSONArray("events");
        if (events == null) return;
        StringBuilder path = new StringBuilder();
        long previous = 0;
        for (int i=0; i<events.length(); i++) {
            JSONObject event = events.getJSONObject(i);
            if (event.getLong("id") <= previous || event.getLong("happened") <= 0
                    || event.getLong("balance") < 0 || event.getLong("balance") > TrialText.MAX) throw new JSONException("event");
            previous = event.getLong("id");
            path.append(i > 0 ? "/" : "").append(event.getString("kind"));
        }
        if (!TrialText.timeline(state,path.toString())) throw new JSONException("timeline");
    }

    long last() { return entries.get(0).id(); }

    /** The most that can still be added. Held money returns to the balance when a withdrawal ends. */
    long room() { return TrialText.MAX - balance - held; }

    /** null when it is not among the latest 50. */
    JSONObject find(long id) {
        for (JSONObject order : orders) if (order.optLong("id") == id) return order;
        return null;
    }

    /** The number of the sample account with this key, or empty. */
    String account(String key) {
        for (JSONObject account : accounts) if (account.optString("key").equals(key)) return account.optString("number");
        return "";
    }

    /** Older withdrawals may be missing. */
    boolean full() { return orders.size() >= TrialText.LISTED; }

    int open() {
        int open = 0;
        for (JSONObject order : orders) if (TrialText.group(order.optString("state")) == 1) open++;
        return open;
    }
}
