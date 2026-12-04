package uz.tozagilam.yuzbonus;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.media.Image;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.Button;
import android.widget.TextView;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AppCompatActivity;
import androidx.camera.core.CameraSelector;
import androidx.camera.core.ImageAnalysis;
import androidx.camera.core.ImageProxy;
import androidx.camera.core.Preview;
import androidx.camera.lifecycle.ProcessCameraProvider;
import androidx.camera.view.PreviewView;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;

import com.google.common.util.concurrent.ListenableFuture;
import com.google.mlkit.vision.common.InputImage;
import com.google.mlkit.vision.face.Face;
import com.google.mlkit.vision.face.FaceDetection;
import com.google.mlkit.vision.face.FaceDetector;
import com.google.mlkit.vision.face.FaceDetectorOptions;

import java.util.List;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends AppCompatActivity {

    private static final int REQ_CAMERA = 100;
    private static final long SCAN_INTERVAL_MS = 1200;
    private static final float MATCH_THRESHOLD = 0.62f; // moslikni sinab ko'rib moslashtiring
    private static final long BONUS_COOLDOWN_MS = 1000L * 60 * 60 * 3; // 3 soat

    private PreviewView previewView;
    private TextView resultView;
    private TextView subResultView;
    private ExecutorService cameraExecutor;
    private ProcessCameraProvider cameraProvider;
    private FaceDetector faceDetector;
    private FaceNet faceNet;
    private FaceDb faceDb;
    private List<Customer> customers;
    private int lensFacing = CameraSelector.LENS_FACING_FRONT;
    private volatile long lastScanAt = 0;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        previewView = findViewById(R.id.preview);
        resultView = findViewById(R.id.result);
        subResultView = findViewById(R.id.subresult);
        Button btnEnroll = findViewById(R.id.btnEnroll);
        Button btnSwitch = findViewById(R.id.btnSwitchCamera);

        btnEnroll.setOnClickListener(v -> startActivity(new Intent(this, EnrollActivity.class)));
        btnSwitch.setOnClickListener(v -> {
            lensFacing = (lensFacing == CameraSelector.LENS_FACING_FRONT)
                    ? CameraSelector.LENS_FACING_BACK
                    : CameraSelector.LENS_FACING_FRONT;
            bindCamera();
        });

        faceDb = new FaceDb(this);
        cameraExecutor = Executors.newSingleThreadExecutor();

        FaceDetectorOptions options = new FaceDetectorOptions.Builder()
                .setPerformanceMode(FaceDetectorOptions.PERFORMANCE_MODE_FAST)
                .build();
        faceDetector = FaceDetection.getClient(options);

        try {
            faceNet = new FaceNet(this);
        } catch (Exception e) {
            resultView.setText("Model yuklanmadi: " + e.getMessage());
        }

        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            initCamera();
        } else {
            ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        customers = faceDb.allCustomers();
        resultView.setText(customers.isEmpty() ? "Hali mijoz qo'shilmagan" : "Kuzatilmoqda...");
        subResultView.setText(customers.size() + " ta mijoz bazada");
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_CAMERA) {
            if (grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
                initCamera();
            } else {
                resultView.setText("Kamera ruxsati berilmadi.");
            }
        }
    }

    private void initCamera() {
        ListenableFuture<ProcessCameraProvider> future = ProcessCameraProvider.getInstance(this);
        future.addListener(() -> {
            try {
                cameraProvider = future.get();
                bindCamera();
            } catch (ExecutionException | InterruptedException e) {
                resultView.setText("Kamerani ochib bo'lmadi: " + e.getMessage());
            }
        }, ContextCompat.getMainExecutor(this));
    }

    private void bindCamera() {
        if (cameraProvider == null) return;
        cameraProvider.unbindAll();

        Preview preview = new Preview.Builder().build();
        preview.setSurfaceProvider(previewView.getSurfaceProvider());

        ImageAnalysis analysis = new ImageAnalysis.Builder()
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .build();
        analysis.setAnalyzer(cameraExecutor, this::analyzeFrame);

        CameraSelector selector = new CameraSelector.Builder().requireLensFacing(lensFacing).build();
        cameraProvider.bindToLifecycle(this, selector, preview, analysis);
    }

    private void analyzeFrame(@NonNull ImageProxy imageProxy) {
        long now = System.currentTimeMillis();
        if (now - lastScanAt < SCAN_INTERVAL_MS || faceNet == null) {
            imageProxy.close();
            return;
        }
        lastScanAt = now;

        Image mediaImage = imageProxy.getImage();
        if (mediaImage == null) {
            imageProxy.close();
            return;
        }

        int rotation = imageProxy.getImageInfo().getRotationDegrees();
        InputImage inputImage = InputImage.fromMediaImage(mediaImage, rotation);

        faceDetector.process(inputImage)
                .addOnSuccessListener(faces -> handleFaces(faces, imageProxy, rotation))
                .addOnFailureListener(e -> {
                    showStatus("Yuz aniqlashda xato: " + e.getMessage(), "");
                    imageProxy.close();
                })
                .addOnCanceledListener(imageProxy::close);
    }

    private void handleFaces(List<Face> faces, ImageProxy imageProxy, int rotation) {
        try {
            if (faces.isEmpty()) {
                showStatus(customers == null || customers.isEmpty() ? "Hali mijoz qo'shilmagan" : "Kuzatilmoqda...", "");
                return;
            }

            Face largest = faces.get(0);
            int largestArea = largest.getBoundingBox().width() * largest.getBoundingBox().height();
            for (Face f : faces) {
                int area = f.getBoundingBox().width() * f.getBoundingBox().height();
                if (area > largestArea) {
                    largest = f;
                    largestArea = area;
                }
            }

            Bitmap frameBitmap = ImageUtils.yuv420ToBitmap(imageProxy);
            if (frameBitmap == null) return;

            Rect box = largest.getBoundingBox();
            Bitmap faceCrop = ImageUtils.cropSafely(frameBitmap, box);
            if (faceCrop == null) return;
            faceCrop = ImageUtils.rotate(faceCrop, rotation);

            float[] embedding = faceNet.embed(faceCrop);
            matchAndRecord(embedding);
        } catch (Exception e) {
            showStatus("Xato: " + e.getMessage(), "");
        } finally {
            imageProxy.close();
        }
    }

    private void matchAndRecord(float[] embedding) {
        if (customers == null || customers.isEmpty()) {
            showStatus("Notanish yuz", "Hali bironta mijoz qo'shilmagan.");
            return;
        }

        Customer best = null;
        float bestScore = -1f;
        for (Customer c : customers) {
            float score = FaceNet.cosineSimilarity(embedding, c.embedding);
            if (score > bestScore) {
                bestScore = score;
                best = c;
            }
        }

        if (best != null && bestScore >= MATCH_THRESHOLD) {
            long now = System.currentTimeMillis();
            boolean canGiveBonus = (best.lastBonusAt == 0) || (now - best.lastBonusAt >= BONUS_COOLDOWN_MS);
            faceDb.recordVisit(best.id, canGiveBonus);

            if (canGiveBonus) {
                showStatus("Xush kelibsiz, " + best.name + "!", "Bonus yozildi (mos: " + String.format("%.0f%%", bestScore * 100) + ")");
            } else {
                long qoldi = (BONUS_COOLDOWN_MS - (now - best.lastBonusAt)) / 60000;
                showStatus("Tanildi: " + best.name, "Bonus hali berilmaydi (" + qoldi + " daqiqa qoldi)");
            }
            // Bazadan keyingi safar yangi qiymatlarni olish uchun ro'yxatni yangilaymiz
            customers = faceDb.allCustomers();
        } else {
            showStatus("Notanish yuz", String.format("Eng yaqin mos: %.0f%%", bestScore * 100));
        }
    }

    private void showStatus(String main, String sub) {
        mainHandler.post(() -> {
            resultView.setText(main);
            subResultView.setText(sub);
        });
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (faceNet != null) faceNet.close();
        cameraExecutor.shutdown();
    }
}
