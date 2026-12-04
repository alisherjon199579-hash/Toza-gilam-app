package uz.tozagilam.yuzbonus;

import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.media.Image;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.widget.Button;
import android.widget.EditText;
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

public class EnrollActivity extends AppCompatActivity {

    private static final int REQ_CAMERA = 101;
    private static final long SCAN_INTERVAL_MS = 400;

    private PreviewView previewView;
    private TextView statusView;
    private EditText nameField;
    private EditText phoneField;
    private ExecutorService cameraExecutor;
    private ProcessCameraProvider cameraProvider;
    private FaceDetector faceDetector;
    private FaceNet faceNet;
    private FaceDb faceDb;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private volatile long lastScanAt = 0;
    private volatile float[] lastEmbedding = null;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_enroll);

        previewView = findViewById(R.id.preview);
        statusView = findViewById(R.id.status);
        nameField = findViewById(R.id.name);
        phoneField = findViewById(R.id.phone);
        Button btnSave = findViewById(R.id.btnSave);

        faceDb = new FaceDb(this);
        cameraExecutor = Executors.newSingleThreadExecutor();

        FaceDetectorOptions options = new FaceDetectorOptions.Builder()
                .setPerformanceMode(FaceDetectorOptions.PERFORMANCE_MODE_FAST)
                .build();
        faceDetector = FaceDetection.getClient(options);

        try {
            faceNet = new FaceNet(this);
        } catch (Exception e) {
            statusView.setText("Model yuklanmadi: " + e.getMessage());
        }

        btnSave.setOnClickListener(v -> onSave());

        if (ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) {
            initCamera();
        } else {
            ActivityCompat.requestPermissions(this, new String[]{Manifest.permission.CAMERA}, REQ_CAMERA);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_CAMERA && grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED) {
            initCamera();
        }
    }

    private void initCamera() {
        ListenableFuture<ProcessCameraProvider> future = ProcessCameraProvider.getInstance(this);
        future.addListener(() -> {
            try {
                cameraProvider = future.get();
                bindCamera();
            } catch (ExecutionException | InterruptedException e) {
                statusView.setText("Kamerani ochib bo'lmadi: " + e.getMessage());
            }
        }, ContextCompat.getMainExecutor(this));
    }

    private void bindCamera() {
        cameraProvider.unbindAll();
        Preview preview = new Preview.Builder().build();
        preview.setSurfaceProvider(previewView.getSurfaceProvider());

        ImageAnalysis analysis = new ImageAnalysis.Builder()
                .setBackpressureStrategy(ImageAnalysis.STRATEGY_KEEP_ONLY_LATEST)
                .build();
        analysis.setAnalyzer(cameraExecutor, this::analyzeFrame);

        CameraSelector selector = new CameraSelector.Builder()
                .requireLensFacing(CameraSelector.LENS_FACING_FRONT)
                .build();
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
                .addOnSuccessListener(faces -> processFaces(faces, imageProxy, rotation))
                .addOnFailureListener(e -> imageProxy.close())
                .addOnCanceledListener(imageProxy::close);
    }

    private void processFaces(List<Face> faces, ImageProxy imageProxy, int rotation) {
        try {
            if (faces.isEmpty()) {
                lastEmbedding = null;
                setStatus("Yuz topilmadi — kameraga qarang.");
                return;
            }
            Rect box = faces.get(0).getBoundingBox();
            Bitmap frameBitmap = ImageUtils.yuv420ToBitmap(imageProxy);
            if (frameBitmap == null) return;
            Bitmap faceCrop = ImageUtils.cropSafely(frameBitmap, box);
            if (faceCrop == null) return;
            faceCrop = ImageUtils.rotate(faceCrop, rotation);

            lastEmbedding = faceNet.embed(faceCrop);
            setStatus("Yuz topildi. Endi ismni kiriting va saqlang.");
        } catch (Exception e) {
            setStatus("Xato: " + e.getMessage());
        } finally {
            imageProxy.close();
        }
    }

    private void setStatus(String text) {
        mainHandler.post(() -> statusView.setText(text));
    }

    private void onSave() {
        String name = nameField.getText().toString().trim();
        String phone = phoneField.getText().toString().trim();

        if (name.isEmpty()) {
            Toast.makeText(this, "Ism kiriting.", Toast.LENGTH_SHORT).show();
            return;
        }
        if (lastEmbedding == null) {
            Toast.makeText(this, "Avval yuz topilishini kuting.", Toast.LENGTH_SHORT).show();
            return;
        }

        faceDb.addCustomer(name, phone, lastEmbedding);
        Toast.makeText(this, name + " qo'shildi.", Toast.LENGTH_SHORT).show();
        finish();
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (faceNet != null) faceNet.close();
        cameraExecutor.shutdown();
    }
}
