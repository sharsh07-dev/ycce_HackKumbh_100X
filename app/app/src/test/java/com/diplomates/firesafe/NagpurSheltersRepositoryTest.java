package com.diplomates.firesafe;

import com.diplomates.firesafe.data.model.SafeShelter;
import com.diplomates.firesafe.data.repository.FireSafeRepository;

import org.junit.After;
import org.junit.Test;

import java.util.HashSet;
import java.util.List;
import java.util.Set;

import static org.junit.Assert.*;

public class NagpurSheltersRepositoryTest {

    @After
    public void resetRepositoryState() {
        FireSafeRepository repo = FireSafeRepository.getInstance();
        repo.forceSetFireState(false, 0, 0);
        repo.updateCurrentLocation(
                FireSafeRepository.NAGPUR_DEFAULT_NAME,
                FireSafeRepository.NAGPUR_CENTER_LAT,
                FireSafeRepository.NAGPUR_CENTER_LNG
        );
    }

    @Test
    public void nagpurFloodShelters_areLoadedWithValidCoordinatesAndDistances() {
        FireSafeRepository repo = FireSafeRepository.getInstance();
        repo.forceSetFireState(false, 0, 0);
        repo.updateCurrentLocation(
                FireSafeRepository.NAGPUR_DEFAULT_NAME,
                FireSafeRepository.NAGPUR_CENTER_LAT,
                FireSafeRepository.NAGPUR_CENTER_LNG
        );

        List<SafeShelter> shelters = repo.getShelters();
        assertEquals(7, shelters.size());

        Set<String> names = new HashSet<>();
        double prevDist = -1.0;
        for (SafeShelter shelter : shelters) {
            names.add(shelter.getName());
            assertTrue("Latitude out of Nagpur bounds", shelter.getLatitude() >= 21.0 && shelter.getLatitude() <= 21.3);
            assertTrue("Longitude out of Nagpur bounds", shelter.getLongitude() >= 78.9 && shelter.getLongitude() <= 79.2);
            assertTrue("Shelter distance must be local to Nagpur", shelter.getDistanceKm() > 0 && shelter.getDistanceKm() < 15.0);
            assertTrue("Shelters must be sorted nearest first", shelter.getDistanceKm() >= prevDist);
            prevDist = shelter.getDistanceKm();
        }

        assertTrue(names.contains("Seminary Hills Ridge Flood Shelter"));
        assertTrue(names.contains("Sitabuldi Fort Ridge Assembly Hub"));
        assertTrue(names.contains("Mankapur Divisional Indoor Sports Complex"));
    }

    @Test
    public void nearbyNagpurGps_reordersNearestShelter() {
        FireSafeRepository repo = FireSafeRepository.getInstance();
        repo.forceSetFireState(false, 0, 0);
        // Ambazari / VNIT West Nagpur coordinates
        repo.updateCurrentLocation("Ambazari / Bajaj Nagar, Nagpur", 21.1235, 79.0510);

        SafeShelter nearest = repo.getNearestShelter();
        assertNotNull(nearest);
        assertEquals("VNIT Campus Upper Relief Center", nearest.getName());
    }

    @Test
    public void distantGps_keepsNagpurDistancesLocal() {
        FireSafeRepository repo = FireSafeRepository.getInstance();
        repo.forceSetFireState(false, 0, 0);
        repo.updateCurrentLocation("Ukiah, California", 39.1502, -123.2078);

        List<SafeShelter> shelters = repo.getShelters();
        assertEquals(7, shelters.size());
        for (SafeShelter shelter : shelters) {
            assertTrue("Remote user should still see local Nagpur distances", shelter.getDistanceKm() < 15.0);
        }
    }

    @Test
    public void activeFloodAtCentralNagpur_excludesNearbySheltersFromSafeZoneList() {
        FireSafeRepository repo = FireSafeRepository.getInstance();
        repo.updateCurrentLocation(
                FireSafeRepository.NAGPUR_DEFAULT_NAME,
                FireSafeRepository.NAGPUR_CENTER_LAT,
                FireSafeRepository.NAGPUR_CENTER_LNG
        );
        repo.forceSetFireState(true, 21.1483, 79.0850);

        List<SafeShelter> safeShelters = repo.getShelters();
        assertFalse(safeShelters.isEmpty());
        for (SafeShelter s : safeShelters) {
            assertNotEquals("Sitabuldi Fort Ridge Assembly Hub", s.getName());
        }
    }

    @Test
    public void droughtAwareness_includesAwarenessAndDonts() {
        FireSafeRepository repo = FireSafeRepository.getInstance();
        List<com.diplomates.firesafe.data.model.PrecautionItem> items = repo.getDroughtAwarenessItems();
        assertFalse(items.isEmpty());

        boolean hasAwareness = false;
        boolean hasDonts = false;
        for (com.diplomates.firesafe.data.model.PrecautionItem item : items) {
            if (item.getCategory() == com.diplomates.firesafe.data.model.PrecautionItem.Category.DROUGHT_AWARENESS) {
                hasAwareness = true;
            } else if (item.getCategory() == com.diplomates.firesafe.data.model.PrecautionItem.Category.DROUGHT_DONTS) {
                hasDonts = true;
                assertFalse("Drought don'ts should list actionable rules", item.getBulletPoints().isEmpty());
            }
        }
        assertTrue("Expected drought awareness guidance", hasAwareness);
        assertTrue("Expected drought what-not-to-do items", hasDonts);
    }
}
