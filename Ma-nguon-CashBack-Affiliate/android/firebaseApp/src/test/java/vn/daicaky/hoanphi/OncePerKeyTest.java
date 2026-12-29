package vn.daicaky.hoanphi;

import org.junit.Test;
import java.io.IOException;
import java.util.ArrayList;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
import static org.junit.Assert.*;

public class OncePerKeyTest {
    @Test public void rowsWithTheSamePictureShareOneDownload() throws Exception {
        OncePerKey once = new OncePerKey();
        ConcurrentHashMap<String,String> cache = new ConcurrentHashMap<>();
        AtomicInteger reads = new AtomicInteger();
        ExecutorService pool = Executors.newFixedThreadPool(4);
        try {
            CountDownLatch start = new CountDownLatch(1);
            ArrayList<Future<String>> rows = new ArrayList<>();
            for (int i=0; i<8; i++) rows.add(pool.submit(() -> {
                start.await();
                return once.load("a",() -> cache.get("a"),() -> {
                    reads.incrementAndGet();
                    try { Thread.sleep(50); } catch (InterruptedException stop) { return null; }
                    cache.put("a","picture");
                    return "picture";
                });
            }));
            start.countDown();
            for (Future<String> row : rows) assertEquals("picture",row.get(5,TimeUnit.SECONDS));
            assertEquals(1,reads.get());
        } finally { pool.shutdownNow(); }
    }

    @Test public void failureDoesNotBlockTheNextRow() throws Exception {
        OncePerKey once = new OncePerKey();
        assertThrows(IOException.class,() -> once.load("a",() -> null,() -> { throw new IOException(); }));
        assertEquals("picture",once.load("a",() -> null,() -> "picture"));
    }
}
