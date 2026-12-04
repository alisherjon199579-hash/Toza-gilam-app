package uz.tozagilam.yuzbonus;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Matrix;
import android.graphics.Rect;
import android.graphics.YuvImage;
import android.graphics.ImageFormat;

import androidx.camera.core.ImageProxy;

import java.io.ByteArrayOutputStream;
import java.nio.ByteBuffer;

public class ImageUtils {

    /**
     * CameraX'dan kelgan YUV_420_888 formatidagi kadrni (hech qanday
     * burish qo'llanilmagan holda) Bitmap'ga aylantiradi.
     */
    public static Bitmap yuv420ToBitmap(ImageProxy image) {
        ImageProxy.PlaneProxy[] planes = image.getPlanes();
        ByteBuffer yBuffer = planes[0].getBuffer();
        ByteBuffer uBuffer = planes[1].getBuffer();
        ByteBuffer vBuffer = planes[2].getBuffer();

        int ySize = yBuffer.remaining();
        int uSize = uBuffer.remaining();
        int vSize = vBuffer.remaining();

        byte[] nv21 = new byte[ySize + uSize + vSize];
        yBuffer.get(nv21, 0, ySize);

        // U va V tekisliklari odatda VU tartibida kerak (NV21).
        int uvPixelStride = planes[2].getPixelStride();
        if (uvPixelStride == 1) {
            // Tekisliklar alohida (ko'pchilik qurilmada 2 bo'ladi, lekin ehtiyot chorasi)
            byte[] uBytes = new byte[uSize];
            byte[] vBytes = new byte[vSize];
            uBuffer.get(uBytes);
            vBuffer.get(vBytes);
            int pos = ySize;
            for (int i = 0; i < vBytes.length; i++) {
                nv21[pos++] = vBytes[i];
                if (i < uBytes.length) nv21[pos++] = uBytes[i];
            }
        } else {
            vBuffer.get(nv21, ySize, vSize);
        }

        YuvImage yuvImage = new YuvImage(nv21, ImageFormat.NV21, image.getWidth(), image.getHeight(), null);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        yuvImage.compressToJpeg(new Rect(0, 0, image.getWidth(), image.getHeight()), 90, out);
        byte[] jpegBytes = out.toByteArray();
        return BitmapFactory.decodeByteArray(jpegBytes, 0, jpegBytes.length);
    }

    public static Bitmap rotate(Bitmap bitmap, int degrees) {
        if (degrees == 0) return bitmap;
        Matrix matrix = new Matrix();
        matrix.postRotate(degrees);
        return Bitmap.createBitmap(bitmap, 0, 0, bitmap.getWidth(), bitmap.getHeight(), matrix, true);
    }

    /** Berilgan to'rtburchakni bitmap chegarasiga moslab kesib oladi. */
    public static Bitmap cropSafely(Bitmap source, Rect rect) {
        int left = Math.max(0, rect.left);
        int top = Math.max(0, rect.top);
        int right = Math.min(source.getWidth(), rect.right);
        int bottom = Math.min(source.getHeight(), rect.bottom);
        int width = right - left;
        int height = bottom - top;
        if (width <= 0 || height <= 0) return null;
        return Bitmap.createBitmap(source, left, top, width, height);
    }
}
