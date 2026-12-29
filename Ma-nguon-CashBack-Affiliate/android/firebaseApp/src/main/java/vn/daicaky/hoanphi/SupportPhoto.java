package vn.daicaky.hoanphi;

import android.content.ContentResolver;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.media.ExifInterface;
import android.net.Uri;
import android.util.Base64;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;

record SupportPhoto(Bitmap preview, String encoded) {
    static SupportPhoto read(ContentResolver resolver, Uri uri) throws IOException {
        if (!"content".equals(uri.getScheme())) throw new IOException();
        BitmapFactory.Options opts = new BitmapFactory.Options();
        opts.inJustDecodeBounds = true;
        try (InputStream in = resolver.openInputStream(uri)) { BitmapFactory.decodeStream(in,null,opts); }
        int edge = Math.max(opts.outWidth,opts.outHeight);
        if (opts.outWidth<=0 || opts.outHeight<=0 || edge>32768) throw new IOException();
        opts.inJustDecodeBounds = false;
        opts.inSampleSize = 1;
        while (edge/opts.inSampleSize>3000) opts.inSampleSize*=2;
        Bitmap image;
        try (InputStream in = resolver.openInputStream(uri)) { image=BitmapFactory.decodeStream(in,null,opts); }
        if (image==null) throw new IOException();
        int orientation=1;
        try (InputStream in = resolver.openInputStream(uri)) {
            orientation=new ExifInterface(in).getAttributeInt(ExifInterface.TAG_ORIENTATION,1);
        } catch (IOException ignored) {}
        Matrix matrix=new Matrix();
        float scale=Math.min(1f,1920f/Math.max(image.getWidth(),image.getHeight()));
        matrix.setScale(scale,scale);
        matrix.postRotate(switch(orientation) {
            case 3,4 -> 180;
            case 5,6 -> 90;
            case 7,8 -> 270;
            default -> 0;
        });
        if (orientation==2 || orientation==4 || orientation==5 || orientation==7) matrix.postScale(-1,1);
        Bitmap scaled=Bitmap.createBitmap(image,0,0,image.getWidth(),image.getHeight(),matrix,true);
        ByteArrayOutputStream output=new ByteArrayOutputStream();
        for (int quality : new int[]{89,76,62,48}) {
            output.reset();
            if (scaled.compress(Bitmap.CompressFormat.JPEG,quality,output) && output.size()<=1000000)
                return new SupportPhoto(scaled,Base64.encodeToString(output.toByteArray(),Base64.NO_WRAP));
        }
        throw new IOException();
    }
}
