package vn.daicaky.hoanphi;

import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.text.method.DigitsKeyListener;
import android.view.inputmethod.EditorInfo;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.function.LongConsumer;
import static vn.daicaky.hoanphi.Ui.*;

/** An amount in đồng with a dot between thousands. What is wrong with it is written right below. */
final class AmountField {
    final EditText view;
    private final Ui ui;
    private final long max;
    private final String limit;

    /** limit is shown as soon as the amount is above max. */
    AmountField(Ui ui, LinearLayout parent, String label, long max, String limit) {
        this.ui = ui;
        this.max = max;
        this.limit = limit;
        view = ui.field(parent,label,"0",0);
        // A plain number field would drop the thousand separators.
        view.setKeyListener(DigitsKeyListener.getInstance("0123456789."));
        view.setRawInputType(InputType.TYPE_CLASS_NUMBER);
        view.setImeOptions(EditorInfo.IME_ACTION_DONE | EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        view.setTextSize(28);
        view.setTypeface(android.graphics.Typeface.DEFAULT_BOLD);
        view.addTextChangedListener(new TextWatcher() {
            private final RecipientText.Typing typing = new RecipientText.Typing();
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {
                typing.before(s.toString(),view.getSelectionStart(),view.getSelectionEnd());
            }
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(Editable text) {
                RecipientText.Amount amount = typing.after(text.toString(),view.getSelectionEnd(),grouped -> {
                    text.replace(0,text.length(),grouped.text());
                    view.setSelection(Math.min(grouped.cursor(),view.length()));
                });
                if (amount != null && RecipientText.tooMuch(RecipientText.digits(amount.text()),max)) ui.problem(view,limit);
            }
        });
    }

    String digits() { return RecipientText.digits(view.getText().toString()); }

    void set(String digits) {
        view.setText(RecipientText.grouped(digits));
        view.setSelection(view.length());
    }

    /** The typed amount, or 0 after saying what is wrong. */
    long read(String missing) {
        String raw = digits();
        if (RecipientText.canWithdraw(raw,max)) return Long.parseLong(raw);
        ui.problem(view,RecipientText.tooMuch(raw,max) ? limit : missing);
        return 0;
    }

    /** Amounts to choose with one tap, and the whole amount when it has a name. */
    void suggest(LinearLayout parent, long[] amounts, String whole, boolean enabled, LongConsumer choose) {
        LinearLayout row = ui.row(parent);
        for (int i=0; i<=amounts.length; i++) {
            boolean all = i == amounts.length;
            if (all && whole.isEmpty()) break;
            long value = all ? max : amounts[i];
            String label = all ? whole : OrderText.amount(value,false).replace(' ','\u00a0');
            TextView chip = ui.action(row,label,all ? MINT : LIGHT,GREEN,() -> choose.accept(value));
            ui.flex(chip);
            ui.margin(chip,2,0,0);
            ui.pad(chip,2,6);
            chip.setTextSize(13);
            chip.setEnabled(enabled);
            if (!enabled) chip.setAlpha(.45f);
        }
    }
}
