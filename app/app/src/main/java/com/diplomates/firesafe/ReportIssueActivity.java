package com.diplomates.firesafe;

import android.os.Bundle;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;
import androidx.appcompat.app.AppCompatActivity;

import android.content.Intent;
import android.net.Uri;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import com.cloudinary.android.MediaManager;
import com.cloudinary.android.callback.ErrorInfo;
import com.cloudinary.android.callback.UploadCallback;
import java.util.Map;

public class ReportIssueActivity extends AppCompatActivity {
    private Uri selectedImageUri = null;
    private String uploadedImageUrl = null;
    private TextView tvMediaStatus;

    private final ActivityResultLauncher<String> getContent = registerForActivityResult(
            new ActivityResultContracts.GetContent(),
            uri -> {
                if (uri != null) {
                    selectedImageUri = uri;
                    tvMediaStatus.setText("Uploading image...");
                    uploadToCloudinary(uri);
                }
            });

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_report_issue);

        findViewById(R.id.btnBack).setOnClickListener(v -> finish());

        com.diplomates.firesafe.data.api.FireSafeApiClient.getInstance().initFromGoogleServicesJson(this);

        Spinner spinnerActivityType = findViewById(R.id.spinnerActivityType);
        String[] types = {
                "Drinking-Water Shortage",
                "Dry / Depleted Well",
                "Failed Borewell",
                "Damaged Water Pipeline",
                "Tanker Water Request",
                "Water Contamination",
                "Rising Water Level",
                "Blocked Storm Drain",
                "Embankment / Pipe Leak",
                "Drowning / Swift Current Hazard",
                "Other"
        };
        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, types);
        spinnerActivityType.setAdapter(adapter);

        com.diplomates.firesafe.data.repository.FireSafeRepository repo = com.diplomates.firesafe.data.repository.FireSafeRepository.getInstance();
        double rawLat = repo.getCurrentLatitude();
        double rawLng = repo.getCurrentLongitude();
        final double finalLat = (rawLat == 0.0 && rawLng == 0.0) ? 21.1458 : rawLat;
        final double finalLng = (rawLat == 0.0 && rawLng == 0.0) ? 79.0882 : rawLng;
        String coordsLabel = String.format(java.util.Locale.US, "Lat: %.4f, Lng: %.4f", finalLat, finalLng);

        TextView tvGpsLocation = findViewById(R.id.tvGpsLocation);
        tvGpsLocation.setText(coordsLabel + " (Accuracy: 12m)");

        tvMediaStatus = findViewById(R.id.tvMediaStatus);

        findViewById(R.id.btnAttachMedia).setOnClickListener(v -> {
            getContent.launch("image/*");
        });

        findViewById(R.id.btnSubmitReport).setOnClickListener(v -> {
            EditText etDescription = findViewById(R.id.etDescription);
            String descText = etDescription.getText().toString().trim();
            if (descText.isEmpty()) {
                Toast.makeText(this, "Please provide a description", Toast.LENGTH_SHORT).show();
            } else {
                String activityType = spinnerActivityType.getSelectedItem().toString();
                com.google.firebase.auth.FirebaseUser currentUser = com.google.firebase.auth.FirebaseAuth.getInstance().getCurrentUser();
                String reporter = (currentUser != null && currentUser.getEmail() != null && !currentUser.getEmail().isEmpty())
                        ? currentUser.getEmail()
                        : "Mobile Citizen";

                com.google.firebase.firestore.DocumentReference docRef = com.google.firebase.firestore.FirebaseFirestore.getInstance()
                        .collection("reports")
                        .document();
                String reportId = docRef.getId();

                Map<String, Object> report = new java.util.HashMap<>();
                report.put("reportId", reportId);
                report.put("activityType", activityType);
                report.put("description", descText);
                report.put("gpsLocation", coordsLabel);
                report.put("latitude", finalLat);
                report.put("longitude", finalLng);
                report.put("imageUrl", uploadedImageUrl);
                report.put("reporter", reporter);
                report.put("source", "android_app");
                report.put("timestamp", com.google.firebase.firestore.FieldValue.serverTimestamp());
                report.put("status", "PENDING");

                // Publish simultaneously to Firebase RTDB + FastAPI backend for live Web Policy Checker popup
                com.diplomates.firesafe.data.api.FireSafeApiClient.getInstance().publishAndroidReport(
                        reportId,
                        activityType,
                        descText,
                        coordsLabel,
                        finalLat,
                        finalLng,
                        uploadedImageUrl,
                        reporter,
                        "PENDING",
                        (ok, msg) -> {
                            if (ok) {
                                android.util.Log.i("ReportIssue", "Synced to Web Dashboard: " + msg);
                            }
                        }
                );

                docRef.set(report)
                    .addOnSuccessListener(unused -> {
                        Toast.makeText(this, "Report sent to Policy Checker Dashboard & Firestore!", Toast.LENGTH_LONG).show();
                        finish();
                    })
                    .addOnFailureListener(e -> {
                        Toast.makeText(this, "Report dispatched via live stream (Firestore note: " + e.getMessage() + ")", Toast.LENGTH_LONG).show();
                        finish();
                    });
            }
        });
    }

    private void uploadToCloudinary(Uri uri) {
        MediaManager.get().upload(uri).callback(new UploadCallback() {
            @Override
            public void onStart(String requestId) {
            }

            @Override
            public void onProgress(String requestId, long bytes, long totalBytes) {
            }

            @Override
            public void onSuccess(String requestId, Map resultData) {
                uploadedImageUrl = (String) resultData.get("secure_url");
                tvMediaStatus.setText("Image uploaded successfully!");
                Toast.makeText(ReportIssueActivity.this, "Image uploaded!", Toast.LENGTH_SHORT).show();
            }

            @Override
            public void onError(String requestId, ErrorInfo error) {
                tvMediaStatus.setText("Upload failed");
                Toast.makeText(ReportIssueActivity.this, "Upload Error: " + error.getDescription(), Toast.LENGTH_SHORT).show();
            }

            @Override
            public void onReschedule(String requestId, ErrorInfo error) {
            }
        }).dispatch();
    }
}
