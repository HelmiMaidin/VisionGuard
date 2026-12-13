"""Shared severity configuration for saved behaviour events and their alerts."""

# Use High, Medium, or Low. Edit here, then restart Flask manually.
# There is no AI risk-scoring model.
EVENT_SEVERITY = {
    'Intrusion': 'High',
    'Loitering': 'Medium',
    'Unusual Movement': 'Medium',
}

# Fixed window from FIRST trigger; later behaviours do not extend it forever.
INCIDENT_WINDOW_SECONDS = 10.0
# Replace one primary JPEG only for a meaningful subject-sharpness improvement.
INCIDENT_EVIDENCE_IMPROVEMENT = 1.25
INCIDENT_EVIDENCE_MIN_GAIN = 5.0
