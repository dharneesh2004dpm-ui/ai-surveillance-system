import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import IncidentModal from "../components/IncidentModal";
import SettingsPage from "../pages/SettingsPage";
import api from "../services/api";

vi.mock("../services/api", () => ({
  default: {
    get: vi.fn(),
    patch: vi.fn(),
    post: vi.fn(),
  },
  API_BASE_URL: "http://127.0.0.1:8000",
  ENGINE_STREAM_URL: "http://127.0.0.1:8081",
}));

describe("Phase 5 Dashboard Components", () => {
  it("renders IncidentModal and marks incident as False Alarm", async () => {
    const incident = {
      id: "inc-1",
      threat_type: "Restricted Zone Loitering Candidate",
      camera_name: "Primary Webcam",
      timestamp: "2026-12-15T12:00:00Z",
      risk_score: 45,
      risk_level: "Medium",
      verification_status: "Pending",
      confidence: 0.85,
      description: "Test loitering",
      contributing_signals: [{ name: "zone_entry", weight: 25, detail: "Entered" }],
    };
    const onUpdated = vi.fn();
    api.patch.mockResolvedValueOnce({ data: { ...incident, verification_status: "False Alarm" } });

    render(<IncidentModal incident={incident} onClose={() => {}} onUpdated={onUpdated} />);
    expect(screen.getByText("Restricted Zone Loitering Candidate")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Mark False Alarm"));
    await waitFor(() => {
      expect(api.patch).toHaveBeenCalledWith("/api/alerts/inc-1/", { verification_status: "False Alarm" });
      expect(onUpdated).toHaveBeenCalled();
    });
  });

  it("loads SettingsPage and saves armed status", async () => {
    api.get.mockResolvedValueOnce({
      data: {
        armed_status: "Armed",
        night_schedule_enabled: false,
        schedule_start: "23:00:00",
        schedule_end: "05:00:00",
        siren_enabled: true,
        telegram_enabled: true,
        risk_threshold: 40,
        notification_cooldown: 30,
        evidence_retention_days: 7,
      },
    });
    api.patch.mockResolvedValueOnce({ data: { armed_status: "Disarmed", night_schedule_enabled: false } });

    render(<SettingsPage />);
    await waitFor(() => expect(screen.getByText("System Settings & Arming")).toBeInTheDocument());

    fireEvent.click(screen.getByText("Save Settings"));
    await waitFor(() => expect(screen.getByText("Settings saved.")).toBeInTheDocument());
  });
});
