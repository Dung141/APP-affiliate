package vn.daicaky.hoanphi;

import android.content.SharedPreferences;
import java.lang.reflect.Proxy;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import org.junit.Test;
import static org.junit.Assert.*;

public class WithdrawOnceTest {
    private static final String SCOPE = repeat("a",64), OTHER = repeat("d",64);
    private final Map<String,String> memory = new HashMap<>(), disk = new HashMap<>();
    private boolean full;

    private static String repeat(String text, int times) {
        return String.join("",java.util.Collections.nCopies(times,text));
    }

    /** Like Android: a commit that fails has already changed the copy in memory. */
    private WithdrawOnce once() {
        SharedPreferences.Editor[] editor = new SharedPreferences.Editor[1];
        editor[0] = (SharedPreferences.Editor) Proxy.newProxyInstance(getClass().getClassLoader(),
                new Class<?>[]{SharedPreferences.Editor.class},(self,method,args) -> {
            switch (method.getName()) {
                case "putString": memory.put((String) args[0],(String) args[1]); return self;
                case "remove": memory.remove((String) args[0]); return self;
                case "commit":
                    if (!full) { disk.clear(); disk.putAll(memory); }
                    return !full;
                default: throw new UnsupportedOperationException(method.getName());
            }
        });
        return new WithdrawOnce((SharedPreferences) Proxy.newProxyInstance(getClass().getClassLoader(),
                new Class<?>[]{SharedPreferences.class},(self,method,args) -> {
            switch (method.getName()) {
                case "getString": return memory.containsKey((String) args[0]) ? memory.get((String) args[0]) : args[1];
                case "edit": return editor[0];
                default: throw new UnsupportedOperationException(method.getName());
            }
        }),SCOPE);
    }

    private void restart() { memory.clear(); memory.putAll(disk); }

    /** tests/test_live_payout.py checks the same value on the server. */
    @Test public void aRequestIsNamedAsOnTheServer() {
        assertEquals("a146aaa4616bb2f620786d235d3271093e4dc00352f02dba315eccec7f05ef83",
                WithdrawOnce.request(SCOPE,repeat("b",32)));
    }

    @Test public void theSameWithdrawalKeepsItsKeyAfterARestart() {
        for (String revision : new String[]{"0",""}) {
            String key = once().key(50_000,revision);
            restart();
            assertEquals(key,once().key(50_000,revision));
            once().answered();
            assertNotEquals(key,once().key(50_000,revision));
        }
    }

    @Test public void anotherAmountOrAccountIsAnotherWithdrawal() {
        String key = once().key(50_000,"0");
        String amount = once().key(60_000,"0");
        assertNotEquals(key,amount);
        assertNotEquals(amount,once().key(60_000,repeat("c",32)));
    }

    @Test public void nothingIsSentWithAKeyThatIsNotOnDisk() {
        full = true;
        assertNull(once().key(50_000,"0"));
        assertNull(once().key(50_000,"0"));
        full = false;
        String key = once().key(50_000,"0");
        assertNotNull(key);
        restart();
        assertEquals(key,once().key(50_000,"0"));
        // A failed write for another amount does not lose the request that is still open.
        full = true;
        assertNull(once().key(60_000,"0"));
        assertEquals(key,once().key(50_000,"0"));
    }

    @Test public void onlyItsOwnPayoutClosesItAndOnlyOnce() {
        String key = once().key(50_000,"0"), mine = WithdrawOnce.request(SCOPE,key);
        // Payouts made on Telegram, and those of a server that does not name them.
        assertEquals(-1,once().arrived(Arrays.asList(OTHER,"")));
        assertEquals(key,once().key(50_000,"0"));
        assertEquals(1,once().arrived(Arrays.asList(OTHER,mine)));
        assertEquals(-1,once().arrived(Arrays.asList(OTHER,mine)));
        assertNotEquals(key,once().key(50_000,"0"));
    }

    @Test public void onlyARefusalOfTheRequestItselfIsFinal() {
        for (int status : new int[]{409,422}) assertTrue(WithdrawOnce.refused(status));
        for (int status : new int[]{0,400,401,403,404,423,429,500,503}) assertFalse(WithdrawOnce.refused(status));
    }
}
