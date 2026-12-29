package vn.daicaky.hoanphi;

import android.graphics.Canvas;
import android.util.LruCache;
import android.widget.LinearLayout;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.widget.ImageView;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.URL;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import javax.net.ssl.HttpsURLConnection;

/** Load visible previews only, with one bounded memory cache per account. */
final class ProductImage {
    private static final int MAX_BYTES = 2 * 1024 * 1024;
    private final ExecutorService pool = Executors.newFixedThreadPool(2);
    private final OncePerKey downloads = new OncePerKey();
    private final LruCache<String, Bitmap> images = new LruCache<>(6 * 1024 * 1024) {
        @Override protected int sizeOf(String key, Bitmap bitmap) { return bitmap.getByteCount(); }
    };

    void close() {
        pool.shutdownNow();
        images.evictAll();
    }

    void picture(Ui ui, LinearLayout parent, int size, String url) {
        ImageView view = ui.add(parent, new ImageView(ui.a) {
            private Future<?> job;
            private boolean started;

            @Override protected void onDraw(Canvas canvas) {
                super.onDraw(canvas);
                if (started || pool.isShutdown()) return;
                started = true;
                if (!ShopeeLink.validImage(url)) return;
                Bitmap cached = images.get(url);
                if (cached != null) {
                    post(() -> show(cached));
                    return;
                }
                job = pool.submit(() -> {
                    try {
                        Bitmap image = downloads.load(url, () -> images.get(url), () -> {
                            Bitmap loaded = read(url);
                            if (loaded != null && !pool.isShutdown()) images.put(url, loaded);
                            return loaded;
                        });
                        if (image != null && !Thread.currentThread().isInterrupted())
                            ui.a.runOnUiThread(() -> show(image));
                    } catch (IOException | RuntimeException unavailable) {
                        // Keep the bag icon. No alternate URL or automatic retries.
                    }
                });
            }

            private void show(Bitmap image) {
                if (!isAttachedToWindow() || pool.isShutdown()) return;
                clearColorFilter();
                setPadding(0, 0, 0, 0);
                setImageBitmap(image);
            }

            @Override protected void onDetachedFromWindow() {
                if (job != null) job.cancel(true);
                started = false;
                super.onDetachedFromWindow();
            }
        }, size, size);
        view.setImageResource(R.drawable.ic_bag);
        view.setBackground(ui.shape(Ui.PEACH, 14));
        view.setColorFilter(ui.fg(Ui.ORANGE));
        view.setClipToOutline(true);
        view.setScaleType(ImageView.ScaleType.CENTER_CROP);
        ui.pad(view, size / 4, size / 4);
    }

    private static Bitmap read(String url) throws IOException {
        HttpsURLConnection conn = (HttpsURLConnection)new URL(url).openConnection();
        conn.setInstanceFollowRedirects(false);
        conn.setUseCaches(false);
        conn.setConnectTimeout(4000);
        conn.setReadTimeout(4000);
        try {
            if (conn.getResponseCode() != 200 || conn.getContentLengthLong() > MAX_BYTES) return null;
            ByteArrayOutputStream data = new ByteArrayOutputStream();
            try (InputStream in = conn.getInputStream()) {
                byte[] block = new byte[8192];
                for (int n; (n = in.read(block)) != -1;) {
                    if (Thread.currentThread().isInterrupted() || data.size() + n > MAX_BYTES) return null;
                    data.write(block, 0, n);
                }
            }
            byte[] bytes = data.toByteArray();
            BitmapFactory.Options opts = new BitmapFactory.Options();
            opts.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(bytes, 0, bytes.length, opts);
            int size = Math.max(opts.outWidth, opts.outHeight);
            if (opts.outWidth <= 0 || opts.outHeight <= 0 || size > 8192) return null;
            opts.inJustDecodeBounds = false;
            opts.inSampleSize = 1;
            while (size / opts.inSampleSize > 320) opts.inSampleSize *= 2;
            return BitmapFactory.decodeByteArray(bytes, 0, bytes.length, opts);
        } finally {
            conn.disconnect();
        }
    }
}
