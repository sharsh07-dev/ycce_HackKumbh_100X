package com.aquasentinel.controller;

import android.graphics.Color;
import android.os.Bundle;
import android.widget.ArrayAdapter;
import android.widget.Spinner;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.appcompat.app.AppCompatActivity;

import com.google.android.material.button.MaterialButton;
import com.google.firebase.FirebaseApp;
import com.google.firebase.database.DataSnapshot;
import com.google.firebase.database.DatabaseError;
import com.google.firebase.database.DatabaseReference;
import com.google.firebase.database.FirebaseDatabase;
import com.google.firebase.database.ValueEventListener;

import org.json.JSONObject;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.HashMap;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

public class MainActivity extends AppCompatActivity {

    private static final String FIREBASE_RTDB_URL = "https://hackkumbh-default-rtdb.firebaseio.com";
    private static final String[] STATIONS = new String[]{
            "NGP-NAG-01",
            "NGP-HNG-01",
            "NGP-NAG-02",
            "NGP-KTL-01",
            "VRD-AMR-01"
    };

    private DatabaseReference liveSignalRef;
    private DatabaseReference historyRef;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private final AtomicInteger seqCounter = new AtomicInteger(1);

    private Spinner spinnerStation;
    private TextView tvCurrentMode;
    private TextView tvSyncDetails;
    private TextView tvActionLog;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        setContentView(R.layout.activity_main);

        FirebaseApp.initializeApp(this);
        FirebaseDatabase database = FirebaseDatabase.getInstance(FIREBASE_RTDB_URL);
        liveSignalRef = database.getReference("aquasentinel/live_signal");
        historyRef = database.getReference("aquasentinel/history");

        spinnerStation = findViewById(R.id.spinnerStation);
        tvCurrentMode = findViewById(R.id.tvCurrentMode);
        tvSyncDetails = findViewById(R.id.tvSyncDetails);
        tvActionLog = findViewById(R.id.tvActionLog);

        ArrayAdapter<String> adapter = new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, STATIONS);
        spinnerStation.setAdapter(adapter);

        MaterialButton btnFakeSpike = findViewById(R.id.btnFakeSpike);
        MaterialButton btnRealSpike = findViewById(R.id.btnRealSpike);
        MaterialButton btnNormalMode = findViewById(R.id.btnNormalMode);

        btnFakeSpike.setOnClickListener(v -> sendTelemetryMode(
                "fake_spike",
                44.8,
                1.1,
                "FAKE SPIKE TEST (Sensor Fault)"
        ));

        btnRealSpike.setOnClickListener(v -> sendTelemetryMode(
                "real_spike",
                20.85,
                8.6,
                "REAL SPIKE BREACH — TAKE ACTION"
        ));

        btnNormalMode.setOnClickListener(v -> sendTelemetryMode(
                "normal",
                12.65,
                1.8,
                "NORMAL MODE (Healthy Baseline)"
        ));

        attachLiveListener();
    }

    private void attachLiveListener() {
        liveSignalRef.addValueEventListener(new ValueEventListener() {
            @Override
            public void onDataChange(@NonNull DataSnapshot snapshot) {
                if (!snapshot.exists()) {
                    tvCurrentMode.setText("READY (No signal yet)");
                    tvCurrentMode.setTextColor(Color.parseColor("#0F2942"));
                    tvSyncDetails.setText("Connected to Firebase RTDB · Tap a button below");
                    return;
                }
                String mode = String.valueOf(snapshot.child("mode").getValue());
                Object depthObj = snapshot.child("water_level_depth_m").getValue();
                Object stationObj = snapshot.child("station_code").getValue();
                Object tsObj = snapshot.child("triggered_at").getValue();

                if ("fake_spike".equals(mode)) {
                    tvCurrentMode.setText("MODE: FAKE SPIKE (SENSOR FAULT)");
                    tvCurrentMode.setTextColor(Color.parseColor("#D97706"));
                } else if ("real_spike".equals(mode)) {
                    tvCurrentMode.setText("MODE: REAL SPIKE (ALARM ACTIVE)");
                    tvCurrentMode.setTextColor(Color.parseColor("#DC2626"));
                } else {
                    tvCurrentMode.setText("MODE: NORMAL BASELINE");
                    tvCurrentMode.setTextColor(Color.parseColor("#0D9488"));
                }
                tvSyncDetails.setText("Station: " + stationObj + " · Depth: " + depthObj + " m_bgl · " + tsObj);
            }

            @Override
            public void onCancelled(@NonNull DatabaseError error) {
                tvCurrentMode.setText("FIREBASE LISTENER ERROR");
                tvCurrentMode.setTextColor(Color.parseColor("#DC2626"));
                tvSyncDetails.setText("RTDB Read Error: " + error.getMessage() + " (Check Test Mode rules)");
            }
        });
    }

    private void sendTelemetryMode(String mode, double depthMeters, double dischargeLps, String label) {
        String stationCode = String.valueOf(spinnerStation.getSelectedItem());
        int seq = seqCounter.getAndIncrement();
        long nowMs = System.currentTimeMillis();

        SimpleDateFormat iso = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss.SSS'Z'", Locale.US);
        iso.setTimeZone(TimeZone.getTimeZone("UTC"));
        String triggeredAt = iso.format(new Date(nowMs));
        String eventId = "evt_" + nowMs + "_" + seq;

        Map<String, Object> payload = new HashMap<>();
        payload.put("event_id", eventId);
        payload.put("mode", mode);
        payload.put("station_code", stationCode);
        payload.put("water_level_depth_m", depthMeters);
        payload.put("discharge_lps", dischargeLps);
        payload.put("rainfall_mm", 0.0);
        payload.put("label", label);
        payload.put("source", "android_apk_controller");
        payload.put("triggered_at", triggeredAt);
        payload.put("seq", seq);

        tvActionLog.setText("Sending [" + mode.toUpperCase(Locale.US) + "] for " + stationCode + "...");

        // Primary write via official Firebase Realtime Database SDK (google-services.json)
        liveSignalRef.setValue(payload)
                .addOnSuccessListener(unused -> {
                    historyRef.push().setValue(payload);
                    tvActionLog.setText("Synced to Firebase RTDB -> " + label + " (" + depthMeters + " m_bgl @ " + stationCode + ")");
                })
                .addOnFailureListener(e -> {
                    // Fallback direct HTTPS PUT so custom rules / older devices report clearly
                    tvActionLog.setText("SDK write error (" + e.getMessage() + "), trying HTTPS REST...");
                    sendViaRestFallback(payload, label);
                });
    }

    private void sendViaRestFallback(Map<String, Object> payload, String label) {
        executor.execute(() -> {
            HttpURLConnection conn = null;
            try {
                URL url = new URL(FIREBASE_RTDB_URL + "/aquasentinel/live_signal.json");
                conn = (HttpURLConnection) url.openConnection();
                conn.setRequestMethod("PUT");
                conn.setRequestProperty("Content-Type", "application/json; charset=UTF-8");
                conn.setDoOutput(true);
                conn.setConnectTimeout(8000);
                conn.setReadTimeout(8000);

                JSONObject json = new JSONObject(payload);
                try (OutputStream os = conn.getOutputStream()) {
                    os.write(json.toString().getBytes(StandardCharsets.UTF_8));
                }
                int code = conn.getResponseCode();
                runOnUiThread(() -> {
                    if (code >= 200 && code < 300) {
                        tvActionLog.setText("Synced via Firebase REST (" + code + ") -> " + label);
                    } else {
                        tvActionLog.setText("Firebase HTTP " + code + " — ensure RTDB rules permit .read/.write.");
                    }
                });
            } catch (Exception ex) {
                runOnUiThread(() -> tvActionLog.setText("Network error: " + ex.getMessage()));
            } finally {
                if (conn != null) conn.disconnect();
            }
        });
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        executor.shutdownNow();
    }
}
