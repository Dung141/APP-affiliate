package vn.daicaky.hoanphi;

import android.view.View;
import android.widget.ImageView;
import android.widget.TextView;

/** The button that copied something says so itself. A message elsewhere would cover the page. */
final class Copied {
    private static final int SHOWN = 2000;
    private Copied() {}

    static void show(View button) {
        if (button.getTag() != null) return;
        button.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (button instanceof TextView text) {
            CharSequence label = text.getText();
            button.setTag(label);
            // The new words must not push what stands beside the button.
            text.setMinWidth(text.getWidth());
            text.setText("Đã chép");
            text.postDelayed(() -> { text.setText(label); text.setTag(null); },SHOWN);
        } else if (button instanceof ImageView image) {
            CharSequence label = image.getContentDescription();
            android.graphics.drawable.Drawable picture = image.getDrawable();
            image.setTag(label);
            image.setImageResource(R.drawable.ic_check);
            image.setContentDescription("Đã chép");
            image.postDelayed(() -> { image.setImageDrawable(picture); image.setContentDescription(label); image.setTag(null); },SHOWN);
        }
    }
}
