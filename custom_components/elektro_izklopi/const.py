"""Constants for Elektro Izklopi integration."""

DOMAIN = "elektro_izklopi"

DEFAULT_NAME = "Elektro Izklopi"
DEFAULT_REGION = "Mariborokolica"
DEFAULT_REGION_URL = "https://emspletnestoritve.azurewebsites.net/Izklopi/Mariborokolica.json"
DEFAULT_UPDATE_MINUTES = 360
DEFAULT_NOTIFICATION_TIME = "18:00"

SERVICE_SEND_GOOGLE_MAIL = "send_google_mail"
SERVICE_SEND_MATCHING_ALERTS = "send_matching_alerts"

CONF_MANAGER = "manager"
CONF_REGION_URL = "region_url"
CONF_REGION = "region"
CONF_UPDATE_INTERVAL_MINUTES = "update_interval_minutes"
CONF_TRANSFORMERS = "transformers"
CONF_SIFRA_TP = "sifra_tp"
CONF_IME_TP = "ime_tp"
CONF_RECIPIENT = "recipient"
CONF_NOTIFY_ON_MATCH = "notify_on_match"
CONF_NOTIFY_DAY_BEFORE = "notify_day_before"
CONF_NOTIFY_SAME_DAY = "notify_same_day"
CONF_NOTIFICATION_TIME = "notification_time"
CONF_GMAIL = "gmail"
CONF_SENDER = "sender"
CONF_DEFAULT_RECIPIENT = "default_recipient"
CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"
CONF_REFRESH_TOKEN = "refresh_token"

CONF_TRANSFORMER_NAME = "transformer_name"

REGION_MAP: dict[str, str] = {
    "Maribormesto": "Maribormesto.json",
    "Mariborokolica": "Mariborokolica.json",
    "SlovenskaBistrica": "SlovenskaBistrica.json",
    "Ptuj": "Ptuj.json",
    "GornjaRadgona": "GornjaRadgona.json",
    "MurskaSobota": "MurskaSobota.json",
}
