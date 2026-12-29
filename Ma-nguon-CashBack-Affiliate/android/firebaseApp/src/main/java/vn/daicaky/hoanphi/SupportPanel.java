package vn.daicaky.hoanphi;

import android.app.DatePickerDialog;
import android.text.InputFilter;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.RadioGroup;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.time.LocalDate;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.UUID;
import java.util.function.Consumer;

import static vn.daicaky.hoanphi.Ui.*;

final class SupportPanel {
    interface Transport {
        void send(SupportPanel panel, String action, JSONObject body, String cursor);
    }

    private enum Page { FIND, HISTORY, FORM }

    private static final DateTimeFormatter DATE = DateTimeFormatter.ofPattern("dd/MM/yyyy");
    private final Ui ui;
    private final Runnable redraw, exit, links;
    private final Consumer<JSONObject> details;
    private final Transport transport;
    /** Opens the phone's picker. The chosen picture comes back through photoReady. */
    private final Consumer<SupportPanel> photos;
    private final SupportCenter center;
    private final ArrayList<JSONObject> tickets = new ArrayList<>();
    private Page page = Page.FIND;
    /** The page under the form. Null when the form was opened from an order, so leaving it leaves support. */
    private Page under;
    private boolean historyFromFind, findFromGuide, busy, loaded, submitting, readingPhoto;
    private String scope, next, warning = "";
    /** Where the page of requests being loaded starts, so that a failed load is repeated and not skipped. */
    private String asked;
    /** A request to write once the account is known. */
    private String waiting;

    private String code = "";
    private JSONObject result;
    private EditText codeField;

    /** The order the draft was opened for. The code in the form may be edited afterwards. */
    private String draftFor = "";
    private String topic = "", draftCode = "", day = "", note = "", key = "";
    private SupportPhoto photo;
    private EditText draftField, notes;
    private TextView topicProblem;

    /** The request that gets a picture, or null for the form. */
    private String attachRef;
    private SupportPhoto attaching;
    /** Shows a chosen picture that has not been sent yet. */
    private android.app.Dialog confirming;
    private int scrollBefore;

    /** Reports about withdrawals and the transfers that can still be reported, or null until they are loaded. */
    private JSONObject payouts;
    /** Opens one withdrawal, on the report form when true. Without a number it opens the list. */
    private final java.util.function.ObjLongConsumer<Boolean> withdrawal;
    boolean hidden;

    SupportPanel(Ui ui, Runnable redraw, Runnable exit, Runnable links,
                 Consumer<JSONObject> details, Transport transport, String scope, CashbackGuide handbook, java.util.function.ObjLongConsumer<Boolean> withdrawal,
                 Consumer<SupportPanel> photos) {
        this.ui = ui;
        center = new SupportCenter(ui,redraw,() -> {
            if (busy) return;
            if (draftCode.isEmpty()) draftCode = code;
            write("",page);
        },handbook,()->{
            if (loaded || busy) redraw.run();
            else history();
        });
        this.withdrawal = withdrawal;
        this.redraw = redraw;
        this.exit = exit;
        this.links = links;
        this.details = details;
        this.transport = transport;
        this.photos = photos;
        this.scope = scope;
    }

    void start(String initialCode, boolean history) {
        if (initialCode != null) code = SupportText.code(initialCode);
        if (history && !code.isEmpty()) {
            about(code);
            write("",null);
        } else if (history) history();
        else if (!code.isEmpty()) lookup();
        else redraw.run();
    }

    /** Back from a withdrawal opened here. What was reported there belongs in the list. */
    void returned() {
        if (topic.equals(SupportText.PAYOUT)) topic = "";
        page = Page.HISTORY;
        center.reset();
        if (busy) redraw.run(); else history();
    }

    private void openPayout(boolean report, long id) {
        // What becomes of the picture is shown here, not on top of the withdrawals.
        if (readingPhoto || attaching != null) photoWork();
        else withdrawal.accept(report,id);
    }

    void openGuide() {
        page = Page.HISTORY;
        center.openGuide();
    }

    void lookupFromGuide() {
        if (busy) return;
        findFromGuide = true;
        page = Page.FIND;
        warning = "";
        redraw.run();
    }

    void back() {
        if (page == Page.FORM) { leaveForm(); return; }
        if (page == Page.HISTORY && center.back()) return;
        if (!busy && page == Page.FIND && findFromGuide) {
            findFromGuide = false;
            page = Page.HISTORY;
            warning = "";
            redraw.run();
        } else if (!busy && page == Page.HISTORY && historyFromFind) {
            page = Page.FIND;
            historyFromFind = false;
            warning = "";
            redraw.run();
        } else exit.run();
    }

    private void request(String action, JSONObject body, String cursor) {
        if (busy) return;
        busy = true;
        if (action.equals("history")) asked = cursor;
        warning = "";
        scrollBefore = ui.scroll.getScrollY();
        redraw.run();
        if (cursor != null) ui.scroll.post(() -> ui.scroll.scrollTo(0,scrollBefore));
        transport.send(this, action, body, cursor);
    }

    /** Draw again without moving the page under the reader. */
    private void refresh() {
        int at = ui.scroll.getScrollY();
        redraw.run();
        ui.scroll.post(() -> ui.scroll.scrollTo(0,at));
    }

    void failure(int status) {
        busy = submitting = false;
        waiting = null;
        warning = SupportText.error(status);
        SupportPhoto unsent = attaching;
        attaching = null;
        if (status == 401) {
            result = null;
            tickets.clear();
            payouts = null;
            loaded = false;
            scope = null;
            if (page == Page.FORM) {
                page = Page.HISTORY;
                center.reset();
            }
        } else if (unsent != null) {
            String problem = warning;
            warning = "";
            refresh();
            attach(attachRef,unsent,problem);
            return;
        }
        redraw.run();
    }

    void receive(JSONObject data, String action, boolean append) {
        busy = false;
        scope = data.optString("account_scope");
        if ("attach".equals(action)) {
            if (!data.optBoolean("attached")) throw new IllegalArgumentException();
            attaching = null;
            for (JSONObject ticket : tickets) if (ticket.optString("reference").equals(attachRef)) {
                try { ticket.put("has_photo",true); } catch (JSONException e) { throw new IllegalArgumentException(e); }
            }
            refresh();
            ui.info("Đã gửi ảnh","CashBack Affiliate đã nhận ảnh cho yêu cầu "+attachRef+".");
        } else if ("lookup".equals(action)) {
            if (!data.has("order")) throw new IllegalArgumentException();
            if (!data.isNull("order")) OrderPanel.validateOrder(data.optJSONObject("order"));
            result = data;
            redraw.run();
        } else if ("create".equals(action)) {
            JSONObject ticket = data.optJSONObject("ticket");
            validate(ticket);
            submitting = false;
            clearDraft();
            if (code.equals(ticket.optString("code"))) code = "";
            result = null;
            page = Page.HISTORY;
            tickets.removeIf(old -> old.optString("reference").equals(ticket.optString("reference")));
            tickets.add(0,ticket);
            center.reset();
            redraw.run();
            showTicket(ticket, data.optBoolean("existing") ? "Đã có yêu cầu" : "Đã gửi yêu cầu");
        } else {
            JSONArray items = data.optJSONArray("items");
            if (items == null) throw new IllegalArgumentException();
            ArrayList<JSONObject> pageItems = new ArrayList<>();
            for (int i=0; i<items.length(); i++) {
                JSONObject ticket = items.optJSONObject(i);
                validate(ticket);
                pageItems.add(ticket);
            }
            if (!append) tickets.clear();
            SupportText.merge(tickets,pageItems,ticket -> ticket.optString("reference"));
            if (!append) payouts = data.optJSONObject("payouts");
            asked = null;
            next = data.isNull("next_cursor") ? null : data.optString("next_cursor");
            loaded = true;
            if (waiting != null) {
                String chosen = waiting;
                waiting = null;
                write(chosen,Page.HISTORY);
                return;
            }
            redraw.run();
            if (append) ui.scroll.post(() -> ui.scroll.scrollTo(0,scrollBefore));
        }
    }

    private void validate(JSONObject ticket) {
        if (ticket == null || !ticket.optString("reference").matches("YC[A-F0-9]{10}"))
            throw new IllegalArgumentException();
        SupportText.state(ticket.optString("state"));
        SupportText.issue(ticket.optString("topic"));
    }

    void render() {
        // Whatever was typed survives a redraw, no matter who asked for it.
        if (draftField != null) rememberDraft();
        codeField = draftField = notes = null;
        switch (page) {
            case HISTORY -> center.render(busy,this::back,this::historySection);
            case FORM -> form();
            case FIND -> {
                ui.header("Tìm đơn thất lạc",this::back);
                showWarning();
                find();
            }
        }
    }

    private void showWarning() {
        if (warning.isEmpty()) return;
        TextView message = ui.text(ui.body, warning, 14, ERROR, true);
        message.setBackground(ui.shape(ROSE, 16));
        message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ui.margin(message,14,2,10);
        ui.pad(message,14,12);
    }

    // Search for a missing order

    private void find() {
        LinearLayout search = ui.card(4);
        codeField = ui.field(search, "Mã đơn Shopee hoặc mã thanh toán", "Nhập đầy đủ mã đơn",
                InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        codeField.setText(code);
        codeField.setSelection(code.length());
        codeField.setEnabled(!busy);
        codeField.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
        codeField.setOnEditorActionListener((v,id,e) -> {
            if (id != EditorInfo.IME_ACTION_SEARCH) return false;
            lookup();
            return true;
        });
        BusyButton check = new BusyButton(ui,search,"Tra cứu đơn",0,true,this::lookup);
        if (busy) check.busy("Đang tìm…");
        if (result != null) { found(); return; }
        LinearLayout tips = ui.card(13);
        ui.text(tips, "Lấy mã ở đâu?", 16, INK, true);
        ui.margin(ui.text(tips, "Trong Shopee, vào Tôi → Đơn mua. Mở đơn cần kiểm tra và sao chép mã đơn hàng.",
                14, SOFT, false),0,6,10);
        ui.text(tips, "Đơn mới có thể mất 24–48 giờ để xuất hiện. Trước khi gửi yêu cầu, hãy xem lại link đã dùng.", 14, SOFT, false);
        TextView made = ui.action(tips,"Xem link đã tạo",MINT,GREEN,links);
        ui.margin(made,0,12,0);
        made.setEnabled(!busy);
        LinearLayout help = ui.card(13);
        ui.pad(help,14,6);
        ui.item(help,R.drawable.ic_head,"Trung tâm hỗ trợ","Xem các yêu cầu đã gửi và phản hồi",this::openCenter);
    }

    private void rememberCode() {
        if (codeField == null) return;
        String input = SupportText.code(codeField.getText().toString());
        if (input.equals(code)) return;
        code = input;
        result = null;
    }

    private void lookup() {
        if (busy) return;
        rememberCode();
        if (code.isEmpty()) {
            if (codeField != null) ui.problem(codeField,"Nhập đầy đủ mã đơn, chỉ gồm chữ cái và chữ số.");
            return;
        }
        result = null;
        HashMap<String,String> body = new HashMap<>();
        body.put("code",code);
        request("lookup",new JSONObject(body),null);
    }

    private void found() {
        JSONObject order = result.optJSONObject("order");
        LinearLayout card = ui.card(14);
        boolean found = order != null, several = result.optBoolean("ambiguous");
        card.setBackground(ui.shape(found ? MINT : CREAM,22));
        ui.text(card,found ? "Đã tìm thấy đơn" : several ? "Cần kiểm tra thêm" : "Chưa tìm thấy đơn",17,found ? GREEN : GOLD,true);
        ui.margin(ui.text(card,code,15,INK,true),0,5,7);
        ui.text(card,found ? OrderText.label(order.optString("purchase_status"))
                : several ? "Mã này khớp với nhiều đơn. Gửi yêu cầu để CashBack Affiliate kiểm tra giúp bạn."
                : "Đơn mới có thể mất 24–48 giờ để xuất hiện. Hãy xem lại mã. Nếu đã quá 48 giờ, gửi yêu cầu để CashBack Affiliate kiểm tra.",
                14,found ? SOFT : INK,false);
        ui.margin(ui.text(card,OrderText.sync(result.optLong("last_sync_at")),13,SOFT,false),0,9,0);
        if (result.optBoolean("sync_failed")) ui.margin(ListState.stale(ui,card),0,4,0);
        if (found) ui.margin(ui.primary(card,"Xem chi tiết đơn",() -> {
            if (sameCode()) details.accept(order);
        }),0,13,0);
        TextView report = found ? ui.action(card,"Báo vấn đề về đơn",WHITE,GREEN,() -> { if (sameCode()) report(""); })
                : ui.primary(card,"Gửi yêu cầu kiểm tra",() -> { if (sameCode()) report("missing"); });
        ui.margin(report,0,found ? 9 : 13,0);
    }

    /** The result belongs to one code. When the field holds another one, that one is searched first. */
    private boolean sameCode() {
        if (code.equals(SupportText.code(codeField.getText().toString()))) return true;
        lookup();
        return false;
    }

    private void openCenter() {
        if (busy) return;
        rememberCode();
        findFromGuide = false;
        historyFromFind = true;
        center.reset();
        history();
    }

    // Write a request

    void report(String choice) {
        if (busy) return;
        rememberCode();
        about(code);
        write(choice,page);
    }

    /** An unfinished request is kept, unless this one is about another order. */
    private void about(String order) {
        if (order.isEmpty()) return;
        if (!SupportText.sameDraft(order,draftFor,draftCode)) clearDraft();
        draftFor = order;
        if (SupportText.code(draftCode).isEmpty()) draftCode = order;
    }

    private void write(String choice, Page from) {
        if (scope == null || scope.isEmpty()) {
            center.reset();
            waiting = choice;
            history();
            return;
        }
        if (!choice.isEmpty() && topic.equals(SupportText.PAYOUT)) topic = "";
        // The suggested problem never replaces one the reader already chose.
        if (!choice.isEmpty() && topic.isEmpty()) {
            topic = choice;
            key = "";
        }
        under = from;
        warning = "";
        page = Page.FORM;
        redraw.run();
    }

    private void clearDraft() {
        topic = draftFor = draftCode = day = note = key = "";
        photo = null;
    }

    private void leaveForm() {
        if (submitting || readingPhoto) return;
        rememberDraft();
        if (under == null && (!note.isEmpty() || photo != null)) {
            LinearLayout sheet = ui.sheet("Bỏ yêu cầu đang viết?");
            ui.margin(ui.text(sheet,"Yêu cầu chưa được gửi. Ghi chú và ảnh sẽ mất.",15,SOFT,false),0,10,16);
            ui.primary(sheet,"Viết tiếp",ui::close);
            ui.margin(ui.action(sheet,"Bỏ yêu cầu",ROSE,ERROR,() -> { ui.close(); exit.run(); }),0,9,0);
            return;
        }
        if (under == null) { exit.run(); return; }
        page = under;
        warning = "";
        if (topic.equals(SupportText.PAYOUT)) topic = "";
        redraw.run();
    }

    /** Something here would be lost if another page took its place now. */
    boolean writing() {
        rememberDraft();
        return submitting || readingPhoto || attaching != null
                || page == Page.FORM && (photo != null || SupportText.started(topic.equals(SupportText.PAYOUT) ? "" : topic,draftCode,draftFor,day,note))
                || confirming != null && confirming.isShowing()
                || page == Page.FIND && codeField != null && SupportText.searching(codeField.getText().toString(),result == null ? "" : code);
    }

    private void rememberDraft() {
        if (draftField == null) return;
        String input = draftField.getText().toString().trim();
        String text = notes.getText().toString();
        if (!draftCode.equals(input) || !note.equals(text)) key = "";
        draftCode = input;
        note = text;
    }

    private void form() {
        ImageView leave = ui.header("Tạo yêu cầu hỗ trợ",this::back);
        if (submitting) {
            leave.setVisibility(View.INVISIBLE);
            ui.working(ui.card(4),"Đang gửi yêu cầu…");
            return;
        }
        showWarning();
        LinearLayout topics = ui.card(4);
        ui.text(topics,"Bạn cần kiểm tra vấn đề gì?",16,INK,true);
        RadioGroup options = ui.add(topics,new RadioGroup(ui.a),-1,-2);
        ui.margin(options,0,4,0);
        int payout = SupportText.TOPICS.length+1;
        ui.margin(ui.text(options,"Rút tiền",13,SOFT,true),0,8,0);
        ui.choice(options,payout,SupportText.issue(SupportText.PAYOUT),SupportText.hint(SupportText.PAYOUT))
                .setChecked(topic.equals(SupportText.PAYOUT));
        ui.margin(ui.text(options,"Đơn Shopee",13,SOFT,true),0,10,0);
        for (int i=0; i<SupportText.TOPICS.length; i++)
            ui.choice(options,i+1,SupportText.issue(SupportText.TOPICS[i]),SupportText.hint(SupportText.TOPICS[i]))
                    .setChecked(SupportText.TOPICS[i].equals(topic));
        topicProblem = ui.text(topics,"Chọn một vấn đề.",14,ERROR,false);
        topicProblem.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        topicProblem.setVisibility(View.GONE);
        TextView problem = topicProblem;
        options.setOnCheckedChangeListener((group,id) -> {
            if (id < 1) return;
            boolean before = topic.equals(SupportText.PAYOUT), now = id == payout;
            topic = now ? SupportText.PAYOUT : SupportText.TOPICS[id-1];
            key = "";
            problem.setVisibility(View.GONE);
            // Only the chosen kind of problem has its fields on the page.
            if (before != now) group.post(() -> {
                if (page != Page.FORM) return;
                if (now && !loaded && !busy) request("history",null,null);
                else refresh();
            });
        });
        if (topic.equals(SupportText.PAYOUT)) { transfers(); return; }

        LinearLayout order = ui.card(13);
        draftField = ui.field(order,"Mã đơn Shopee hoặc mã thanh toán","Nhập đầy đủ mã đơn",
                InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        draftField.setText(draftCode);
        draftField.setSelection(draftField.length());
        ui.margin(ui.text(order,"Lấy mã trong Shopee: Tôi → Đơn mua → Chi tiết đơn hàng.",13,SOFT,false),0,0,14);
        date(order);
        notes = ui.field(order,"Ghi chú (không bắt buộc)","Tên sản phẩm, giờ đặt hoặc điều bạn thấy sai",
                InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        notes.setFilters(new InputFilter[]{new InputFilter.LengthFilter(300)});
        notes.setSingleLine(false);
        notes.setMinLines(2);
        notes.setMaxLines(5);
        notes.setGravity(Gravity.START | Gravity.TOP);
        ui.pad(notes,13,13);
        notes.setText(note);
        ui.text(order,"Không gửi link, mật khẩu, mã OTP hay thông tin ngân hàng.",13,SOFT,false);

        LinearLayout picture = ui.card(13);
        ui.text(picture,"Ảnh đơn hàng (không bắt buộc)",14,SOFT,true);
        if (readingPhoto) ui.working(picture,"Đang đọc ảnh…");
        else if (photo == null) ui.margin(ui.action(picture,"Đính kèm ảnh",MINT,GREEN,() -> pickPhoto(null)),0,9,8);
        else {
            preview(picture,photo);
            LinearLayout actions = ui.row(picture);
            ui.margin(actions,0,0,8);
            ui.flex(ui.action(actions,"Đổi ảnh",MINT,GREEN,() -> pickPhoto(null)));
            TextView remove = ui.action(actions,"Gỡ ảnh",LIGHT,ERROR,() -> {
                photo = null;
                key = "";
                refresh();
            });
            ui.flex(remove);
            ((LinearLayout.LayoutParams)remove.getLayoutParams()).setMarginStart(ui.dp(9));
        }
        ui.text(picture,"Che địa chỉ, số điện thoại và thông tin thanh toán trước khi chọn ảnh.",13,SOFT,false);
        ui.margin(ui.note(ui.body,"CashBack Affiliate trả lời trong mục Yêu cầu của tôi."),18,12,14);
        TextView review = ui.bottom("Kiểm tra trước khi gửi",this::confirm);
        review.setEnabled(!readingPhoto);
        if (readingPhoto) review.setAlpha(.45f);
    }

    /** The transfers that can be reported. The form itself lies on the withdrawal, next to its bank code. */
    private void transfers() {
        if (busy) { ui.working(ui.card(13),"Đang tải lệnh rút…"); return; }
        if (!loaded) {
            ui.margin(ui.action(ui.body,"Tải lệnh rút",WHITE,GREEN,() -> request("history",null,null)),14,12,0);
            return;
        }
        java.util.List<JSONObject> choices = rows("choices");
        if (choices.isEmpty()) {
            LinearLayout none = ui.card(13);
            // A computer that runs an earlier version sends no list, which says nothing about the withdrawals.
            ui.text(none,payouts == null ? "Chọn trong danh sách lệnh rút" : "Không có lệnh nào để báo",16,INK,true);
            ui.margin(ui.text(none,payouts == null ? "Mở lệnh rồi bấm Chưa nhận được tiền." : "Bạn báo được trong 30 ngày sau khi lệnh ghi là đã chuyển khoản. Lệnh đang xử lý thì ví vẫn giữ tiền.",
                    14,SOFT,false),0,4,12);
            ui.action(none,"Xem lệnh rút",MINT,GREEN,() -> openPayout(false,0));
            return;
        }
        LinearLayout card = ui.card(13);
        ui.pad(card,16,8);
        ui.margin(ui.text(card,"Lệnh rút nào?",16,INK,true),0,6,2);
        for (JSONObject row : choices)
            ui.item(card,R.drawable.ic_bank,"L"+row.optLong("id")+" · "+OrderText.amount(row.optLong("amount"),hidden),
                    RecipientText.account(row.optString("bank"),row.optString("suffix"))+"\nGhi nhận đã chuyển "
                            +PayoutView.shortTime(row.optLong("updated")),() -> openPayout(true,row.optLong("id")));
    }

    private java.util.List<JSONObject> rows(String name) {
        ArrayList<JSONObject> rows = new ArrayList<>();
        JSONArray list = payouts == null ? null : payouts.optJSONArray(name);
        for (int i=0; list != null && i<list.length(); i++) {
            JSONObject row = list.optJSONObject(i);
            if (row != null && row.optLong("id") > 0) rows.add(row);
        }
        return rows;
    }

    /** Looks like the fields around it, but opens the calendar. */
    private void date(LinearLayout parent) {
        ui.margin(ui.text(parent,"Ngày đặt hàng (nếu nhớ)",14,SOFT,true),0,0,7);
        LinearLayout row = ui.row(parent);
        row.setBackground(ui.shape(LIGHT,16));
        row.setMinimumHeight(ui.dp(52));
        ui.margin(row,0,0,13);
        TextView value = ui.text(row,"",15,INK,false);
        ui.flex(value);
        value.setMinHeight(ui.dp(52));
        value.setGravity(Gravity.CENTER_VERTICAL);
        ui.pad(value,13,8);
        ImageView clear = ui.iconButton(row,R.drawable.ic_clear,"Bỏ ngày đặt",0,SOFT,() -> {});
        Runnable show = () -> {
            value.setText(day.isEmpty() ? "Chọn ngày" : LocalDate.parse(day).format(DATE));
            value.setTextColor(ui.fg(day.isEmpty() ? SOFT : INK));
            clear.setVisibility(day.isEmpty() ? View.GONE : View.VISIBLE);
        };
        ui.click(clear,() -> { day = key = ""; show.run(); });
        ui.click(value,() -> chooseDay(show));
        show.run();
    }

    private void chooseDay(Runnable show) {
        LocalDate current = day.isEmpty() ? LocalDate.now(OrderNotice.ZONE) : LocalDate.parse(day);
        DatePickerDialog picker = new DatePickerDialog(ui.a,ui.dark() ? android.R.style.Theme_Material_Dialog_Alert
                : android.R.style.Theme_Material_Light_Dialog_Alert,(v,y,m,d) -> {
            day = LocalDate.of(y,m+1,d).toString();
            key = "";
            show.run();
        },current.getYear(),current.getMonthValue()-1,current.getDayOfMonth());
        picker.getDatePicker().setMaxDate(System.currentTimeMillis());
        picker.show();
    }

    private void confirm() {
        if (busy) return;
        rememberDraft();
        String normalized = SupportText.code(draftCode), text = SupportText.clean(note);
        boolean noted = SupportText.validNote(text);
        // The last message shown is the first field on the page.
        if (!noted) ui.problem(notes,"Bỏ đường dẫn và ký tự đặc biệt khỏi ghi chú.");
        if (normalized.isEmpty()) ui.problem(draftField,"Nhập đầy đủ mã đơn, chỉ gồm chữ cái và chữ số.");
        if (topic.isEmpty()) {
            topicProblem.setVisibility(View.VISIBLE);
            ui.scroll.post(() -> ui.scroll.smoothScrollTo(0,0));
        }
        if (!noted || normalized.isEmpty() || topic.isEmpty()) return;
        if (!draftCode.equals(normalized)) draftField.setText(normalized);
        if (!note.equals(text)) notes.setText(text);
        rememberDraft();
        LinearLayout sheet = ui.sheet("Kiểm tra yêu cầu");
        ui.pair(sheet,"Vấn đề",SupportText.issue(topic),INK);
        ui.pair(sheet,"Mã đơn",draftCode,INK);
        if (!day.isEmpty()) ui.pair(sheet,"Ngày đặt",LocalDate.parse(day).format(DATE),INK);
        noteText(sheet,"Ghi chú",note);
        if (photo != null) preview(sheet,photo);
        ui.margin(ui.text(sheet,"Gửi yêu cầu để CashBack Affiliate kiểm tra. Tiền hoàn không được cộng ngay khi gửi.",14,SOFT,false),0,8,0);
        ui.margin(ui.primary(sheet,"Gửi yêu cầu",this::submit),0,15,0);
        ui.margin(ui.action(sheet,"Sửa lại",LIGHT,GREEN,ui::close),0,8,0);
    }

    private void noteText(LinearLayout parent, String label, String text) {
        if (text.isEmpty()) return;
        ui.margin(ui.text(parent,label,14,SOFT,false),0,7,2);
        ui.margin(ui.text(parent,text,15,INK,false),0,0,8);
    }

    private void submit() {
        if (busy) return;
        ui.close();
        if (key.isEmpty()) key = UUID.randomUUID().toString().replace("-","");
        HashMap<String,String> body = new HashMap<>();
        body.put("code",draftCode);
        body.put("topic",topic);
        body.put("ordered_on",day);
        body.put("note",note);
        if (photo != null) body.put("photo",photo.encoded());
        body.put("key",key);
        body.put("account_scope",scope);
        submitting = true;
        request("create",new JSONObject(body),null);
    }

    // Pictures

    private void pickPhoto(String reference) {
        if (busy) return;
        if (reference == null) rememberDraft();
        attachRef = reference;
        photos.accept(this);
    }

    void startReadingPhoto() {
        readingPhoto = busy = true;
        warning = "";
        refresh();
        if (attachRef != null) photoWork();
    }

    private void photoWork() {
        ui.working(ui.sheet("Bổ sung ảnh"),readingPhoto ? "Đang đọc ảnh…" : "Đang gửi ảnh…");
    }

    void photoReady(SupportPhoto selected) {
        readingPhoto = busy = false;
        if (selected == null && attachRef != null) {
            refresh();
            ui.info("Không đọc được ảnh","Hãy thử một ảnh chụp màn hình khác.");
            return;
        }
        if (selected == null) warning = "Không đọc được ảnh. Hãy thử một ảnh chụp màn hình khác.";
        else if (attachRef == null) {
            photo = selected;
            key = "";
        }
        if (selected == null) redraw.run();
        else refresh();
        if (selected != null && attachRef != null) attach(attachRef,selected,"");
    }

    private void preview(LinearLayout parent, SupportPhoto attachment) {
        ImageView image = new ImageView(ui.a);
        image.setContentDescription("Ảnh đơn hàng đã chọn");
        image.setImageBitmap(attachment.preview());
        image.setScaleType(ImageView.ScaleType.FIT_CENTER);
        image.setBackground(ui.shape(LIGHT,14));
        parent.addView(image,new LinearLayout.LayoutParams(-1,ui.dp(190)));
        ui.margin(image,0,10,10);
    }

    private void attach(String reference, SupportPhoto selected, String problem) {
        LinearLayout sheet = ui.sheet("Bổ sung ảnh");
        confirming = ui.dialog;
        if (!problem.isEmpty()) ui.margin(ui.text(sheet,problem,14,ERROR,true),0,8,0);
        preview(sheet,selected);
        ui.margin(ui.text(sheet,"Kiểm tra để ảnh không lộ thông tin riêng tư. Mỗi yêu cầu chỉ nhận một ảnh và không đổi được sau khi gửi.",
                14,SOFT,false),0,0,14);
        ui.primary(sheet,"Gửi ảnh",() -> {
            if (busy) return;
            ui.close();
            HashMap<String,String> body = new HashMap<>();
            body.put("reference",reference);
            body.put("account_scope",scope);
            body.put("photo",selected.encoded());
            attaching = selected;
            request("attach",new JSONObject(body),null);
            ui.scroll.post(() -> ui.scroll.scrollTo(0,scrollBefore));
            photoWork();
        });
        ui.margin(ui.action(sheet,"Hủy",LIGHT,GREEN,ui::close),0,8,0);
    }

    // Requests already sent

    private void history() {
        page = Page.HISTORY;
        request("history",null,null);
    }

    private void historySection() {
        LinearLayout row = ui.row(ui.body);
        ui.margin(row,14,14,0);
        ui.flex(ui.text(row,"Yêu cầu của tôi",17,INK,true));
        int all = tickets.size()+rows("reports").size();
        if (loaded && warning.isEmpty() && all > 0)
            ui.text(row,all + (next == null ? "" : "+") + " yêu cầu",13,SOFT,false);
        ImageView reload = ui.iconButton(row,R.drawable.ic_refresh,"Tải lại yêu cầu",0,GREEN,this::history);
        reload.setEnabled(!busy);
        if (busy) reload.setAlpha(.45f);
        // The next part failed: the rows stay, and the button below them says what happened.
        boolean part = !busy && !warning.isEmpty() && asked != null;
        if (!warning.isEmpty() && !part) ListState.problem(ui,ui.body,warning,busy,this::history);
        renderTickets();
        if (part) {
            TextView problem = ui.notice(ui.body);
            ui.margin(problem,14,12,0);
            ui.tell(problem,warning,Tone.DANGER);
        }
        if (busy) {
            if (all > 0) ui.note(ui.body,"Đang tải yêu cầu…");
        } else if (part || warning.isEmpty() && (next != null || !loaded))
            ui.margin(ui.action(ui.body,part ? "Thử lại" : next != null ? "Xem thêm" : "Xem tất cả yêu cầu",WHITE,GREEN,
                    () -> request("history",null,loaded ? next : null)),14,12,0);
    }

    private void renderTickets() {
        java.util.List<JSONObject> reports = rows("reports");
        boolean none = tickets.isEmpty() && reports.isEmpty();
        if (none && busy) { Skeleton.requests(ui,ui.body); return; }
        if (none && loaded && warning.isEmpty()) {
            LinearLayout empty = ui.card(5);
            empty.setGravity(Gravity.CENTER_HORIZONTAL);
            ui.pad(empty,20,26);
            ui.icon(empty,R.drawable.support_empty,66,0);
            TextView heading = ui.text(empty,"Bạn chưa có yêu cầu nào",15,INK,true);
            heading.setGravity(Gravity.CENTER);
            ui.margin(heading,0,8,0);
            ui.note(empty,"Khi bạn gửi yêu cầu, tiến độ xử lý và phản hồi sẽ hiển thị tại đây.");
        }
        if (!none) {
            LinearLayout card = ui.card(5);
            ui.pad(card,16,4);
            for (JSONObject item : SupportText.arrange(reports,tickets,
                    report -> PayoutCase.open(report.optString("state")),item -> item.optLong("updated"))) {
                if (card.getChildCount() > 0) ui.add(card,new View(ui.a),-1,1).setBackgroundColor(ui.bg(LINE));
                if (item.has("reference")) entry(card,item); else payout(card,item);
            }
        }
    }

    /** The answer may name the bank account, so it is only read on the withdrawal, which keeps out screenshots. */
    private void payout(LinearLayout card, JSONObject report) {
        String state = report.optString("state");
        boolean refunded = report.optBoolean("refunded");
        entry(card,"Chưa nhận được tiền",PayoutCase.name(state,refunded),PayoutCase.tone(state,refunded),
                "Lệnh rút L"+report.optLong("id")+" · "+OrderText.amount(report.optLong("amount"),hidden),
                report,"",() -> openPayout(false,report.optLong("id")));
    }

    private void entry(LinearLayout card, JSONObject ticket) {
        String state = ticket.optString("outcome",ticket.optString("state"));
        entry(card,SupportText.issue(ticket.optString("topic")),SupportText.state(state),Tone.request(state),
                "Đơn " + ticket.optString("code"),ticket,ticket.optString("reply"),() -> showTicket(ticket,""));
    }

    private void entry(LinearLayout card, String heading, String state, Tone tone, String about, JSONObject item,
                       String reply, Runnable open) {
        LinearLayout row = ui.column(card);
        ui.pad(row,0,13);
        boolean large = ui.largeText();
        LinearLayout top = large ? ui.column(row) : ui.row(row);
        TextView title = ui.text(top,heading,16,INK,true);
        if (!large) ui.flex(title);
        TextView tag = badge(top,state,tone);
        if (large) ui.margin(tag,0,5,2);
        ui.margin(ui.text(row,about,14,SOFT,false),0,4,0);
        ui.margin(ui.text(row,"Cập nhật " + OrderText.moment(item.optLong("updated")),13,SOFT,false),0,2,0);
        if (!reply.isEmpty()) {
            TextView answer = ui.text(row,"Trả lời: " + reply,14,INK,false);
            answer.setMaxLines(2);
            answer.setEllipsize(android.text.TextUtils.TruncateAt.END);
            ui.margin(answer,0,6,0);
        }
        ui.click(row,open);
        row.setEnabled(!busy);
    }

    private TextView badge(LinearLayout row, String state, Tone tone) {
        TextView badge = ui.text(row,state,13,tone.text,true);
        badge.getLayoutParams().width = -2;
        badge.setBackground(ui.shape(tone.surface,16));
        ui.pad(badge,9,4);
        return badge;
    }

    /** sent is the outcome of a request that was just made, or empty for one picked from the list. */
    private void showTicket(JSONObject ticket, String sent) {
        String issue = SupportText.issue(ticket.optString("topic")), reference = ticket.optString("reference");
        LinearLayout sheet = ui.sheet(sent.isEmpty() ? issue : sent);
        LinearLayout row = ui.row(sheet);
        ui.margin(row,0,8,10);
        ui.flex(ui.text(row,"Yêu cầu " + reference,14,SOFT,false));
        String state = ticket.optString("outcome",ticket.optString("state"));
        badge(row,SupportText.state(state),Tone.request(state));
        if (sent.equals("Đã có yêu cầu"))
            ui.margin(ui.text(sheet,SupportText.existing(ticket.optString("state")),15,INK,false),0,0,12);

        String reply = ticket.optString("reply");
        LinearLayout box = ui.column(sheet);
        ui.margin(box,0,0,10);
        box.setBackground(ui.shape(LIGHT,16));
        ui.pad(box,14,12);
        ui.text(box,reply.isEmpty() ? "Chưa có trả lời" : "CashBack Affiliate trả lời",14,SOFT,true);
        ui.margin(ui.text(box,reply.isEmpty() ? "Câu trả lời sẽ hiện ở đây. Bạn có thể mở lại từ mục Yêu cầu của tôi." : reply,15,INK,false),0,3,0);

        ui.pair(sheet,"Mã đơn",ticket.optString("code"),INK);
        if (!sent.isEmpty()) ui.pair(sheet,"Vấn đề",issue,INK);
        String date = ticket.optString("ordered_on");
        if (!date.isEmpty()) ui.pair(sheet,"Ngày đặt",LocalDate.parse(date).format(DATE),INK);
        ui.pair(sheet,"Gửi lúc",OrderText.moment(ticket.optLong("created")),INK);
        if (ticket.optBoolean("has_photo")) ui.pair(sheet,"Ảnh đơn hàng","Đã gửi 1 ảnh",INK);
        noteText(sheet,"Ghi chú của bạn",ticket.optString("note"));
        if (!ticket.optBoolean("has_photo") && SupportText.pending(ticket.optString("state")))
            ui.margin(ui.action(sheet,"Bổ sung ảnh đơn hàng",MINT,GREEN,() -> pickPhoto(reference)),0,8,0);
        if (!sent.isEmpty()) ui.margin(ui.primary(sheet,"Đã hiểu",ui::close),0,10,0);
    }
}
