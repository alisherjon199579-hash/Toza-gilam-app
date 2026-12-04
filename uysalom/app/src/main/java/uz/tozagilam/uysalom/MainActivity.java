package uz.tozagilam.uysalom;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.Rect;
import android.media.AudioAttributes;
import android.media.MediaPlayer;
import android.media.Image;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.tts.TextToSpeech;
import android.widget.Button;
import android.widget.TextView;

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
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

public class MainActivity extends AppCompatActivity {

    private static final int REQ_PERMS = 100;
    private static final long SCAN_INTERVAL_MS = 1200;
    private static final float MATCH_THRESHOLD = 0.62f; // moslikni sinab ko'rib moslashtiring
    private static final long GREET_COOLDOWN_MS = 1000L * 60 * 10; // 10 daqiqa

    private PreviewView previewView;
    private TextView resultView;
    private TextView subResultView;
    private ExecutorService cameraExecutor;
    private ProcessCameraProvider cameraProvider;
    private FaceDetector faceDetector;
    private FaceNet faceNet;
    private PersonDb personDb;
    private TextToSpeech tts;
    private boolean ttsReady = false;
    private List<Person> people;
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

        personDb = new PersonDb(this);
        cameraExecutor = Executors.newSingleThreadExecutor();

        tts = new TextToSpeech(this, status -> {
            if (status == TextToSpeech.SUCCESS) {
                int result = tts.setLanguage(new Locale("uz"));
                if (result == TextToSpeech.LANG_MISSING_DATA || result == TextToSpeech.LANG_NOT_SUPPORTED) {
                    tts.setLanguage(Locale.getDefault());
                }
                ttsReady = true;
            }
        });

        FaceDetectorOptions options = new FaceDetectorOptions.Builder()
                .setPerformanceMode(FaceDetectorOptions.PERFORMANCE_MODE_FAST)
                .build();
        faceDetector = FaceDetection.getClient(options);

        try {
            faceNet = new FaceNet(this);
        } catch (Exception e) {
            resultView.setText("Model yuklanmadi: " + e.getMessage());
        }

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
    protected void onResume() {
        super.onResume();
        people = personDb.allPeople();
        resultView.setText(people.isEmpty() ? "Hali a'zo qo'shilmagan" : "Kuzatilmoqda...");
        subResultView.setText(people.size() + " ta a'zo bazada");
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, @NonNull String[] permissions, @NonNull int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_PERMS) {
            boolean cameraGranted = false;
            for (int i = 0; i < permissions.length; i++) {
                if (permissions[i].equals(Manifest.permission.CAMERA) && grantResults[i] == PackageManager.PERMISSION_GRANTED) {
                    cameraGranted = true;
                }
            }
            if (cameraGranted && cameraProvider == null) {
                initCamera();
            } else if (!cameraGranted) {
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
                showStatus(people == null || people.isEmpty() ? "Hali a'zo qo'shilmagan" : "Kuzatilmoqda...", "");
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
            matchAndGreet(embedding);
        } catch (Exception e) {
            showStatus("Xato: " + e.getMessage(), "");
        } finally {
            imageProxy.close();
        }
    }

    private void matchAndGreet(float[] embedding) {
        if (people == null || people.isEmpty()) {
            showStatus("Notanish odam", "Hali bironta a'zo qo'shilmagan.");
            return;
        }

        Person best = null;
        float bestScore = -1f;
        for (Person p : people) {
            float score = FaceNet.cosineSimilarity(embedding, p.embedding);
            if (score > bestScore) {
                bestScore = score;
                best = p;
            }
        }

        if (best != null && bestScore >= MATCH_THRESHOLD) {
            long now = System.currentTimeMillis();
            boolean shouldGreet = (best.lastGreetedAt == 0) || (now - best.lastGreetedAt >= GREET_COOLDOWN_MS);

            if (shouldGreet) {
                personDb.markGreeted(best.id);
                showStatus("Assalomu alaykum, " + best.name + "!", "Tanildi (mos: " + String.format("%.0f%%", bestScore * 100) + ")");
                speakGreeting(best.name, best.audioPath);
                people = personDb.allPeople();
            } else {
                long qoldi = (GREET_COOLDOWN_MS - (now - best.lastGreetedAt)) / 60000;
                showStatus("Tanildi: " + best.name, "Yaqinda salomlashilgan (" + qoldi + " daqiqa qoldi)");
            }
        } else {
            showStatus("Notanish odam", String.format("Eng yaqin mos: %.0f%%", bestScore * 100));
        }
    }

    private void speakGreeting(String name, String audioPath) {
        if (audioPath != null && new File(audioPath).exists()) {
            try {
                MediaPlayer player = new MediaPlayer();
                player.setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_ASSISTANCE_SONIFICATION)
                        .build());
                player.setDataSource(audioPath);
                player.setOnCompletionListener(MediaPlayer::release);
                player.prepare();
                player.start();
                return;
            } catch (Exception ignored) {
                // audio ijro etilmasa, pastdagi TTS'ga tushamiz
            }
        }
        if (ttsReady) {
            tts.speak("Assalomu alaykum, " + name + "!", TextToSpeech.QUEUE_FLUSH, null, "greet");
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
        if (tts != null) {
            tts.stop();
            tts.shutdown();
        }
        cameraExecutor.shutdown();
    }
}
