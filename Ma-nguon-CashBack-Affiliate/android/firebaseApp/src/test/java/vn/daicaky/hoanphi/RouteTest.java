package vn.daicaky.hoanphi;

import java.io.IOException;
import java.net.ConnectException;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import org.junit.Test;
import static org.junit.Assert.*;

public class RouteTest {
    private boolean plugged;
    private long now;
    private int looks;

    private Route route(boolean cable, boolean network) {
        return new Route(cable,network,() -> { looks++; return plugged; },() -> now);
    }

    @Test public void oneWayNeedsNoLook() {
        assertTrue(route(true,false).usb());
        assertFalse(route(false,true).usb());
        assertFalse(route(false,false).ready());
        assertFalse(route(true,false).moved(true));
        assertFalse(route(false,true).moved(false));
        assertEquals(0,looks);
    }

    @Test public void cableWinsAndAChangeIsNoticed() {
        Route route = route(true,true);
        plugged = true;
        assertTrue(route.usb());
        plugged = false;
        assertTrue(route.usb());
        now += Route.KEEP;
        assertFalse(route.usb());
        plugged = true;
        assertFalse(route.usb());
        now += Route.KEEP;
        assertTrue(route.usb());
        assertEquals(3,looks);
    }

    @Test public void pullingTheCableMovesTheNextTry() {
        Route route = route(true,true);
        plugged = true;
        assertTrue(route.usb());
        // The server is down, not the cable: the same way would fail again.
        assertFalse(route.moved(true));
        plugged = false;
        assertTrue(route.moved(true));
        assertFalse(route.usb());
        plugged = true;
        route.forget();
        assertTrue(route.usb());
    }

    @Test public void aSentWithdrawalIsNeverRepeated() {
        assertFalse(Route.repeatable("POST",new SocketTimeoutException()));
        assertFalse(Route.repeatable("POST",new IOException()));
        assertFalse(Route.repeatable("DELETE",new SocketTimeoutException()));
        assertTrue(Route.repeatable("POST",new ConnectException()));
        assertTrue(Route.repeatable("POST",new UnknownHostException()));
        assertTrue(Route.repeatable("GET",new SocketTimeoutException()));
    }
}
