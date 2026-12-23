"""Constants for the wire-pod integration."""

DOMAIN = "wallyos"
DEFAULT_PORT = 8080

CONF_KEY = "key"

SERVICE_ANNOUNCE = "announce"
ATTR_URGENT = "urgent"

EVENT_BUTTON = "wallyos_button_pressed"

# entity domains the back button may run
ACTION_DOMAINS = ("script", "scene", "switch")
