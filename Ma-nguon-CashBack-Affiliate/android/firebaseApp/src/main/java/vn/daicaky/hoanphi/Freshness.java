package vn.daicaky.hoanphi;

/** Whether the amounts on screen are old. Only newly loaded amounts end a warning, not another request that worked. */
final class Freshness {
    private long loaded;
    private boolean failed;

    void loaded(long when) {
        loaded = when;
        failed = false;
    }

    void failed() { failed = true; }

    void clear() {
        loaded = 0;
        failed = false;
    }

    /** Empty when the amounts are current or when there are none. */
    String note() { return failed && loaded > 0 ? OrderText.age(loaded) : ""; }
}
