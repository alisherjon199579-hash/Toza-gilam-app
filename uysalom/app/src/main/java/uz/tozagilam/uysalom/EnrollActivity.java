package uz.tozagilam.uysalom;

import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.media.Image;
import android.media.MediaRecorder;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.MotionEvent;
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

import java.io.File;
import java.io.IOException;
import java.util.List;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class EnrollActivity extends AppCompatActivity {

    private static final int REQ_PERMS = 101;
    private static final long SCAN_INTERVAL_MS = 400;

    private PreviewView previewView;
    private TextView statusView;
    private TextView recordStatusView;
    private EditText nameField;
    private ExecutorService cameraExecutor;
    private ProcessCameraProvider cameraProvider;
    private FaceDetector faceDetector;
    private FaceNet faceNet;
    private PersonDb personDb;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());
    private volatile long lastScanAt = 0;
    private volatile float[] lastEmbedding = null;

    private MediaRecorder recorder;
    private String recordedAudioPath = null;
    private String pendingAudioPath = null;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_enroll);

        previewView = findViewById(R.id.preview);
        statusView = findViewById(R.id.status);
        recordStatusView = findViewById(R.id.recordStatus);
        nameField = findViewById(R.id.name);
        Button btnRecord = findViewById(R.id.btnRecord);
        Button btnSave = findViewById(R.id.btnSave);

        personDb = new PersonDb(this);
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

        btnRecord.setOnTouchListener((v, event) -> {
            if (event.getAction() == MotionEvent.ACTION_DOWN) {
                startRecording();
                return true;
            } else if (event.getAction() == MotionEvent.ACTION_UP || event.getAction() == MotionEvent.ACTION_CANCEL) {
                stopRecording();
                return true;
            }
            return false;
        });

        btnSave.setOnClickListener(v -> onSave());

        boolean hasCamera = ContextCompat.checkSelfPermission(this, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
        boolean hasMic = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED;
        if (hasCamera) {
            initCamera();
        }
        if (!hasCamera || !hasMic) {
            ActivityCompat.requestPermissions(this,
                    new String[]{Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO}, REQ_PERMS);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_PERMS) {
            for (int i = 0; i < permissions.length; i++) {
                if (permissions[i].equals(Manifest.permission.CAMERA) && grantResults[i] == PackageManager.PERMISSION_GRANTED && cameraProvider == null) {
                    initCamera();
                }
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
            setStatus("Yuz topildi. Ismni kiriting va saqlang.");
        } catch (Exception e) {
            setStatus("Xato: " + e.getMessage());
        } finally {
            imageProxy.close();
        }
    }

    private void setStatus(String text) {
        mainHandler.post(() -> statusView.setText(text));
    }

    private void startRecording() {
        if (ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            Toast.makeText(this, "Mikrofon ruxsati yo'q.", Toast.LENGTH_SHORT).show();
            return;
        }
        try {
            File outFile = new File(getFilesDir(), "salom_" + System.currentTimeMillis() + ".m4a");
            recorder = new MediaRecorder();
            recorder.setAudioSource(MediaRecorder.AudioSource.MIC);
            recorder.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4);
            recorder.setAudioEncoder(MediaRecorder.AudioEncoder.AAC);
            recorder.setOutputFile(outFile.getAbsolutePath());
            recorder.prepare();
            recorder.start();
            pendingAudioPath = outFile.getAbsolutePath();
            recordStatusView.setText("Yozilmoqda...");
        } catch (IOException e) {
            Toast.makeText(this, "Ovoz yozib bo'lmadi: " + e.getMessage(), Toast.LENGTH_SHORT).show();
            recorder = null;
        }
    }

    private void stopRecording() {
        if (recorder == null) return;
        try {
            recorder.stop();
            recordedAudioPath = pendingAudioPath;
            recordStatusView.setText("Ovoz yozildi ✓");
        } catch (Exception e) {
            recordedAudioPath = null;
            recordStatusView.setText("Ovoz yozilmadi, TTS ishlatiladi");
        } finally {
            recorder.release();
            recorder = null;
        }
    }

    private void onSave() {
        String name = nameField.getText().toString().trim();

        if (name.isEmpty()) {
            Toast.makeText(this, "Ism kiriting.", Toast.LENGTH_SHORT).show();
            return;
        }
        if (lastEmbedding == null) {
            Toast.makeText(this, "Avval yuz topilishini kuting.", Toast.LENGTH_SHORT).show();
            return;
        }

        personDb.addPerson(name, lastEmbedding, recordedAudioPath);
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
