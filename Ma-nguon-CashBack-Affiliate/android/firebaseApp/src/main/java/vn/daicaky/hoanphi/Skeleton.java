package vn.daicaky.hoanphi;

import android.view.View;
import android.widget.LinearLayout;
import static vn.daicaky.hoanphi.Ui.*;

/** Pale shapes that keep the place of content until the first load finishes. */
final class Skeleton {
    private Skeleton() {}

    private static View bar(Ui ui, LinearLayout parent, int width, int height, int top) {
        View bar = ui.add(parent, new View(ui.a), width, height);
        bar.setBackground(ui.shape(BORDER, Math.min(height / 2, 14)));
        ui.margin(bar, 0, top, 0);
        return bar;
    }

    /** Shapes say nothing to a screen reader, so the whole group reads as one sentence. */
    private static LinearLayout group(Ui ui, LinearLayout parent, String description) {
        LinearLayout group = ui.column(parent);
        group.setContentDescription(description);
        group.setFocusable(true);
        return group;
    }

    /** Two amounts side by side. */
    static void amounts(Ui ui, LinearLayout parent, String description) {
        LinearLayout columns = ui.row(group(ui, parent, description));
        for (int i=0; i<2; i++) {
            LinearLayout column = ui.column(columns);
            ui.flex(column);
            bar(ui, column, 64, 14, 3);
            bar(ui, column, 104, 24, 9);
            bar(ui, column, 1, 4, 0).setVisibility(View.INVISIBLE);
        }
    }

    private static void row(Ui ui, LinearLayout parent, int picture) {
        LinearLayout line = ui.row(parent);
        bar(ui, line, picture, picture, 0);
        LinearLayout words = ui.column(line);
        ui.flex(words);
        ui.margin(words, 12, 0, 0);
        bar(ui, words, -1, 14, 0);
        bar(ui, words, 130, 14, 8);
        bar(ui, words, 90, 11, 9);
    }

    static void orders(Ui ui, LinearLayout list) {
        LinearLayout group = group(ui, list, "Đang tải đơn hàng");
        for (int i=0; i<3; i++) {
            LinearLayout card = ui.card(group, 11);
            ui.pad(card, 14, 14);
            // As tall as an order: a name on two lines, the amount, then price and date.
            LinearLayout line = ui.row(card);
            line.setGravity(android.view.Gravity.TOP);
            bar(ui, line, 60, 60, 0);
            LinearLayout words = ui.column(line);
            ui.flex(words);
            ((LinearLayout.LayoutParams)words.getLayoutParams()).setMarginStart(ui.dp(12));
            bar(ui, words, -1, 14, 2);
            bar(ui, words, 150, 14, 5);
            bar(ui, words, 90, 18, 12);
            bar(ui, words, 130, 12, 10);
        }
    }

    /** Products with their two buttons. */
    static void products(Ui ui, LinearLayout list) {
        LinearLayout group = group(ui, list, "Đang tải link đã tạo");
        for (int i=0; i<3; i++) {
            LinearLayout card = ui.card(group, 12);
            row(ui, card, 74);
            LinearLayout buttons = ui.row(card);
            ui.margin(buttons, 0, 16, 0);
            for (int j=0; j<2; j++) {
                if (j > 0) ui.add(buttons, new View(ui.a), 10, 1);
                ui.flex(bar(ui, buttons, 1, 48, 0));
            }
        }
    }

    /** The balance, the button below it and the two amounts, where the wallet will show them. */
    static void wallet(Ui ui, LinearLayout card) {
        LinearLayout group = group(ui, card, "Đang tải số dư");
        LinearLayout top = ui.row(group);
        top.setMinimumHeight(ui.dp(48));
        ui.text(top, "Số dư khả dụng", 15, SOFT, false);
        bar(ui, group, 160, 34, 8);
        bar(ui, group, -1, 54, 19);
        ui.margin(ui.add(group, new View(ui.a), 1, 1), 0, 8, 10);
        amounts(ui, group, "");
    }

    /** The month of the customer, or the ranking with its first three places. */
    static void board(Ui ui, LinearLayout parent, boolean ranking) {
        LinearLayout group = group(ui, parent, "Đang tải thành tích");
        LinearLayout card = ui.card(group, 8);
        if (ranking) {
            row(ui, card, 40);
            LinearLayout podium = ui.row(ui.card(group, 13));
            podium.setGravity(android.view.Gravity.BOTTOM);
            for (int size : new int[]{58,74,58}) {
                LinearLayout place = ui.column(podium);
                ui.flex(place);
                place.setGravity(android.view.Gravity.CENTER_HORIZONTAL);
                bar(ui, place, size, size, 0).setBackground(ui.shape(BORDER, size / 2));
                bar(ui, place, 70, 14, 10);
                bar(ui, place, 54, 12, 7);
            }
        } else {
            bar(ui, card, 120, 14, 8);
            bar(ui, card, 170, 32, 14);
            bar(ui, card, 130, 12, 10);
        }
        LinearLayout list = ui.card(group, 13);
        for (int i=0; i<4; i++) {
            LinearLayout line = ui.column(list);
            ui.pad(line, 0, 8);
            row(ui, line, ranking ? 36 : 1);
        }
    }

    static void links(Ui ui, LinearLayout card) {
        LinearLayout group = group(ui, card, "Đang tải link đã tạo");
        for (int i=0; i<3; i++) {
            LinearLayout line = ui.column(group);
            ui.pad(line, 0, 9);
            row(ui, line, 56);
        }
    }

    /** A field with its suggestions, then the account below. */
    static void form(Ui ui, LinearLayout parent) {
        LinearLayout group = group(ui, parent, "Đang tải thông tin rút tiền");
        LinearLayout card = ui.card(group, 4);
        bar(ui, card, 130, 14, 2);
        bar(ui, card, -1, 52, 10);
        bar(ui, card, 170, 16, 14);
        LinearLayout account = ui.card(group, 14);
        row(ui, account, 44);
    }

    static void payouts(Ui ui, LinearLayout parent) {
        LinearLayout group = group(ui, parent, "Đang tải lệnh rút");
        LinearLayout sums = ui.card(group, 12);
        bar(ui, sums, 110, 14, 2);
        bar(ui, sums, 150, 20, 10);
        LinearLayout card = ui.card(group, 14);
        for (int i=0; i<4; i++) {
            LinearLayout line = ui.column(card);
            ui.pad(line, 0, 8);
            row(ui, line, 44);
        }
    }

    static void requests(Ui ui, LinearLayout parent) {
        LinearLayout card = ui.card(group(ui, parent, "Đang tải yêu cầu"), 6);
        for (int i=0; i<2; i++) {
            bar(ui, card, 150, 16, i == 0 ? 2 : 24);
            bar(ui, card, 210, 12, 10);
        }
    }

    static void notices(Ui ui, LinearLayout parent) {
        LinearLayout group = group(ui, parent, "Đang tải thông báo");
        LinearLayout card = ui.card(group, 4);
        for (int i=0; i<5; i++) {
            LinearLayout line = ui.column(card);
            ui.pad(line, 0, 9);
            row(ui, line, 40);
        }
    }

    static void movements(Ui ui, LinearLayout parent) {
        LinearLayout card = ui.card(group(ui, parent, "Đang tải lịch sử giao dịch"), 14);
        for (int i=0; i<3; i++) {
            LinearLayout line = ui.column(card);
            ui.pad(line, 0, 8);
            row(ui, line, 44);
        }
    }
}
