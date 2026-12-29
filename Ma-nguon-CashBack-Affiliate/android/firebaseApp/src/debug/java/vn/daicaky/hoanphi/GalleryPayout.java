package vn.daicaky.hoanphi;

import java.util.ArrayList;
import java.util.List;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Withdrawals and the receiving account, answered by a small made-up server. */
final class GalleryPayout {
    private static final long NOON = 1798088400L;
    private static final String[] ALL = {"pending","processing","transferring","uncertain","paid","cancelled","declined"};

    static GalleryActivity.Group group() {
        List<GalleryActivity.Scene> scenes = new ArrayList<>();
        scenes.add(new GalleryActivity.Scene("payout/try","Đi hết luồng rút tiền (bấm tự do)",a -> new Host(a,250_000,true,false,false)));
        scenes.add(new GalleryActivity.Scene("payout/first","Rút tiền lần đầu, chưa có tài khoản",a -> new Host(a,250_000,false,false,false)));
        scenes.add(new GalleryActivity.Scene("payout/ready","Rút tiền, đã có tài khoản",a -> new Host(a,250_000,true,false,false)));
        scenes.add(new GalleryActivity.Scene("payout/none","Rút tiền khi ví còn 0 đ",a -> new Host(a,0,true,false,false)));
        scenes.add(new GalleryActivity.Scene("payout/held","Rút tiền khi cả ví đang được giữ",a -> new Host(a,0,true,false,false).rows("processing")));
        scenes.add(new GalleryActivity.Scene("payout/refused","Ngân hàng cũ không chuyển tới được",a -> new Host(a,250_000,true,false,false).unsupported()));
        scenes.add(new GalleryActivity.Scene("payout/open","Rút tiền khi đang có lệnh chờ",a -> new Host(a,250_000,true,false,false).rows("pending")));
        scenes.add(new GalleryActivity.Scene("payout/typed","Đã nhập số tiền",a -> new Host(a,250_000,true,false,false),
                "type:Số tiền muốn rút (đ)=100000"));
        scenes.add(new GalleryActivity.Scene("payout/toomuch","Nhập quá số dư",a -> new Host(a,250_000,true,false,false),
                "type:Số tiền muốn rút (đ)=900000","tap:Tiếp tục"));
        scenes.add(new GalleryActivity.Scene("payout/confirm","Xác nhận rút tiền",a -> new Host(a,250_000,true,false,false),
                "type:Số tiền muốn rút (đ)=100000","tap:Tiếp tục"));
        scenes.add(new GalleryActivity.Scene("payout/sending","Đang gửi yêu cầu",a -> new Host(a,250_000,true,false,false).muteNext(),
                "type:Số tiền muốn rút (đ)=100000","tap:Tiếp tục","tap:Gửi lệnh rút"));
        scenes.add(new GalleryActivity.Scene("payout/sent","Vừa gửi xong, mở lệnh mới",a -> new Host(a,250_000,true,false,false),
                "type:Số tiền muốn rút (đ)=100000","tap:Tiếp tục","tap:Gửi lệnh rút","wait:900"));
        scenes.add(new GalleryActivity.Scene("payout/loading","Đang tải",a -> new Host(a,250_000,true,false,false).mute()));
        scenes.add(new GalleryActivity.Scene("payout/offline","Mất kết nối",a -> new Host(a,250_000,true,false,false).fail(0)));
        scenes.add(new GalleryActivity.Scene("bank/none","Tài khoản nhận tiền, chưa có",a -> new Host(a,250_000,false,false,true)));
        scenes.add(new GalleryActivity.Scene("bank/saved","Tài khoản nhận tiền, đã lưu",a -> new Host(a,250_000,true,false,true)));
        scenes.add(new GalleryActivity.Scene("bank/form","Thêm tài khoản",a -> new Host(a,250_000,false,false,true),"tap:Thêm tài khoản"));
        scenes.add(new GalleryActivity.Scene("bank/wrong","Thêm tài khoản, nhập thiếu",a -> new Host(a,250_000,false,false,true),
                "tap:Thêm tài khoản","tap:Kiểm tra thông tin"));
        scenes.add(new GalleryActivity.Scene("bank/list","Danh sách ngân hàng",a -> new Host(a,250_000,false,false,true),
                "tap:Thêm tài khoản","open:Ngân hàng"));
        scenes.add(new GalleryActivity.Scene("bank/search","Tìm ngân hàng không có trong danh sách",a -> new Host(a,250_000,false,false,true),
                "tap:Thêm tài khoản","open:Ngân hàng","type:Tìm ngân hàng=ngân hàng lạ"));
        scenes.add(new GalleryActivity.Scene("bank/check","Kiểm tra trước khi lưu",a -> new Host(a,250_000,false,false,true),
                "tap:Thêm tài khoản","type:Ngân hàng=Vietcombank","type:Số tài khoản=0123456789","type:Tên chủ tài khoản=NGUYỄN MINH ANH","tap:Kiểm tra thông tin"));
        scenes.add(new GalleryActivity.Scene("bank/done","Vừa lưu xong",a -> new Host(a,250_000,false,false,true),
                "tap:Thêm tài khoản","type:Ngân hàng=Vietcombank","type:Số tài khoản=0123456789","type:Tên chủ tài khoản=NGUYỄN MINH ANH","tap:Kiểm tra thông tin","tap:Lưu tài khoản","wait:900"));
        scenes.add(new GalleryActivity.Scene("bank/lost","Lưu bị lỗi mạng, form còn nguyên",a -> new Host(a,250_000,false,false,true).failNext(),
                "tap:Thêm tài khoản","type:Ngân hàng=Vietcombank","type:Số tài khoản=0123456789","type:Tên chủ tài khoản=NGUYỄN MINH ANH","tap:Kiểm tra thông tin","tap:Lưu tài khoản","wait:600","tap:Tải lại","wait:600"));
        scenes.add(new GalleryActivity.Scene("bank/refused","Ngân hàng đã lưu không rút được",a -> new Host(a,250_000,true,false,true).unsupported()));
        scenes.add(new GalleryActivity.Scene("bank/change","Đổi tài khoản",a -> new Host(a,250_000,true,false,true),"tap:Đổi tài khoản"));
        scenes.add(new GalleryActivity.Scene("bank/remove","Hỏi trước khi xóa",a -> new Host(a,250_000,true,false,true),
                "tap:Xóa tài khoản"));
        scenes.add(new GalleryActivity.Scene("list/none","Lệnh rút, chưa có lệnh nào",a -> new Host(a,250_000,true,true,false)));
        scenes.add(new GalleryActivity.Scene("list/all","Lệnh rút, đủ mọi trạng thái",a -> new Host(a,250_000,true,true,false).rows(ALL)));
        scenes.add(new GalleryActivity.Scene("list/many","Lệnh rút, hơn 30 lệnh",a -> new Host(a,250_000,true,true,false).many(),"scroll:end"));
        scenes.add(new GalleryActivity.Scene("list/missing","Tìm mã lệnh không có",a -> new Host(a,250_000,true,true,false).many(),
                "type:Mã lệnh=L999","tap:Tìm lệnh","wait:900"));
        for (String state : ALL)
            scenes.add(new GalleryActivity.Scene("detail/"+state,"Chi tiết: "+RecipientText.withdrawalState(state),
                    a -> new Host(a,250_000,true,true,false).rows(state).show(87)));
        scenes.add(new GalleryActivity.Scene("detail/cancel","Hỏi trước khi hủy lệnh",
                a -> new Host(a,250_000,true,true,false).rows("pending").show(87),"tap:Hủy lệnh rút"));
        for (String step : new String[]{"new","done","refund"})
            scenes.add(new GalleryActivity.Scene("case/"+step,"Báo chưa nhận tiền: "+PayoutCase.name(step,step.equals("refund")),
                    a -> new Host(a,250_000,true,true,false).rows("paid").reported(step).show(87)));
        scenes.add(new GalleryActivity.Scene("case/form","Form báo chưa nhận tiền",
                a -> new Host(a,250_000,true,true,false).rows("paid").show(87),"tap:Chưa nhận được tiền"));
        scenes.add(new GalleryActivity.Scene("case/unchosen","Gửi báo cáo khi chưa chọn",
                a -> new Host(a,250_000,true,true,false).rows("paid").show(87),"tap:Chưa nhận được tiền","tap:Gửi yêu cầu","scroll:end"));
        scenes.add(new GalleryActivity.Scene("case/sent","Đóng, mở lại rồi gửi báo cáo",
                a -> new Host(a,250_000,true,true,false).rows("paid"),"tap:Vietcombank","back:","tap:Vietcombank",
                "tap:Chưa nhận được tiền","choose:1","tap:Gửi yêu cầu","wait:900"));
        scenes.add(new GalleryActivity.Scene("detail/cancelled-now","Vừa hủy xong",
                a -> new Host(a,250_000,true,true,false).rows("pending").show(87),"tap:Hủy lệnh rút","tap:Hủy lệnh rút","wait:900"));
        scenes.add(new GalleryActivity.Scene("bank/lostback","Lưu lỗi rồi quay lại",a -> new Host(a,250_000,true,false,true).failNext(),
                "tap:Đổi tài khoản","type:Số tài khoản=0123456789","type:Tên chủ tài khoản=NGUYỄN MINH ANH","tap:Kiểm tra thông tin",
                "tap:Lưu tài khoản","wait:600","tap:Tải lại","wait:600","back:"));
        scenes.add(new GalleryActivity.Scene("case/failed","Gửi báo cáo bị lỗi",
                a -> new Host(a,250_000,true,true,false).rows("paid").show(87).failNext(),"tap:Chưa nhận được tiền",
                "choose:1","type:Ghi chú thêm (không bắt buộc)=Đã xem lịch sử từ hôm qua","tap:Gửi yêu cầu","wait:800","scroll:end"));
        return new GalleryActivity.Group("Rút tiền và tài khoản nhận tiền",scenes);
    }

    /** One customer of the made-up server. */
    private static final class Host implements GalleryActivity.Screen, Runnable {
        private final GalleryActivity a;
        private final RecipientPanel panel;
        private final List<JSONObject> rows = new ArrayList<>();
        private JSONObject recipient;
        private long available, shown;
        private boolean mute, muteNext, stuck, failNext, supported = true;
        private int fail = -1, revision = 1;

        Host(GalleryActivity a, long available, boolean saved, boolean history, boolean accountOnly) {
            this.a = a;
            this.available = available;
            if (saved) recipient = account("Vietcombank","6789","N•• M•• A••");
            panel = new RecipientPanel(a.ui,a::draw,a::index,(p,body) -> answer(body),history,accountOnly,false,
                    () -> a.said("mở Trung tâm hỗ trợ"),() -> a.said("mở Ví"));
        }

        Host mute() { mute = true; return this; }
        Host muteNext() { muteNext = true; return this; }
        Host unsupported() {
            supported = false;
            recipient = account("Ngân hàng Hợp tác xã","6789","N•• M•• A••");
            return this;
        }
        Host fail(int status) { fail = status; return this; }
        Host failNext() { failNext = true; return this; }
        Host show(long id) { shown = id; return this; }

        Host rows(String... states) {
            for (int i=0; i<states.length; i++) rows.add(payout(87-i,states[i],new long[]{100_000,50_000,1_250_000,200_000,75_000,30_000,500_000}[i % 7],NOON-i*90_000L));
            return this;
        }

        Host many() {
            for (int i=0; i<30; i++) rows.add(payout(120-i,"paid",50_000+i*1_000L,NOON-i*86_400L));
            return this;
        }

        Host reported(String step) {
            JSONArray events = new JSONArray();
            put(events,"sent",NOON+7_200);
            boolean refund = step.equals("refund");
            if (!step.equals("new")) put(events,"done",NOON+90_000);
            if (refund) {
                set(events.optJSONObject(1),"refund",true);
                set(rows.get(0),"refunded",NOON+90_000);
                set(rows.get(0),"reference","HOAN:L"+rows.get(0).optLong("id"));
            }
            JSONObject report = object("state",step.equals("new") ? step : "done","returned",false,"version",1,
                    "due",NOON+93_600,"events",events,"reply",refund
                            ? "Khoản này thực tế chưa được chuyển. Tiền đã được cộng lại vào ví."
                            : "Khoản này đã có trong lịch sử chuyển lúc 13:05 ngày 24/12. Bạn hãy xem lại lịch sử giao dịch.");
            set(rows.get(0),"case",report);
            set(rows.get(0),"can_report",step.equals("done"));
            return this;
        }

        @Override public void run() {
            if (shown > 0) panel.openReceipt(shown,false);
            panel.start();
        }
        @Override public void render() { panel.render(); }
        /** The real screen waits for its reply. Here none will come, so Back leaves the scene. */
        @Override public void back() { if (stuck) a.index(); else panel.back(); }

        private void answer(JSONObject body) {
            if (mute || body != null && muteNext) { stuck = true; return; }
            a.later(() -> {
                if (fail >= 0) { panel.failure(fail); fail = -1; return; }
                if (body != null && failNext) { failNext = false; panel.failure(0); return; }
                JSONObject found = null;
                boolean account = body != null && !body.has("action");
                if (body != null) {
                    String action = body.optString("action");
                    long id = body.optLong("id");
                    if (action.isEmpty()) {
                        JSONObject next = body.optJSONObject("recipient");
                        String number = next == null ? "" : next.optString("number");
                        recipient = next == null ? null : account(next.optString("bank"),number.substring(number.length()-4),"N•• M•• A••");
                        supported = true;
                        revision++;
                    } else if (action.equals("withdraw")) {
                        available -= body.optLong("amount");
                        rows.add(0,payout(rows.isEmpty() ? 88 : rows.get(0).optLong("id")+1,"pending",body.optLong("amount"),System.currentTimeMillis()/1000));
                        set(rows.get(0),"bank",recipient.optString("bank"));
                        set(rows.get(0),"suffix",recipient.optString("suffix"));
                    } else {
                        for (JSONObject row : rows) if (row.optLong("id") == id) found = row;
                        if (found == null) { panel.failure(404); return; }
                        if (action.equals("cancel")) {
                            available += found.optLong("amount");
                            JSONObject cancelled = payout(id,"cancelled",found.optLong("amount"),found.optLong("created"));
                            set(cancelled,"bank",found.optString("bank"));
                            set(cancelled,"suffix",found.optString("suffix"));
                            rows.set(rows.indexOf(found),cancelled);
                            found = null;
                        } else if (action.equals("report")) {
                            JSONArray events = new JSONArray();
                            put(events,"sent",System.currentTimeMillis()/1000);
                            set(found,"case",object("state","new","returned",false,"version",1,"due",System.currentTimeMillis()/1000+86_400,"events",events));
                            set(found,"can_report",false);
                        }
                    }
                }
                JSONObject reply = state(found);
                // Saving an account is answered without the withdrawals, as the real server does.
                if (account) { reply.remove("withdrawals"); reply.remove("funds"); }
                panel.receive(reply);
            });
        }

        private JSONObject state(JSONObject found) {
            long held = 0, paid = 0;
            for (JSONObject row : rows) {
                if (PayoutView.open(row.optString("state"))) held += row.optLong("amount");
                if (row.optString("state").equals("paid")) paid += row.optLong("amount");
            }
            JSONObject result = object("account_scope","mau","revision",String.format("%032x",revision),
                    "recipient",recipient == null ? JSONObject.NULL : recipient,"supported",recipient != null && supported,
                    "funds",object("available_vnd",available,"reserved_vnd",held,"paid_vnd",paid),"withdrawals",new JSONArray(rows));
            if (found != null) set(result,"found",found);
            return result;
        }
    }

    private static JSONObject account(String bank, String suffix, String initials) {
        return object("bank",bank,"suffix",suffix,"initials",initials);
    }

    static JSONObject payout(long id, String state, long amount, long created) {
        JSONArray events = new JSONArray();
        put(events,"pending",created);
        if (state.matches("processing|transferring|uncertain|paid|declined")) put(events,"processing",created+600);
        if (state.matches("transferring|uncertain|paid")) put(events,"transferring",created+1_500);
        if (!state.matches("pending|processing|transferring")) put(events,state,created+2_100);
        return object("id",id,"state",state,"amount",amount,"bank",id % 3 == 0 ? "Vietcombank" : id % 3 == 1 ? "MB Bank" : "Agribank","suffix","6789",
                "created",created,"updated",events.optJSONObject(events.length()-1).optLong("happened"),"events",events,
                "reason",state.equals("declined") ? "Số tài khoản không đúng tên người nhận." : JSONObject.NULL,
                "reference",state.equals("paid") ? "FT26358"+(100_000+id) : JSONObject.NULL,"case",JSONObject.NULL,"can_report",state.equals("paid"));
    }

    private static void put(JSONArray events, String step, long when) { events.put(object("state",step,"kind",step,"happened",when)); }

    static void set(JSONObject target, String key, Object value) {
        try { target.put(key,value); } catch (JSONException e) { throw new IllegalArgumentException(e); }
    }

    static JSONObject object(Object... pairs) {
        JSONObject result = new JSONObject();
        for (int i=0; i<pairs.length; i+=2) set(result,(String)pairs[i],pairs[i+1]);
        return result;
    }
}
