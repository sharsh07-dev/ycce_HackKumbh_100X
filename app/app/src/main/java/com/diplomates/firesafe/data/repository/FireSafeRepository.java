package com.diplomates.firesafe.data.repository;

import com.diplomates.firesafe.data.model.ChatMessage;
import com.diplomates.firesafe.data.model.EvacuationStep;
import com.diplomates.firesafe.data.model.FireAlert;
import com.diplomates.firesafe.data.model.FireRiskStatus;
import com.diplomates.firesafe.data.model.PrecautionItem;
import com.diplomates.firesafe.data.model.SafeShelter;
import com.diplomates.firesafe.data.model.SosEvent;
import com.diplomates.firesafe.data.model.WildfireAffectedZone;
import com.diplomates.firesafe.data.model.WildfireData;
import com.diplomates.firesafe.data.model.WildfireIncident;
import com.diplomates.firesafe.data.model.WildfireNode;
import com.diplomates.firesafe.data.model.WildfirePrediction;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.List;
import java.util.Locale;

public class FireSafeRepository {

    private static FireSafeRepository instance;

    public interface OnRiskStatusChangedListener {
        void onRiskStatusChanged(FireRiskStatus newStatus, boolean isOffline);
    }

    public static final String NAGPUR_DEFAULT_NAME = "Sitabuldi / Nag River Basin, Nagpur";
    public static final double NAGPUR_CENTER_LAT = 21.1458;
    public static final double NAGPUR_CENTER_LNG = 79.0882;
    private static final double NAGPUR_PROXIMITY_RADIUS_KM = 80.0;

    private final List<OnRiskStatusChangedListener> listeners = new ArrayList<>();
    private FireRiskStatus currentRiskStatus = FireRiskStatus.SAFE;
    private WildfireData currentWildfireData = null;
    private boolean isOffline = false;
    private String currentLocationName = NAGPUR_DEFAULT_NAME;
    private double currentLatitude = NAGPUR_CENTER_LAT;
    private double currentLongitude = NAGPUR_CENTER_LNG;
    private int simulatedBatteryPercent = 84;

    private final List<FireAlert> alertsList = new ArrayList<>();
    private final List<SafeShelter> sheltersList = new ArrayList<>();
    private final List<ChatMessage> chatMessages = new ArrayList<>();
    private final List<PreacuationContact> emergencyContacts = new ArrayList<>();
    private final List<PrecautionItem> precautionsList = new ArrayList<>();
    private final List<PrecautionItem> droughtAwarenessList = new ArrayList<>();

    public static class PreacuationContact {
        public String name;
        public String phone;
        public String relation;

        public PreacuationContact(String name, String phone, String relation) {
            this.name = name;
            this.phone = phone;
            this.relation = relation;
        }
    }

    private FireSafeRepository() {
        instance = this;
        this.currentWildfireData = WildfireData.createDefaultNormalState();
        initSampleData();
    }

    public static synchronized FireSafeRepository getInstance() {
        if (instance == null) {
            instance = new FireSafeRepository();
        }
        return instance;
    }

    public static FireSafeRepository getInstanceOrNull() {
        return instance;
    }

    public void addListener(OnRiskStatusChangedListener listener) {
        if (!listeners.contains(listener)) {
            listeners.add(listener);
            listener.onRiskStatusChanged(currentRiskStatus, isOffline);
        }
    }

    public void removeListener(OnRiskStatusChangedListener listener) {
        listeners.remove(listener);
    }

    public FireRiskStatus getCurrentRiskStatus() {
        return currentRiskStatus;
    }

    public void setRiskStatus(FireRiskStatus newStatus) {
        this.currentRiskStatus = newStatus;
        notifyListeners();
    }

    public boolean isOffline() {
        return isOffline;
    }

    public void setOffline(boolean offline) {
        this.isOffline = offline;
        notifyListeners();
    }

    private void notifyListeners() {
        for (OnRiskStatusChangedListener l : new ArrayList<>(listeners)) {
            l.onRiskStatusChanged(currentRiskStatus, isOffline);
        }
    }

    public void syncWithApi(com.diplomates.firesafe.data.api.FireSafeApiClient.LocationRiskResult result) {
        if (result == null) return;
        if (result.locationName != null && !result.locationName.isEmpty()) {
            this.currentLocationName = result.locationName;
        }
        if (result.latitude != 0) this.currentLatitude = result.latitude;
        if (result.longitude != 0) this.currentLongitude = result.longitude;

        // Ground truth for wildfire threat strictly reflects real Firebase IoT sensor nodes & incident state
        if (currentWildfireData != null && currentWildfireData.hasActiveFire()) {
            this.currentRiskStatus = FireRiskStatus.EXTREME;
        } else if (currentWildfireData != null && currentWildfireData.hasSuspiciousActivity()) {
            this.currentRiskStatus = FireRiskStatus.WARNING;
        } else {
            this.currentRiskStatus = FireRiskStatus.SAFE;
        }

        notifyListeners();
    }

    public void updateCurrentLocation(String locationName, double latitude, double longitude) {
        if (locationName != null && !locationName.trim().isEmpty()) {
            this.currentLocationName = locationName.trim();
        }
        if (latitude != 0) {
            this.currentLatitude = latitude;
        }
        if (longitude != 0) {
            this.currentLongitude = longitude;
        }
    }

    public String getCurrentLocationName() { return currentLocationName; }
    public double getCurrentLatitude() { return currentLatitude; }
    public double getCurrentLongitude() { return currentLongitude; }
    public int getSimulatedBatteryPercent() { return simulatedBatteryPercent; }

    public List<FireAlert> getAlerts() {
        return Collections.unmodifiableList(alertsList);
    }

    public void addCustomAlert(FireAlert alert) {
        if (alert != null) {
            alertsList.add(0, alert);
            notifyListeners();
        }
    }

    public WildfireData getWildfireData() {
        return currentWildfireData;
    }

    public boolean hasActiveFire() {
        if (currentWildfireData != null && currentWildfireData.isForcedSafe()) {
            return false;
        }
        return currentWildfireData != null && currentWildfireData.hasActiveFire();
    }

    public boolean hasHighRisk() {
        if (currentWildfireData != null && currentWildfireData.isForcedSafe()) {
            return false;
        }
        return currentWildfireData != null && currentWildfireData.hasHighRisk();
    }

    public boolean hasFireOrHighThreat() {
        if (currentWildfireData != null && currentWildfireData.isForcedSafe()) {
            return false;
        }
        return hasActiveFire() || hasHighRisk() || currentRiskStatus == FireRiskStatus.HIGH || currentRiskStatus == FireRiskStatus.EXTREME;
    }

    public boolean hasSuspiciousActivity() {
        if (currentWildfireData != null && currentWildfireData.isForcedSafe()) {
            return false;
        }
        return currentWildfireData != null && currentWildfireData.hasSuspiciousActivity();
    }

    public void forceSetFireState(boolean enableFire, double fireLat, double fireLng) {
        if (currentWildfireData == null) {
            currentWildfireData = WildfireData.createDefaultNormalState();
        }

        if (enableFire) {
            this.currentRiskStatus = FireRiskStatus.HIGH;
            currentWildfireData.setManualOverride(true, "HIGH");
            double lat = fireLat != 0 ? fireLat : (currentLatitude + 0.0055);
            double lng = fireLng != 0 ? fireLng : (currentLongitude + 0.0045);
            currentWildfireData.synthesizeActiveFireIncident();

            // Retain only non-realtime historical alerts
            List<FireAlert> retained = new ArrayList<>();
            for (FireAlert a : alertsList) {
                if (a.getTimelineBucket() != FireAlert.TimelineBucket.ACTIVE_NOW) {
                    retained.add(a);
                }
            }
            alertsList.clear();
            FireAlert activeAlert = new FireAlert(
                    "wf_high_" + System.currentTimeMillis(),
                    "HIGH FLOOD RISK DETECTED",
                    "River & Drainage Sector",
                    FireRiskStatus.HIGH,
                    computeDistanceKm(currentLatitude, currentLongitude, lat, lng),
                    "Just now",
                    "North-East",
                    "1.8 km² NORTH_EAST",
                    "HIGH WATER WARNING: Elevated water level and surge telemetry confirmed near your sector. High-ground shelters outside flood perimeter are open.",
                    lat, lng,
                    true,
                    FireAlert.TimelineBucket.ACTIVE_NOW
            );
            alertsList.add(0, activeAlert);
            alertsList.addAll(retained);
        } else {
            this.currentRiskStatus = FireRiskStatus.SAFE;
            currentWildfireData.setManualOverride(true, "SAFE");

            // Retain only non-realtime historical alerts (clear active alerts)
            List<FireAlert> retained = new ArrayList<>();
            for (FireAlert a : alertsList) {
                if (a.getTimelineBucket() != FireAlert.TimelineBucket.ACTIVE_NOW) {
                    retained.add(a);
                }
            }
            alertsList.clear();
            FireAlert safeAlert = new FireAlert(
                    "wf_safe_" + System.currentTimeMillis(),
                    "ALL-CLEAR: Sector Safe & Water Normal",
                    "Bibwewadi / Katraj Lake Sector",
                    FireRiskStatus.SAFE,
                    0.0,
                    "Just now",
                    "All Sectors",
                    "Basin Normal",
                    "Flood threat successfully subsided. All hydro-sensor gauges report normal water levels. Designated high-ground shelters remain open if needed.",
                    currentLatitude, currentLongitude,
                    false,
                    FireAlert.TimelineBucket.ACTIVE_NOW
            );
            alertsList.add(0, safeAlert);
            alertsList.addAll(retained);
        }
        notifyListeners();
    }

    public void syncWithWildfireData(WildfireData data) {
        if (data == null) return;
        this.currentWildfireData = data;

        // If manualSafeOverride is active, force SAFE state!
        if (data.isForcedSafe()) {
            this.currentRiskStatus = FireRiskStatus.SAFE;
            List<FireAlert> retained = new ArrayList<>();
            for (FireAlert a : alertsList) {
                if (a.getTimelineBucket() != FireAlert.TimelineBucket.ACTIVE_NOW) {
                    retained.add(a);
                }
            }
            alertsList.clear();
            FireAlert safeAlert = new FireAlert(
                    "wf_safe_" + System.currentTimeMillis(),
                    "ALL-CLEAR: Sector Safe & Water Normal",
                    "Bibwewadi / Katraj Lake Sector",
                    FireRiskStatus.SAFE,
                    0.0,
                    "Just now",
                    "All Sectors",
                    "Basin Normal",
                    "Flood threat successfully subsided. All hydro-sensor channels report normal water levels.",
                    currentLatitude, currentLongitude,
                    false,
                    FireAlert.TimelineBucket.ACTIVE_NOW
            );
            alertsList.add(0, safeAlert);
            alertsList.addAll(retained);
            notifyListeners();
            return;
        }

        // Retain only non-realtime historical alerts
        List<FireAlert> retained = new ArrayList<>();
        for (FireAlert a : alertsList) {
            if (a.getTimelineBucket() != FireAlert.TimelineBucket.ACTIVE_NOW) {
                retained.add(a);
            }
        }
        alertsList.clear();
        alertsList.addAll(retained);

        if (data.hasActiveFire()) {
            this.currentRiskStatus = FireRiskStatus.EXTREME;

            WildfireIncident inc = data.getPrimaryActiveIncident();
            List<WildfireNode> fireNodes = data.getActiveFireNodes();
            WildfireNode primaryNode = (!fireNodes.isEmpty()) ? fireNodes.get(0) : null;
            WildfireAffectedZone zone = data.getPrimaryAffectedZone();
            WildfirePrediction pred = data.getPrimaryPrediction();

            double lat = primaryNode != null ? primaryNode.getLatitude() : (inc != null ? inc.getLatitude() : 18.5204);
            double lng = primaryNode != null ? primaryNode.getLongitude() : (inc != null ? inc.getLongitude() : 73.8567);
            String nodeName = primaryNode != null ? primaryNode.getName() : "Hydro Gauge Node (WF-001)";
            double temp = primaryNode != null ? primaryNode.getTemperature() : 42.6;
            double conf = inc != null ? inc.getConfidence() : (primaryNode != null ? primaryNode.getConfidence() : 0.95);
            String spread = pred != null ? (pred.getPredictedAreaKm2() + " km² " + pred.getDirection()) : "12.4 km² NORTH_EAST";

            FireAlert activeFireAlert = new FireAlert(
                    "wf_active_" + System.currentTimeMillis(),
                    "FLASH FLOOD SURGE CONFIRMED",
                    nodeName + " Basin",
                    FireRiskStatus.EXTREME,
                    computeDistanceKm(currentLatitude, currentLongitude, lat, lng),
                    "Just now",
                    pred != null ? pred.getDirection() : "North-East",
                    spread,
                    "EVACUATE TO HIGH GROUND: Water level & flood overflow sensors triggered (" + (int)(conf * 100) + "% confidence). Follow elevated evacuation corridor to nearest high-ground shelter.",
                    lat, lng,
                    true,
                    FireAlert.TimelineBucket.ACTIVE_NOW
            );
            alertsList.add(0, activeFireAlert);

        } else if (data.hasHighRisk() || data.hasSuspiciousActivity()) {
            this.currentRiskStatus = FireRiskStatus.HIGH;

            List<WildfireNode> highNodes = data.getHighRiskNodes();
            WildfireNode sn = (!highNodes.isEmpty()) ? highNodes.get(0) : null;
            double lat = sn != null ? sn.getLatitude() : 18.5204;
            double lng = sn != null ? sn.getLongitude() : 73.8567;
            String nodeName = sn != null ? sn.getName() : "Hydro Gauge Node (WF-001)";
            double temp = sn != null ? sn.getTemperature() : 35.0;

            String anomalyType;
            if (sn != null && sn.isSmokeHigh() && sn.isTemperatureHigh()) {
                anomalyType = "Water Surge Probe (" + sn.getMq() + ") & Heavy Runoff (" + sn.getHumidity() + "% RH)";
            } else if (sn != null && sn.isSmokeHigh()) {
                anomalyType = "Water Level Sensor High (Probe: " + sn.getMq() + ")";
            } else if (sn != null && sn.isTemperatureHigh()) {
                anomalyType = "Hydro Sensor Surge Alert (" + temp + " units)";
            } else {
                anomalyType = "Elevated Hydro Telemetry (" + (sn != null ? sn.getStatus() : "HIGH") + ")";
            }

            FireAlert highAlert = new FireAlert(
                    "wf_high_" + System.currentTimeMillis(),
                    "HIGH FLOOD RISK DETECTED",
                    nodeName + " Basin",
                    FireRiskStatus.HIGH,
                    computeDistanceKm(currentLatitude, currentLongitude, lat, lng),
                    "Just now",
                    "Basin Watch",
                    "0.5 m/hr surge",
                    "HIGH WATER WARNING: " + anomalyType + ". Move valuables upstairs and monitor live flood map telemetry.",
                    lat, lng,
                    true,
                    FireAlert.TimelineBucket.ACTIVE_NOW
            );
            alertsList.add(0, highAlert);

        } else {
            // NORMAL STATE: NO FIRE EXISTS!
            this.currentRiskStatus = FireRiskStatus.SAFE;
        }

        notifyListeners();
    }

    public double computeDistanceKm(double lat1, double lon1, double lat2, double lon2) {
        double dLat = Math.toRadians(lat2 - lat1);
        double dLon = Math.toRadians(lon2 - lon1);
        double a = Math.sin(dLat / 2) * Math.sin(dLat / 2) +
                Math.cos(Math.toRadians(lat1)) * Math.cos(Math.toRadians(lat2)) *
                        Math.sin(dLon / 2) * Math.sin(dLon / 2);
        double c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
        return Math.max(0.1, 6371.0 * c);
    }

    public FireAlert getActiveNearbyAlert() {
        if (!hasActiveFire() && !hasSuspiciousActivity()) {
            return null;
        }
        for (FireAlert alert : alertsList) {
            if (alert.getTimelineBucket() == FireAlert.TimelineBucket.ACTIVE_NOW) {
                return alert;
            }
        }
        return null;
    }

    private List<SafeShelter> buildDynamicShelters(List<SafeShelter> source) {
        double distToNagpur = computeDistanceKm(currentLatitude, currentLongitude, NAGPUR_CENTER_LAT, NAGPUR_CENTER_LNG);
        boolean isNearNagpur = distToNagpur <= NAGPUR_PROXIMITY_RADIUS_KM;
        double refLat = isNearNagpur ? currentLatitude : NAGPUR_CENTER_LAT;
        double refLng = isNearNagpur ? currentLongitude : NAGPUR_CENTER_LNG;

        List<SafeShelter> updated = new ArrayList<>();
        for (SafeShelter s : source) {
            double distKm = Math.round(computeDistanceKm(refLat, refLng, s.getLatitude(), s.getLongitude()) * 10.0) / 10.0;
            int etaMins = Math.max(4, (int) Math.round(distKm * 3.0));
            updated.add(new SafeShelter(
                    s.getId(),
                    s.getName(),
                    s.getAddress(),
                    distKm,
                    etaMins,
                    s.isOpen(),
                    s.getAvailableCapacity(),
                    s.getTotalCapacity(),
                    s.getContactPhone(),
                    s.getAmenities(),
                    s.getLatitude(),
                    s.getLongitude()
            ));
        }
        Collections.sort(updated, (a, b) -> Double.compare(a.getDistanceKm(), b.getDistanceKm()));
        return updated;
    }

    public List<SafeShelter> getSheltersOutsideDangerZone() {
        if (!hasFireOrHighThreat()) {
            return Collections.unmodifiableList(buildDynamicShelters(sheltersList));
        }

        double fireLat = currentLatitude + 0.0055;
        double fireLng = currentLongitude + 0.0045;
        double dangerRadiusKm = 2.0;

        if (currentWildfireData != null) {
            WildfireIncident inc = currentWildfireData.getPrimaryActiveIncident();
            List<WildfireNode> fireNodes = currentWildfireData.getActiveFireNodes();
            List<WildfireNode> highNodes = currentWildfireData.getHighRiskNodes();
            WildfireNode primaryNode = (!fireNodes.isEmpty()) ? fireNodes.get(0)
                    : ((!highNodes.isEmpty()) ? highNodes.get(0) : null);
            if (primaryNode != null && primaryNode.getLatitude() != 0) {
                fireLat = primaryNode.getLatitude();
                fireLng = primaryNode.getLongitude();
            } else if (inc != null && inc.getLatitude() != 0) {
                fireLat = inc.getLatitude();
                fireLng = inc.getLongitude();
            }
            WildfireAffectedZone zone = currentWildfireData.getPrimaryAffectedZone();
            if (zone != null && zone.getRadiusKm() > 0) {
                dangerRadiusKm = Math.max(dangerRadiusKm, zone.getRadiusKm() + 0.4);
            }
        }

        FireAlert activeAlert = getActiveNearbyAlert();
        if (activeAlert != null && activeAlert.getLatitude() != 0) {
            fireLat = activeAlert.getLatitude();
            fireLng = activeAlert.getLongitude();
        }

        List<SafeShelter> safeOutside = new ArrayList<>();
        for (SafeShelter s : sheltersList) {
            double distToFire = computeDistanceKm(s.getLatitude(), s.getLongitude(), fireLat, fireLng);
            if (distToFire > dangerRadiusKm) {
                safeOutside.add(s);
            }
        }

        if (safeOutside.isEmpty() && !sheltersList.isEmpty()) {
            List<SafeShelter> sorted = new ArrayList<>(sheltersList);
            final double fLat = fireLat;
            final double fLng = fireLng;
            Collections.sort(sorted, (a, b) -> Double.compare(
                    computeDistanceKm(b.getLatitude(), b.getLongitude(), fLat, fLng),
                    computeDistanceKm(a.getLatitude(), a.getLongitude(), fLat, fLng)
            ));
            safeOutside.add(sorted.get(0));
        }

        return Collections.unmodifiableList(buildDynamicShelters(safeOutside));
    }

    public List<SafeShelter> getShelters() {
        if (hasFireOrHighThreat()) {
            return Collections.unmodifiableList(getSheltersOutsideDangerZone());
        }
        return Collections.unmodifiableList(buildDynamicShelters(sheltersList));
    }

    public SafeShelter getNearestShelter() {
        List<SafeShelter> safeList = getShelters();
        return safeList.isEmpty() ? null : safeList.get(0);
    }

    public List<ChatMessage> getChatHistory() {
        return Collections.unmodifiableList(chatMessages);
    }

    public List<PreacuationContact> getEmergencyContacts() {
        return emergencyContacts;
    }

    public List<PrecautionItem> getPrecautions() {
        return Collections.unmodifiableList(precautionsList);
    }

    public List<PrecautionItem> getDroughtAwarenessItems() {
        return Collections.unmodifiableList(droughtAwarenessList);
    }

    public List<EvacuationStep> getSafeEvacuationSteps() {
        SafeShelter nearest = getNearestShelter();
        String shelterName = nearest != null ? nearest.getName() : "Seminary Hills Ridge Flood Shelter";
        List<EvacuationStep> steps = new ArrayList<>();
        steps.add(new EvacuationStep(1, "Move uphill away from Nag River & Ambazari overflow drains", 400, false, "Avoid submerged underpasses and low-lying nalla crossings"));
        steps.add(new EvacuationStep(2, "Follow elevated Civil Lines / Kingsway arterial ridge", 1100, true, "AI Risk Avoidance: Low-lying Sitabuldi & Shankar Nagar basins flagged"));
        steps.add(new EvacuationStep(3, "Proceed along high-ground avenue toward " + shelterName, 600, false, "Verified elevated corridor outside active flood zone"));
        steps.add(new EvacuationStep(4, "Arrive at " + shelterName, 200, false, "Verified Nagpur Flood Safe Shelter with medical aid, clean water & dry supplies"));
        return steps;
    }

    public ChatMessage sendUserMessage(String userText) {
        String timestamp = new SimpleDateFormat("hh:mm a", Locale.getDefault()).format(new Date());
        ChatMessage userMsg = new ChatMessage("msg_" + System.currentTimeMillis(), userText, true, timestamp, null, false);
        chatMessages.add(userMsg);

        // Intelligent emergency AI response generation based on AquaSafe safety playbook
        ChatMessage aiReply = generateSanthiResponse(userText);
        chatMessages.add(aiReply);
        return aiReply;
    }

    public ChatMessage addUserMessage(String userText) {
        String timestamp = new SimpleDateFormat("hh:mm a", Locale.getDefault()).format(new Date());
        ChatMessage userMsg = new ChatMessage("msg_" + System.currentTimeMillis(), userText, true, timestamp, null, false);
        chatMessages.add(userMsg);
        return userMsg;
    }

    public void addAiMessage(ChatMessage aiMsg) {
        if (aiMsg != null) {
            chatMessages.add(aiMsg);
        }
    }

    public ChatMessage generateFallbackAiResponse(String userText) {
        return generateSanthiResponse(userText);
    }

    private ChatMessage generateSanthiResponse(String input) {
        String lower = input.toLowerCase(Locale.ROOT);
        String timestamp = new SimpleDateFormat("hh:mm a", Locale.getDefault()).format(new Date());
        List<String> chips = new ArrayList<>();

        if (lower.contains("what should i do") || lower.contains("action") || lower.contains("now")) {
            SafeShelter nearest = getNearestShelter();
            String shelterSummary = nearest != null
                    ? String.format(Locale.US, "%s (%.1f km away)", nearest.getName(), nearest.getDistanceKm())
                    : "Seminary Hills Ridge Flood Shelter";
            chips.add("Show safe route");
            chips.add("Nearest shelter");
            chips.add("Emergency contacts");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "Priority Protocol for your current area:\n\n" +
                "1. If flood risk is HIGH or EXTREME, move immediately to elevated high ground.\n" +
                "2. Never walk, swim, or drive through moving floodwater (Turn Around, Don't Drown).\n" +
                "3. Switch off main electricity and gas if water begins entering your home.\n" +
                "4. Nearest high-ground Nagpur shelter is " + shelterSummary + ".\n" +
                "5. Tap SOS below or call Nagpur DDMA Helpline 1077 / 0712-2562668 if stranded.",
                false, timestamp, chips, true
            );
        } else if (lower.contains("safe") || lower.contains("area") || lower.contains("risk")) {
            chips.add("View flood map");
            chips.add("Evacuate now");
            if (currentRiskStatus == FireRiskStatus.SAFE) {
                return new ChatMessage(
                    "ai_" + System.currentTimeMillis(),
                    "Your current coordinates (" + String.format(Locale.US, "%.4f, %.4f", currentLatitude, currentLongitude) +
                    ") are categorized as SAFE. Water levels and river gauges are normal within a 5 km radius. Continue monitoring updates.",
                    false, timestamp, chips, false
                );
            } else {
                return new ChatMessage(
                    "ai_" + System.currentTimeMillis(),
                    "WARNING: Elevated flood surge detected near Nag River & Ambazari drainage channels. Flow rate is rising rapidly. Move to high ground immediately.",
                    false, timestamp, chips, true
                );
            }
        } else if (lower.contains("shelter") || lower.contains("where")) {
            SafeShelter nearest = getNearestShelter();
            String details = nearest != null
                    ? String.format(Locale.US,
                            "• %s\n• Address: %s\n• Distance: %.1f km (approx %d min drive)\n• Status: Verified Open (%d spots available)\n• Helpline: %s",
                            nearest.getName(), nearest.getAddress(), nearest.getDistanceKm(),
                            nearest.getTravelTimeMinutes(), nearest.getAvailableCapacity(), nearest.getContactPhone())
                    : "• Seminary Hills Ridge Flood Shelter, Nagpur";
            chips.add("Start Safe Navigation");
            chips.add("Call Shelter");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "The nearest verified Nagpur high-ground flood shelter is:\n\n" + details,
                false, timestamp, chips, false
            );
        } else if (lower.contains("evacuate") || lower.contains("route")) {
            chips.add("Open Evacuation Navigation");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "High-Ground Evacuation Recommendation (Nagpur):\n" +
                "Take the elevated Seminary Hills / Civil Lines ridge corridor. Do NOT cross flooded Nag River bridges, Mor Bhavan low-lying roads, or Ambazari outflow channels.",
                false, timestamp, chips, true
            );
        } else if (lower.contains("carry") || lower.contains("bag") || lower.contains("pack")) {
            chips.add("Checklist: Go-Bag");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "Essential Flood & Water Safety Go-Bag:\n" +
                "✓ Government IDs & Phone in waterproof dry-pouch\n" +
                "✓ 3-day supply of sealed drinking water & purification tablets\n" +
                "✓ Personal medications & first-aid kit\n" +
                "✓ High-visibility whistle, flashlight & life vest/flotation\n" +
                "✓ Dry change of clothes & waterproof footwear\n" +
                "✓ Charged power bank & emergency contacts card.",
                false, timestamp, chips, false
            );
        } else if (lower.contains("internet") || lower.contains("offline")) {
            chips.add("Cached map info");
            chips.add("SMS emergency protocol");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "Offline Playbook Active:\n" +
                "• Your local flood map tiles and high-ground shelter directory are cached locally on this device.\n" +
                "• The SOS button will automatically fall back to SMS to +91 112 and your emergency contacts if cell data is unreachable.",
                false, timestamp, chips, false
            );
        } else if (lower.contains("drought") || lower.contains("dry") || lower.contains("scarcity") || lower.contains("awareness")) {
            chips.add("What not to do in drought");
            chips.add("Nearest shelter");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "Drought Awareness & What NOT to Do:\n\n" +
                "• Watch early dry-spell & groundwater drops and store 3–5 days of covered clean drinking water.\n" +
                "• Reuse safe RO reject / rinse greywater for flushing and non-edible plants.\n\n" +
                "What NOT to Do:\n" +
                "✕ Do NOT wash vehicles or driveways with a running hose.\n" +
                "✕ Do NOT leave taps running or ignore dripping leaks.\n" +
                "✕ Do NOT drink untreated stagnant well/pond water without boiling or filtration.\n" +
                "✕ Do NOT flood-irrigate in midday heat or burn dry grass/crop residue.",
                false, timestamp, chips, false
            );
        } else {
            chips.add("What should I do now?");
            chips.add("Where is the nearest shelter?");
            chips.add("Is my area safe?");
            return new ChatMessage(
                "ai_" + System.currentTimeMillis(),
                "I am SANthi, your AquaSafe water safety assistant. I can guide you to high-ground shelters, flood-safe evacuation routes, water level updates, and drowning/flood precautions. How can I help right now?",
                false, timestamp, chips, false
            );
        }
    }

    public SosEvent dispatchEmergencySos() {
        return dispatchEmergencySos(currentLatitude, currentLongitude, currentLocationName, simulatedBatteryPercent, currentRiskStatus);
    }

    public SosEvent dispatchEmergencySos(double lat, double lng, String locationName, int batteryPercent, FireRiskStatus riskStatus) {
        String timestamp = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.getDefault()).format(new Date());
        String id = "SOS-" + System.currentTimeMillis();
        SosEvent event = new SosEvent(
            id,
            timestamp,
            lat,
            lng,
            locationName != null ? locationName : currentLocationName,
            batteryPercent,
            SosEvent.TransmissionStatus.SENDING
        );
        event.setDispatchId(id);
        event.setRiskLevel(riskStatus != null ? riskStatus.name() : "HIGH");
        event.setSeverity("CRITICAL");
        return event;
    }

    private void initSampleData() {
        // Initial state is clean & safe. Active alerts are populated dynamically from Firebase Realtime Database.

        alertsList.add(new FireAlert(
            "alt_01",
            "Hydro-Defense Sensor Mesh Active",
            "Ambazari Lake Outflow & Nag River Basin, Nagpur",
            FireRiskStatus.SAFE,
            0.0,
            "10m ago",
            "Local Basin",
            "All gauges online",
            "Real-time IoT hydro telemetry connected: ultrasonic water-level and flood flow sensors active across Nagpur basin perimeters.",
            21.1458, 79.0882,
            false,
            FireAlert.TimelineBucket.ACTIVE_NOW
        ));

        alertsList.add(new FireAlert(
            "alt_03",
            "Controlled Reservoir Spillway Check",
            "Gorewada & Pili River Basin, Nagpur",
            FireRiskStatus.SAFE,
            3.1,
            "2 hours ago",
            "North-West",
            "Managed by NMC & Irrigation Dept",
            "Water levels stabilized; primary high-ground evacuation corridors clear for transit",
            21.1760, 79.0440,
            false,
            FireAlert.TimelineBucket.TODAY
        ));

        alertsList.add(new FireAlert(
            "alt_04",
            "Heavy Monsoon Runoff Advisory",
            "Nag Riverfront, Shankar Nagar & Low-Lying Culverts",
            FireRiskStatus.WARNING,
            2.2,
            "Yesterday 4:00 PM",
            "Regional",
            "Rainfall > 45 mm/hr",
            "Avoid crossing low-lying causeways or entering fast-flowing drainage channels; keep Nagpur high-ground shelters ready",
            21.1380, 79.0680,
            false,
            FireAlert.TimelineBucket.EARLIER
        ));

        // High-ground Flood-Safe Shelters near Nagpur located OUTSIDE low-lying river & lake overflow zones
        sheltersList.add(new SafeShelter(
            "sh_ngp_01",
            "Seminary Hills Ridge Flood Shelter",
            "Elevated Ridge Sector, Seminary Hills, Nagpur",
            3.7,
            11,
            true,
            320,
            420,
            "+91 712 256 2668 / 1077",
            Arrays.asList("Natural High Ground", "Drinking Water", "Generator Backup", "Medical Aid", "Life Jackets"),
            21.1639, 79.0570
        ));

        sheltersList.add(new SafeShelter(
            "sh_ngp_02",
            "Sitabuldi Fort Ridge Assembly Hub",
            "Elevated Sitabuldi Hillock, Central Nagpur",
            0.4,
            4,
            true,
            250,
            350,
            "+91 712 256 2668 / 1077",
            Arrays.asList("Elevated Hillock", "Purified Water", "First Aid Unit", "Emergency Rations", "Charging Hub"),
            21.1483, 79.0850
        ));

        sheltersList.add(new SafeShelter(
            "sh_ngp_03",
            "Kasturchand Park NMC Relief Pavilion",
            "Kingsway Rd, Civil Lines, Near Zero Mile, Nagpur",
            1.1,
            5,
            true,
            400,
            500,
            "+91 712 256 2668 / 1077",
            Arrays.asList("NDRF/SDRF Staging", "Rescue Boat Dispatch", "Water Tankers", "Field Clinic", "Dry Kits"),
            21.1539, 79.0825
        ));

        sheltersList.add(new SafeShelter(
            "sh_ngp_04",
            "Mankapur Divisional Indoor Sports Complex",
            "Koradi Rd, Mankapur, North Nagpur",
            4.0,
            12,
            true,
            520,
            650,
            "+91 712 256 2668 / 1077",
            Arrays.asList("Covered Indoor Hall", "Backup Power", "Food & Clean Water", "Family Relief Cots", "Ambulance Access"),
            21.1808, 79.0805
        ));

        sheltersList.add(new SafeShelter(
            "sh_ngp_05",
            "VNIT Campus Upper Relief Center",
            "South Ambazari Rd, Bajaj Nagar Upper Sector, Nagpur",
            4.6,
            14,
            true,
            360,
            450,
            "+91 712 256 2668 / 1077",
            Arrays.asList("Campus Shelter Blocks", "Medical Dispensary", "Clean Drinking Water", "Generator Power", "First Aid"),
            21.1233, 79.0514
        ));

        sheltersList.add(new SafeShelter(
            "sh_ngp_06",
            "Suresh Bhat Auditorium Flood Relief Hall",
            "Reshimbagh Ground Rd, East-South Nagpur",
            2.5,
            8,
            true,
            380,
            480,
            "+91 712 256 2668 / 1077",
            Arrays.asList("Protected Auditorium", "Purified Water", "Hot Meals & Dry Kits", "Power Backup", "Medical Aid"),
            21.1371, 79.1107
        ));

        sheltersList.add(new SafeShelter(
            "sh_ngp_07",
            "GMC Ajni Elevated Relief & Medical Hub",
            "Medical College Rd, Ajni, South Nagpur",
            1.9,
            6,
            true,
            210,
            280,
            "+91 712 256 2668 / 108",
            Arrays.asList("24x7 Flood Trauma Care", "Emergency Power", "Clean Drinking Water", "Ambulance Bay"),
            21.1348, 79.1020
        ));

        // Initial SANthi message
        chatMessages.add(new ChatMessage(
            "msg_init",
            "Hello! I am SANthi, your AquaSafe water safety assistant. I continuously track flood risks, river water levels, high-ground shelters, and safe evacuation routes. How can I protect you right now?",
            false,
            "12:00 PM",
            Arrays.asList("What should I do now?", "Is my area safe?", "Where is the nearest shelter?", "How do I evacuate?"),
            false
        ));

        // Emergency Contacts start empty - user adds real contacts

        // Water & Flood Safety Precautions
        precautionsList.add(new PrecautionItem(
            "pr_01",
            "Waterproof Go-Bag & Flood Checklist",
            PrecautionItem.Category.BEFORE,
            "Prepare waterproof essentials in advance so you can move to high ground within 3 minutes.",
            Arrays.asList(
                "Seal government IDs, phone, and emergency cash in a waterproof dry-pouch",
                "Pack emergency whistle, waterproof flashlight, and spare batteries",
                "Store minimum 3 liters of sealed drinking water & purification tablets per person",
                "Keep life jacket or personal flotation device accessible near exits",
                "Pack prescription medicines for at least 7 days in waterproof bags",
                "Keep full power bank and charging cables ready"
            )
        ));

        precautionsList.add(new PrecautionItem(
            "pr_02",
            "During Rising Floodwaters — Turn Around, Don't Drown",
            PrecautionItem.Category.DURING,
            "Follow elevated AquaSafe evacuation corridors and never cross moving floodwater.",
            Arrays.asList(
                "Never walk through moving water — just 15 cm (6 inches) can knock you down",
                "Never drive into flooded roads or underpasses — 30 cm of water can float a car",
                "Stay clear of downed power lines, flooded substations, and metal poles",
                "Move immediately to higher floors or elevated terrain when water rises",
                "Follow teal safe evacuation routes on the AquaSafe app map"
            )
        ));

        precautionsList.add(new PrecautionItem(
            "pr_03",
            "If Stranded by Rising Water Inside",
            PrecautionItem.Category.TRAPPED,
            "Action steps if floodwaters surround your home or vehicle before evacuation.",
            Arrays.asList(
                "Turn off main electrical breaker and gas valve if safe to do so",
                "Move to the highest open floor or roof — never trap yourself in a closed attic",
                "If water rises inside a vehicle, abandon it immediately and move to higher ground",
                "Signal rescuers with a bright cloth, whistle, or flashlight",
                "Hold the red SOS button in this app for 3 seconds to broadcast coordinates"
            )
        ));

        precautionsList.add(new PrecautionItem(
            "pr_04",
            "Water Contamination & Post-Flood Safety",
            PrecautionItem.Category.AFTER,
            "Protecting health from contaminated floodwater and structural hazards after water recedes.",
            Arrays.asList(
                "Do not drink tap water until authorities confirm it is safe — boil or use bottled water",
                "Avoid wading in stagnant floodwater due to waterborne bacteria and hidden debris",
                "Check electrical wiring and structural foundations before turning power back on",
                "Wait for official AquaSafe clearance before returning to low-lying flood zones"
            )
        ));

        // Drought Awareness & What NOT to Do
        droughtAwarenessList.add(new PrecautionItem(
            "aw_01",
            "Understanding Drought & Early Warning Signs",
            PrecautionItem.Category.DROUGHT_AWARENESS,
            "How prolonged rainfall deficits drain rivers, reservoirs, and groundwater — and early signals to watch in Nagpur & Vidarbha.",
            Arrays.asList(
                "Track extended dry spells (>14 monsoon days without rain) and falling reservoir levels in Ambazari & Gorewada",
                "Recognize the 3 drought stages: Meteorological (rain deficit), Hydrological (river/reservoir drop), and Agricultural (crop moisture stress)",
                "Monitor local borewell recovery time, municipal supply pressure, and IMD heatwave/dry-spell alerts",
                "Check daily on elderly neighbors, children, and outdoor workers for early signs of dehydration or heat stress"
            )
        ));

        droughtAwarenessList.add(new PrecautionItem(
            "aw_02",
            "Household Water Conservation & Safe Storage",
            PrecautionItem.Category.DROUGHT_AWARENESS,
            "Proactive measures to keep clean drinking water available throughout seasonal water shortages.",
            Arrays.asList(
                "Store a clean 3–5 day emergency drinking water reserve in covered, food-grade containers",
                "Repair dripping taps, leaking toilet cisterns, and overflowing overhead tanks immediately",
                "Reuse RO reject water and final laundry rinse water for mopping, toilet flushing, and non-edible plants",
                "Take bucket baths instead of long showers, and water plants only early morning or after sunset to minimize evaporation"
            )
        ));

        droughtAwarenessList.add(new PrecautionItem(
            "aw_03",
            "What NOT to Do for Drought (Personal & Household)",
            PrecautionItem.Category.DROUGHT_DONTS,
            "Critical actions to strictly avoid during drought conditions to prevent wasting potable water and health hazards.",
            Arrays.asList(
                "Do NOT wash cars, bikes, driveways, or verandas with a running hose — always use a bucket and cloth",
                "Do NOT leave taps running while brushing teeth, shaving, soaping dishes, or pre-rinsing laundry",
                "Do NOT use drinking water for lawns, dust settling, decorative fountains, or construction curing when greywater can be used",
                "Do NOT drink stagnant pond water, discolored tanker supply, or shallow dry-season well water without boiling or filtration",
                "Do NOT drill illegal deep borewells or over-pump falling aquifers, which drains neighborhood wells faster",
                "Do NOT leave water storage drums uncovered — uncovered vessels lose water to evaporation and breed mosquitoes"
            )
        ));

        droughtAwarenessList.add(new PrecautionItem(
            "aw_04",
            "What NOT to Do for Drought (Outdoor, Heat & Farming)",
            PrecautionItem.Category.DROUGHT_DONTS,
            "Avoid high-loss irrigation, fire triggers, and heat-exposure mistakes during severe dry periods.",
            Arrays.asList(
                "Do NOT flood-irrigate crops under peak midday sun (up to 40–50% evaporates) — switch to evening drip or sprinkler irrigation",
                "Do NOT sow water-intensive crops like sugarcane or paddy when drought alerts warn of depleted dam storage",
                "Do NOT burn dry grass, leaves, or agricultural stubble — drought-parched brush turns sparks into fast wildfires",
                "Do NOT perform heavy physical labor outdoors between 12 PM and 4 PM or ignore dizziness, dark urine, and muscle cramps",
                "Do NOT hoard public tanker water or tamper with municipal distribution valves serving nearby households"
            )
        ));
    }
}
