package vn.daicaky.hoanphi;

import java.io.IOException;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.Supplier;

/** Rows that need the same thing at the same time wait for one load instead of each starting their own. */
final class OncePerKey {
    interface Source<T> { T read() throws IOException; }

    private final ConcurrentHashMap<String, Object> locks = new ConcurrentHashMap<>();

    /** The source has to store what it reads where the cache can find it. */
    <T> T load(String key, Supplier<T> cache, Source<T> source) throws IOException {
        synchronized (locks.computeIfAbsent(key, any -> new Object())) {
            T ready = cache.get();
            if (ready != null || Thread.currentThread().isInterrupted()) return ready;
            return source.read();
        }
    }
}
