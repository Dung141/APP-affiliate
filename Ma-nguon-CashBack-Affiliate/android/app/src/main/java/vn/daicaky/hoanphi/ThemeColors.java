package vn.daicaky.hoanphi;

import static vn.daicaky.hoanphi.Ui.*;

/** Foregrounds and surfaces have separate roles. LEAF, ON_LEAF and white labels stay the same in both themes. */
final class ThemeColors {
    final boolean dark;

    ThemeColors(boolean dark) { this.dark = dark; }

    int text(int color) {
        if (!dark) return color;
        return switch (color) {
            case INK -> 0xfff1f5f3;
            case SOFT -> 0xffb0c1ba;
            case GREEN -> 0xff9ce3ca;
            case MONEY -> 0xff6fdfb7;
            case GOLD -> 0xffffd18a;
            case ERROR -> 0xffffa497;
            case ORANGE -> 0xffffab88;
            default -> color;
        };
    }

    int surface(int color) {
        if (!dark) return color;
        return switch (color) {
            case PAPER -> 0xff101714;
            case WHITE -> 0xff1c2623;
            case LIGHT -> 0xff283530;
            case MINT -> 0xff233f36;
            case ROSE -> 0xff432c2b;
            case PEACH -> 0xff442f25;
            case CREAM -> 0xff403622;
            case BORDER -> 0xff394842;
            case LINE -> 0xff303e38;
            case TINT -> 0xff1d332b;
            case INK -> 0xff345247;
            default -> color;
        };
    }
}
