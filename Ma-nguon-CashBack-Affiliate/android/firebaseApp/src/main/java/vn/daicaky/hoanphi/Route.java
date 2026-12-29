package vn.daicaky.hoanphi;

import java.util.function.BooleanSupplier;
import java.util.function.LongSupplier;

/**
 * Which way leads to the computer: the cable, or the private network without one.
 * Both reach the same server and the same data. The cable wins while it answers.
 */
final class Route {
    /** Plugging in or pulling out the cable is noticed within this time. */
    static final long KEEP = 20_000;

    private final boolean cable, network;
    private final BooleanSupplier cableAnswers;
    private final LongSupplier clock;
    private boolean usb, known;
    private long checked;

    Route(boolean cable, boolean network, BooleanSupplier cableAnswers, LongSupplier clock) {
        this.cable = cable;
        this.network = network;
        this.cableAnswers = cableAnswers;
        this.clock = clock;
    }

    boolean ready() { return cable || network; }

    synchronized boolean usb() {
        if (!network || !cable) return cable;
        if (!known || clock.getAsLong()-checked >= KEEP) {
            usb = cableAnswers.getAsBoolean();
            checked = clock.getAsLong();
            known = true;
        }
        return usb;
    }

    /** The way just used failed, so the next request looks again. */
    synchronized void forget() { known = false; }

    /** The way just used failed. True when the other one should be tried now. */
    synchronized boolean moved(boolean failed) {
        known = false;
        return ready() && usb() != failed;
    }

    /**
     * Only a request that cannot have reached the server, or that changes nothing there, may go out again.
     * A withdrawal whose answer was lost must never be repeated on its own.
     */
    static boolean repeatable(String method, Exception failure) {
        return "GET".equals(method) || failure instanceof java.net.ConnectException
                || failure instanceof java.net.UnknownHostException;
    }
}
