"""Config flow for Elektro Izklopi."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME

from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_DEFAULT_RECIPIENT,
    CONF_GMAIL,
    CONF_IME_TP,
    CONF_NOTIFICATION_TIME,
    CONF_NOTIFY_DAY_BEFORE,
    CONF_NOTIFY_ON_MATCH,
    CONF_NOTIFY_SAME_DAY,
    CONF_RECIPIENT,
    CONF_REFRESH_TOKEN,
    CONF_REGION,
    CONF_REGION_URL,
    CONF_SENDER,
    CONF_SIFRA_TP,
    CONF_TRANSFORMER_NAME,
    CONF_TRANSFORMERS,
    CONF_UPDATE_INTERVAL_MINUTES,
    DEFAULT_NAME,
    DEFAULT_NOTIFICATION_TIME,
    DEFAULT_REGION,
    DEFAULT_REGION_URL,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    REGION_MAP,
)


def _validate_hhmm(value: str) -> str:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) != 2:
        raise vol.Invalid("Use HH:MM format")
    if not parts[0].isdigit() or not parts[1].isdigit():
        raise vol.Invalid("Use HH:MM format")
    hour = int(parts[0])
    minute = int(parts[1])
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        raise vol.Invalid("Time out of range")
    return f"{hour:02d}:{minute:02d}"


def _form_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_NAME, default=defaults.get(CONF_NAME, DEFAULT_NAME)): str,
            vol.Required(CONF_REGION, default=defaults.get(CONF_REGION, DEFAULT_REGION)): vol.In(
                list(REGION_MAP)
            ),
            vol.Optional(
                CONF_REGION_URL, default=defaults.get(CONF_REGION_URL, DEFAULT_REGION_URL)
            ): str,
            vol.Required(
                CONF_UPDATE_INTERVAL_MINUTES,
                default=defaults.get(CONF_UPDATE_INTERVAL_MINUTES, DEFAULT_UPDATE_MINUTES),
            ): int,
            vol.Optional(
                CONF_TRANSFORMER_NAME, default=defaults.get(CONF_TRANSFORMER_NAME, "Home Trafo")
            ): str,
            vol.Optional(CONF_SIFRA_TP, default=defaults.get(CONF_SIFRA_TP, "")): str,
            vol.Optional(CONF_IME_TP, default=defaults.get(CONF_IME_TP, "")): str,
            vol.Optional(CONF_RECIPIENT, default=defaults.get(CONF_RECIPIENT, "")): str,
            vol.Required(
                CONF_NOTIFY_ON_MATCH,
                default=defaults.get(CONF_NOTIFY_ON_MATCH, True),
            ): bool,
            vol.Required(
                CONF_NOTIFY_DAY_BEFORE,
                default=defaults.get(CONF_NOTIFY_DAY_BEFORE, True),
            ): bool,
            vol.Required(
                CONF_NOTIFY_SAME_DAY,
                default=defaults.get(CONF_NOTIFY_SAME_DAY, True),
            ): bool,
            vol.Required(
                CONF_NOTIFICATION_TIME,
                default=defaults.get(CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME),
            ): str,
            vol.Optional(CONF_SENDER, default=defaults.get(CONF_SENDER, "")): str,
            vol.Optional(CONF_CLIENT_ID, default=defaults.get(CONF_CLIENT_ID, "")): str,
            vol.Optional(CONF_CLIENT_SECRET, default=defaults.get(CONF_CLIENT_SECRET, "")): str,
            vol.Optional(CONF_REFRESH_TOKEN, default=defaults.get(CONF_REFRESH_TOKEN, "")): str,
            vol.Optional(
                CONF_DEFAULT_RECIPIENT, default=defaults.get(CONF_DEFAULT_RECIPIENT, "")
            ): str,
        }
    )


def _flatten_defaults(config: dict[str, Any]) -> dict[str, Any]:
    defaults: dict[str, Any] = {
        CONF_NAME: config.get(CONF_NAME, DEFAULT_NAME),
        CONF_REGION: config.get(CONF_REGION, DEFAULT_REGION),
        CONF_REGION_URL: config.get(CONF_REGION_URL, DEFAULT_REGION_URL),
        CONF_UPDATE_INTERVAL_MINUTES: config.get(
            CONF_UPDATE_INTERVAL_MINUTES, DEFAULT_UPDATE_MINUTES
        ),
    }

    transformers = config.get(CONF_TRANSFORMERS, [])
    if transformers:
        first = transformers[0]
        defaults[CONF_TRANSFORMER_NAME] = first.get(CONF_NAME, "Home Trafo")
        defaults[CONF_SIFRA_TP] = first.get(CONF_SIFRA_TP, "")
        defaults[CONF_IME_TP] = first.get(CONF_IME_TP, "")
        defaults[CONF_RECIPIENT] = first.get(CONF_RECIPIENT, "")
        defaults[CONF_NOTIFY_ON_MATCH] = first.get(CONF_NOTIFY_ON_MATCH, True)
        defaults[CONF_NOTIFY_DAY_BEFORE] = first.get(CONF_NOTIFY_DAY_BEFORE, True)
        defaults[CONF_NOTIFY_SAME_DAY] = first.get(CONF_NOTIFY_SAME_DAY, True)
        defaults[CONF_NOTIFICATION_TIME] = first.get(
            CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME
        )

    gmail = config.get(CONF_GMAIL) or {}
    defaults[CONF_SENDER] = gmail.get(CONF_SENDER, "")
    defaults[CONF_CLIENT_ID] = gmail.get(CONF_CLIENT_ID, "")
    defaults[CONF_CLIENT_SECRET] = gmail.get(CONF_CLIENT_SECRET, "")
    defaults[CONF_REFRESH_TOKEN] = gmail.get(CONF_REFRESH_TOKEN, "")
    defaults[CONF_DEFAULT_RECIPIENT] = gmail.get(CONF_DEFAULT_RECIPIENT, "")
    return defaults


def _build_entry_payload(user_input: dict[str, Any]) -> tuple[dict[str, Any], dict[str, str]]:
    errors: dict[str, str] = {}

    sifra = str(user_input.get(CONF_SIFRA_TP, "")).strip()
    ime = str(user_input.get(CONF_IME_TP, "")).strip()
    if not sifra and not ime:
        errors["base"] = "transformer_required"

    transformers = [
        {
            CONF_NAME: str(user_input.get(CONF_TRANSFORMER_NAME, "Home Trafo")).strip()
            or "Home Trafo",
            CONF_SIFRA_TP: sifra,
            CONF_IME_TP: ime,
            CONF_RECIPIENT: str(user_input.get(CONF_RECIPIENT, "")).strip(),
            CONF_NOTIFY_ON_MATCH: bool(user_input.get(CONF_NOTIFY_ON_MATCH, True)),
            CONF_NOTIFY_DAY_BEFORE: bool(user_input.get(CONF_NOTIFY_DAY_BEFORE, True)),
            CONF_NOTIFY_SAME_DAY: bool(user_input.get(CONF_NOTIFY_SAME_DAY, True)),
            CONF_NOTIFICATION_TIME: str(
                user_input.get(CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME)
            ).strip(),
        }
    ]

    try:
        transformers[0][CONF_NOTIFICATION_TIME] = _validate_hhmm(
            transformers[0][CONF_NOTIFICATION_TIME]
        )
    except vol.Invalid:
        errors["base"] = "invalid_notification_time"

    update_interval = int(user_input[CONF_UPDATE_INTERVAL_MINUTES])
    if update_interval < 5:
        errors["base"] = "invalid_update_interval"

    if (
        not transformers[0][CONF_NOTIFY_DAY_BEFORE]
        and not transformers[0][CONF_NOTIFY_SAME_DAY]
        and transformers[0][CONF_NOTIFY_ON_MATCH]
    ):
        errors["base"] = "schedule_required"

    gmail_fields = [CONF_SENDER, CONF_CLIENT_ID, CONF_CLIENT_SECRET, CONF_REFRESH_TOKEN]
    gmail_raw = {key: str(user_input.get(key, "")).strip() for key in gmail_fields}
    any_gmail = any(gmail_raw.values())
    all_gmail = all(gmail_raw.values())

    gmail_cfg: dict[str, Any] | None = None
    if any_gmail and not all_gmail:
        errors["base"] = "gmail_fields_incomplete"
    elif all_gmail:
        gmail_cfg = {
            **gmail_raw,
            CONF_DEFAULT_RECIPIENT: str(user_input.get(CONF_DEFAULT_RECIPIENT, "")).strip(),
        }

    payload = {
        CONF_REGION: user_input[CONF_REGION],
        CONF_REGION_URL: str(user_input.get(CONF_REGION_URL, DEFAULT_REGION_URL)).strip()
        or DEFAULT_REGION_URL,
        CONF_UPDATE_INTERVAL_MINUTES: update_interval,
        CONF_TRANSFORMERS: transformers,
    }
    if gmail_cfg:
        payload[CONF_GMAIL] = gmail_cfg

    return payload, errors


class ElektroIzklopiConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Elektro Izklopi."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        defaults = _flatten_defaults({})

        if user_input is not None:
            payload, errors = _build_entry_payload(user_input)
            if not errors:
                title = str(user_input[CONF_NAME]).strip() or DEFAULT_NAME
                await self.async_set_unique_id(title)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=title, data=payload)
            defaults = user_input

        return self.async_show_form(
            step_id="user",
            data_schema=_form_schema(defaults),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry: config_entries.ConfigEntry):
        return ElektroIzklopiOptionsFlow(config_entry)


class ElektroIzklopiOptionsFlow(config_entries.OptionsFlow):
    """Handle options flow."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        self._config_entry = config_entry

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        merged = dict(self._config_entry.data)
        merged.update(self._config_entry.options)
        defaults = _flatten_defaults(merged)
        defaults[CONF_NAME] = self._config_entry.title

        if user_input is not None:
            payload, errors = _build_entry_payload(user_input)
            if not errors:
                new_title = str(user_input.get(CONF_NAME, self._config_entry.title)).strip()
                if new_title and new_title != self._config_entry.title:
                    self.hass.config_entries.async_update_entry(
                        self._config_entry, title=new_title
                    )
                return self.async_create_entry(title="", data=payload)
            defaults = user_input

        return self.async_show_form(
            step_id="init",
            data_schema=_form_schema(defaults),
            errors=errors,
        )
