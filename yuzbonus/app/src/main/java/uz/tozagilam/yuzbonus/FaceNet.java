package uz.tozagilam.yuzbonus;

import android.content.Context;
import android.content.res.AssetFileDescriptor;
import android.graphics.Bitmap;

import org.tensorflow.lite.Interpreter;

import java.io.FileInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;

/**
 * "facenet.tflite" modelini yuklab, yuz suratidan 128 o'lchamli
 * identifikatsion vektor ("embedding") chiqaradi.
 *
 * Model manbasi: https://github.com/shubham0204/OnDevice-Face-Recognition-Android
 * (Apache-2.0), deepface kutubxonasidagi FaceNet vaznlaridan TFLite'ga
 * o'girilgan. Kirish: 160x160 RGB surat. Chiqish: 128 ta float.
 *
 * Normalizatsiya — asl FaceNet maqolasidagi "prewhiten": har bir surat
 * o'zining o'rtacha va standart og'ishi bo'yicha standartlashtiriladi.
 */
public class FaceNet {

    public static final int INPUT_SIZE = 160;
    public static final int EMBEDDING_SIZE = 128;
    private static final String MODEL_FILE = "facenet.tflite";

    private final Interpreter interpreter;

    public FaceNet(Context context) throws IOException {
        interpreter = new Interpreter(loadModelFile(context));
    }

    private MappedByteBuffer loadModelFile(Context context) throws IOException {
        AssetFileDescriptor fd = context.getAssets().openFd(MODEL_FILE);
        try (FileInputStream in = new FileInputStream(fd.getFileDescriptor())) {
            FileChannel channel = in.getChannel();
            return channel.map(FileChannel.MapMode.READ_ONLY, fd.getStartOffset(), fd.getDeclaredLength());
        }
    }

    public float[] embed(Bitmap faceBitmap) {
        Bitmap resized = Bitmap.createScaledBitmap(faceBitmap, INPUT_SIZE, INPUT_SIZE, true);
        ByteBuffer input = bitmapToByteBuffer(resized);
        float[][] output = new float[1][EMBEDDING_SIZE];
        interpreter.run(input, output);
        return output[0];
    }

    private ByteBuffer bitmapToByteBuffer(Bitmap bitmap) {
        ByteBuffer buffer = ByteBuffer.allocateDirect(4 * INPUT_SIZE * INPUT_SIZE * 3);
        buffer.order(ByteOrder.nativeOrder());

        int[] pixels = new int[INPUT_SIZE * INPUT_SIZE];
        bitmap.getPixels(pixels, 0, INPUT_SIZE, 0, 0, INPUT_SIZE, INPUT_SIZE);

        // Prewhiten: (pixel - mean) / max(std, 1/sqrt(N))
        double sum = 0;
        double sumSq = 0;
        int n = pixels.length * 3;
        float[] r = new float[pixels.length];
        float[] g = new float[pixels.length];
        float[] b = new float[pixels.length];
        for (int i = 0; i < pixels.length; i++) {
            int p = pixels[i];
            r[i] = (p >> 16) & 0xFF;
            g[i] = (p >> 8) & 0xFF;
            b[i] = p & 0xFF;
            sum += r[i] + g[i] + b[i];
        }
        double mean = sum / n;
        for (int i = 0; i < pixels.length; i++) {
            sumSq += Math.pow(r[i] - mean, 2) + Math.pow(g[i] - mean, 2) + Math.pow(b[i] - mean, 2);
        }
        double std = Math.sqrt(sumSq / n);
        double adjStd = Math.max(std, 1.0 / Math.sqrt(n));

        for (int i = 0; i < pixels.length; i++) {
            buffer.putFloat((float) ((r[i] - mean) / adjStd));
            buffer.putFloat((float) ((g[i] - mean) / adjStd));
            buffer.putFloat((float) ((b[i] - mean) / adjStd));
        }
        buffer.rewind();
        return buffer;
    }

    public static float cosineSimilarity(float[] a, float[] b) {
        double dot = 0, na = 0, nb = 0;
        for (int i = 0; i < a.length; i++) {
            dot += a[i] * b[i];
            na += a[i] * a[i];
            nb += b[i] * b[i];
        }
        if (na == 0 || nb == 0) return 0f;
        return (float) (dot / (Math.sqrt(na) * Math.sqrt(nb)));
    }

    public void close() {
        interpreter.close();
    }
}
