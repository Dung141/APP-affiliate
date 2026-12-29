package vn.daicaky.hoanphi;

/**
 * Support, withdrawals and Ví TEST open on top of a tab. An answer for the tabs can arrive meanwhile.
 * This remembers whether the tab below still needs something once it is in front again.
 */
final class TabsBelow {
    private int asked = -1;
    private boolean missing;

    /** A request starts for this tab. */
    void asked(int tab) { asked = data(tab); }

    /** taken: the answer was put where it belongs, so drawing the tab again is enough. */
    void answered(boolean taken, int below) {
        if (!taken || asked != data(below)) missing = true;
    }

    /** The page on top may have changed the data of the tabs, such as the balance. */
    void changed() { missing = true; }

    /** Whether to load again. Asking settles it. */
    boolean collect() {
        boolean again = missing;
        missing = false;
        return again;
    }

    /** Trang chủ (0) and Hồ sơ (3) show the same data. */
    static int data(int tab) { return tab == 3 ? 0 : tab; }
}
