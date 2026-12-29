package vn.daicaky.hoanphi;

/** The button that loads the next part of a list. Its failure stays at that button, so the loaded rows are kept. */
final class More {
    private String part;
    private boolean loading, news;
    private String problem = "";

    void start(String part) {
        this.part = part;
        loading = true;
        problem = "";
    }

    void clear() {
        part = null;
        loading = false;
        problem = "";
    }

    /** False when the failed request was not for a next part, so the page itself has to say it. */
    boolean failed(String message) {
        if (!loading) return false;
        loading = false;
        problem = message;
        news = true;
        return true;
    }

    boolean loading(String part) { return loading && part.equals(this.part); }

    /** True once for every failure, so that the page moves to the message only when it is new. */
    boolean news() {
        boolean fresh = news;
        news = false;
        return fresh;
    }

    String problem(String part) { return part.equals(this.part) ? problem : ""; }
}
