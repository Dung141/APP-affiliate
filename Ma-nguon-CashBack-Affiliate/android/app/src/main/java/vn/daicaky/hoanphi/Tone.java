package vn.daicaky.hoanphi;

import static vn.daicaky.hoanphi.Ui.*;

/** Shared colour roles. ThemeColors supplies the night variants. */
enum Tone {
    BALANCE(GREEN, WHITE),
    PRIMARY(ON_LEAF, LEAF),
    CREDIT(MONEY, MINT),
    WAIT(GOLD, CREAM),
    OUT(INK, LIGHT),
    MUTED(SOFT, LIGHT),
    DANGER(ERROR, ROSE),
    SHOPEE(ORANGE, PEACH);

    final int text, surface;

    Tone(int text, int surface) {
        this.text = text;
        this.surface = surface;
    }

    /** A hidden amount must not reveal its direction through colour. */
    int amount(boolean hidden) { return hidden ? OUT.text : text; }

    /** Money still on its way. Nothing on its way must not look like something to wait for. */
    static Tone waiting(long value) { return value > 0 ? WAIT : MUTED; }

    /** Status label of a support request. */
    static Tone request(String state) {
        return switch (state) {
            case "open", "review" -> WAIT;
            case "failed" -> DANGER;
            default -> MUTED;
        };
    }

    /** Status label of a payout. Only a rejection looks like a problem. */
    static Tone payout(String state) {
        return switch (state) {
            case "paid", "cancelled" -> MUTED;
            case "refunded" -> CREDIT;
            case "declined" -> DANGER;
            default -> WAIT;
        };
    }
}
