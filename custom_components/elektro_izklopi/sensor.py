"""Sensor platform for Elektro Izklopi outages."""

from __future__ import annotations

import base64
import json
import logging
from datetime import date, datetime, time, timedelta
from email.message import EmailMessage
from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import PLATFORM_SCHEMA, SensorEntity
from homeassistant.const import CONF_NAME
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import CoordinatorEntity, DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CLIENT_ID,
    CONF_CLIENT_SECRET,
    CONF_DEFAULT_RECIPIENT,
    CONF_GMAIL,
    CONF_IME_TP,
    CONF_MANAGER,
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
    CONF_TRANSFORMERS,
    CONF_UPDATE_INTERVAL_MINUTES,
    DEFAULT_NAME,
    DEFAULT_NOTIFICATION_TIME,
    DEFAULT_REGION,
    DEFAULT_REGION_URL,
    DEFAULT_UPDATE_MINUTES,
    DOMAIN,
    REGION_MAP,
    SERVICE_SEND_GOOGLE_MAIL,
    SERVICE_SEND_MATCHING_ALERTS,
)

_LOGGER = logging.getLogger(__name__)

TRANSFORMER_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_NAME): cv.string,
        vol.Optional(CONF_SIFRA_TP): cv.string,
        vol.Optional(CONF_IME_TP): cv.string,
        vol.Optional(CONF_RECIPIENT): cv.string,
        vol.Optional(CONF_NOTIFY_ON_MATCH, default=True): cv.boolean,
        vol.Optional(CONF_NOTIFY_DAY_BEFORE, default=True): cv.boolean,
        vol.Optional(CONF_NOTIFY_SAME_DAY, default=True): cv.boolean,
        vol.Optional(CONF_NOTIFICATION_TIME, default=DEFAULT_NOTIFICATION_TIME): cv.string,
    }
)

GMAIL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_SENDER): cv.string,
        vol.Required(CONF_CLIENT_ID): cv.string,
        vol.Required(CONF_CLIENT_SECRET): cv.string,
        vol.Required(CONF_REFRESH_TOKEN): cv.string,
        vol.Optional(CONF_DEFAULT_RECIPIENT): cv.string,
    }
)

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_REGION, default=DEFAULT_REGION): vol.In(list(REGION_MAP)),
        vol.Optional(CONF_REGION_URL, default=DEFAULT_REGION_URL): cv.string,
        vol.Optional(CONF_UPDATE_INTERVAL_MINUTES, default=DEFAULT_UPDATE_MINUTES): vol.All(
            cv.positive_int, vol.Range(min=5)
        ),
        vol.Optional(CONF_TRANSFORMERS, default=[]): vol.All(cv.ensure_list, [TRANSFORMER_SCHEMA]),
        vol.Optional(CONF_GMAIL): GMAIL_SCHEMA,
    }
)


class ElektroIzklopiCoordinator(DataUpdateCoordinator[list[dict[str, Any]]]):
    """Fetch and normalize outage data."""

    def __init__(self, hass: HomeAssistant, region_url: str, update_minutes: int, region: str) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(minutes=update_minutes),
        )
        self._region_url = region_url
        self.region = region

    async def _async_update_data(self) -> list[dict[str, Any]]:
        session = async_get_clientsession(self.hass)
        try:
            response = await session.get(self._region_url, timeout=30)
            response.raise_for_status()
            raw_text = await response.text()
            payload = json.loads(raw_text.lstrip("\ufeff"))
        except Exception as err:
            raise UpdateFailed(f"Failed to fetch outage feed: {err}") from err

        items = payload.get("Izklopi", {}).get("Izklop", [])
        if not isinstance(items, list):
            raise UpdateFailed("Unexpected JSON shape: Izklopi.Izklop is not a list")

        normalized: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            normalized.append(
                {
                    "ImeTP": str(item.get("ImeTP", "")).strip(),
                    "SifraTP": str(item.get("SifraTP", "")).strip(),
                    "ImeIzvoda": str(item.get("ImeIzvoda", "")).strip(),
                    "Enota": str(item.get("Enota", "")).strip(),
                    "Opomba": str(item.get("Opomba", "")).strip(),
                    "DatumOd": str(item.get("DatumOd", "")).strip(),
                    "DatumOdInt": str(item.get("DatumOdInt", "")).strip(),
                    "DatumDo": str(item.get("DatumDo", "")).strip(),
                    "DatumDoInt": str(item.get("DatumDoInt", "")).strip(),
                    "UraOd": str(item.get("UraOd", "")).strip(),
                    "UraDo": str(item.get("UraDo", "")).strip(),
                    "RadioObjava": str(item.get("RadioObjava", "")).strip(),
                    "Preklican": bool(item.get("Preklican", False)),
                    "Lat": str(item.get("Lat", "")).strip(),
                    "Lng": str(item.get("Lng", "")).strip(),
                }
            )

        return normalized


class ElektroIzklopiManager:
    """Holds matching + mail logic for one platform instance."""

    def __init__(
        self,
        hass: HomeAssistant,
        coordinator: ElektroIzklopiCoordinator,
        name: str,
        transformers: list[dict[str, Any]],
        gmail_cfg: dict[str, Any] | None,
    ) -> None:
        self.hass = hass
        self.coordinator = coordinator
        self.name = name
        self.transformers = transformers
        self.gmail_cfg = gmail_cfg
        self._store: Store[dict[str, Any]] = Store(hass, 1, f"{DOMAIN}_{name}_alerts")
        self._sent_fingerprints: set[str] = set()
        self._unsubs: list[Any] = []

    async def async_initialize(self) -> None:
        saved = await self._store.async_load()
        sent = saved.get("sent", []) if isinstance(saved, dict) else []
        self._sent_fingerprints = {str(value) for value in sent}

    async def async_shutdown(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    def register_time_triggers(self) -> None:
        for hhmm in self._notification_times():
            parsed = _parse_hhmm(hhmm)
            if parsed is None:
                _LOGGER.warning("Invalid notification_time '%s' in %s; skipping", hhmm, self.name)
                continue

            async def _at_time(_now: datetime, selected_time: str = hhmm) -> None:
                _LOGGER.debug("Running scheduled alert check for %s at %s", self.name, selected_time)
                await self.coordinator.async_request_refresh()
                await self.async_send_matching_alerts(force=False)

            unsub = async_track_time_change(
                self.hass,
                _at_time,
                hour=parsed.hour,
                minute=parsed.minute,
                second=0,
            )
            self._unsubs.append(unsub)

    def _notification_times(self) -> set[str]:
        values: set[str] = set()
        for transformer in self.transformers:
            if not transformer.get(CONF_NOTIFY_ON_MATCH, True):
                continue
            if not (
                transformer.get(CONF_NOTIFY_DAY_BEFORE, True)
                or transformer.get(CONF_NOTIFY_SAME_DAY, True)
            ):
                continue
            values.add(str(transformer.get(CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME)))
        return values

    def matching_outages(self, transformer: dict[str, Any]) -> list[dict[str, Any]]:
        sifra = str(transformer.get(CONF_SIFRA_TP, "")).strip()
        ime = str(transformer.get(CONF_IME_TP, "")).strip().casefold()

        matches: list[dict[str, Any]] = []
        for item in self.coordinator.data or []:
            if sifra and item.get("SifraTP", "").strip() == sifra:
                matches.append(item)
                continue
            if ime and item.get("ImeTP", "").strip().casefold() == ime:
                matches.append(item)

        return matches

    async def async_send_google_mail(self, to_addr: str, subject: str, body: str) -> None:
        if not self.gmail_cfg:
            raise ValueError("gmail config is missing")

        sender = self.gmail_cfg[CONF_SENDER]
        access_token = await self._async_get_gmail_access_token()

        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to_addr
        msg["Subject"] = subject
        msg.set_content(body)

        raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("utf-8")
        session = async_get_clientsession(self.hass)
        response = await session.post(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"raw": raw},
            timeout=30,
        )
        if response.status >= 400:
            text = await response.text()
            raise RuntimeError(f"Gmail send failed ({response.status}): {text}")

    async def _async_get_gmail_access_token(self) -> str:
        assert self.gmail_cfg is not None

        session = async_get_clientsession(self.hass)
        response = await session.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": self.gmail_cfg[CONF_CLIENT_ID],
                "client_secret": self.gmail_cfg[CONF_CLIENT_SECRET],
                "refresh_token": self.gmail_cfg[CONF_REFRESH_TOKEN],
                "grant_type": "refresh_token",
            },
            timeout=30,
        )

        if response.status >= 400:
            text = await response.text()
            raise RuntimeError(f"OAuth token request failed ({response.status}): {text}")

        payload = await response.json()
        token = payload.get("access_token")
        if not token:
            raise RuntimeError("OAuth response did not contain access_token")

        return str(token)

    async def async_send_matching_alerts(self, force: bool = False) -> int:
        if not self.gmail_cfg:
            _LOGGER.debug("Skipping matching alerts: gmail config missing")
            return 0

        now_local = dt_util.as_local(dt_util.utcnow())
        sent_count = 0
        changed = False

        for transformer in self.transformers:
            if not transformer.get(CONF_NOTIFY_ON_MATCH, True):
                continue

            recipient = (
                transformer.get(CONF_RECIPIENT)
                or self.gmail_cfg.get(CONF_DEFAULT_RECIPIENT)
            )
            if not recipient:
                continue

            matches = self.matching_outages(transformer)
            if not matches:
                continue

            due_outages: list[tuple[dict[str, Any], str]] = []
            for outage in matches:
                if force:
                    due_outages.append((outage, "manual"))
                    continue

                slot = self._scheduled_slot_for(transformer, outage, now_local)
                if slot is None:
                    continue
                fingerprint = self._scheduled_fingerprint(transformer, outage, slot)
                if fingerprint in self._sent_fingerprints:
                    continue
                due_outages.append((outage, slot))
                self._sent_fingerprints.add(fingerprint)
                changed = True

            if not due_outages:
                continue

            subject = self._subject_for(transformer, len(due_outages))
            body = self._body_for(transformer, due_outages)
            await self.async_send_google_mail(recipient, subject, body)
            sent_count += 1

        if changed:
            await self._store.async_save({"sent": sorted(self._sent_fingerprints)[-5000:]})

        return sent_count

    def _subject_for(self, transformer: dict[str, Any], new_count: int) -> str:
        name = transformer.get(CONF_NAME) or transformer.get(CONF_SIFRA_TP) or transformer.get(CONF_IME_TP) or "Trafo"
        return f"[Elektro Izklopi] {name}: {new_count} outage reminder(s)"

    def _body_for(self, transformer: dict[str, Any], outages: list[tuple[dict[str, Any], str]]) -> str:
        lines = [
            "Detected outage entries for your configured transformer:",
            "",
            f"Name: {transformer.get(CONF_NAME, '')}",
            f"SifraTP: {transformer.get(CONF_SIFRA_TP, '')}",
            f"ImeTP: {transformer.get(CONF_IME_TP, '')}",
            "",
        ]

        for idx, (outage, slot) in enumerate(outages, start=1):
            lines.extend(
                [
                    f"{idx}. {outage.get('ImeTP', '')} ({outage.get('SifraTP', '')})",
                    f"   Reminder: {slot}",
                    f"   Izvod: {outage.get('ImeIzvoda', '')}",
                    f"   Date: {outage.get('DatumOd', '')} {outage.get('UraOd', '')} - {outage.get('DatumDo', '')} {outage.get('UraDo', '')}",
                    f"   Reason: {outage.get('Opomba', '')}",
                    f"   Cancelled: {outage.get('Preklican', False)}",
                    "",
                ]
            )

        return "\n".join(lines).strip()

    def _scheduled_fingerprint(self, transformer: dict[str, Any], outage: dict[str, Any], slot: str) -> str:
        return f"{slot}|{self._base_fingerprint(transformer, outage)}"

    def _base_fingerprint(self, transformer: dict[str, Any], outage: dict[str, Any]) -> str:
        return "|".join(
            [
                str(transformer.get(CONF_SIFRA_TP, "")).strip(),
                str(transformer.get(CONF_IME_TP, "")).strip(),
                str(outage.get("SifraTP", "")).strip(),
                str(outage.get("ImeIzvoda", "")).strip(),
                str(outage.get("DatumOdInt", "")).strip(),
                str(outage.get("DatumDoInt", "")).strip(),
                str(outage.get("UraOd", "")).strip(),
                str(outage.get("UraDo", "")).strip(),
                str(outage.get("Preklican", False)),
            ]
        )

    def _scheduled_slot_for(
        self,
        transformer: dict[str, Any],
        outage: dict[str, Any],
        now_local: datetime,
    ) -> str | None:
        outage_start = _parse_outage_date(outage)
        if outage_start is None:
            return None

        notification_time = _parse_hhmm(
            str(transformer.get(CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME))
        )
        if notification_time is None:
            return None

        if now_local.time() < notification_time:
            return None

        today = now_local.date()
        if (
            transformer.get(CONF_NOTIFY_DAY_BEFORE, True)
            and today == outage_start - timedelta(days=1)
        ):
            return "day_before"
        if transformer.get(CONF_NOTIFY_SAME_DAY, True) and today == outage_start:
            return "same_day"
        return None


class ElektroTransformerSensor(CoordinatorEntity[ElektroIzklopiCoordinator], SensorEntity):
    """Sensor entity for one configured transformer."""

    _attr_should_poll = False

    def __init__(
        self,
        coordinator: ElektroIzklopiCoordinator,
        manager: ElektroIzklopiManager,
        transformer: dict[str, Any],
        index: int,
    ) -> None:
        super().__init__(coordinator)
        self._manager = manager
        self._transformer = transformer

        title = (
            transformer.get(CONF_NAME)
            or transformer.get(CONF_SIFRA_TP)
            or transformer.get(CONF_IME_TP)
            or f"trafo_{index}"
        )

        self._attr_name = f"{manager.name} {title} outages"
        self._attr_unique_id = f"{DOMAIN}_{manager.name}_{index}_{title}"
        self._attr_icon = "mdi:transmission-tower"

    @property
    def native_value(self) -> int:
        return len(self._manager.matching_outages(self._transformer))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        matches = self._manager.matching_outages(self._transformer)
        return {
            "region": self.coordinator.region,
            "configured_transformer": {
                "name": self._transformer.get(CONF_NAME),
                "sifra_tp": self._transformer.get(CONF_SIFRA_TP),
                "ime_tp": self._transformer.get(CONF_IME_TP),
                "notify_on_match": self._transformer.get(CONF_NOTIFY_ON_MATCH, True),
                "notify_day_before": self._transformer.get(CONF_NOTIFY_DAY_BEFORE, True),
                "notify_same_day": self._transformer.get(CONF_NOTIFY_SAME_DAY, True),
                "notification_time": self._transformer.get(
                    CONF_NOTIFICATION_TIME, DEFAULT_NOTIFICATION_TIME
                ),
            },
            "matching_count": len(matches),
            "matching_outages": matches,
        }


async def async_setup_platform(
    hass: HomeAssistant,
    config: dict[str, Any],
    async_add_entities: AddEntitiesCallback,
    discovery_info: dict[str, Any] | None = None,
) -> None:
    """Set up platform from YAML."""
    await _async_setup_instance(hass, config, async_add_entities)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up platform from a config entry."""
    merged: dict[str, Any] = dict(entry.data)
    merged.update(entry.options)

    config: dict[str, Any] = {
        CONF_NAME: entry.title or merged.get(CONF_NAME, DEFAULT_NAME),
        CONF_REGION: merged.get(CONF_REGION, DEFAULT_REGION),
        CONF_REGION_URL: merged.get(CONF_REGION_URL, DEFAULT_REGION_URL),
        CONF_UPDATE_INTERVAL_MINUTES: merged.get(
            CONF_UPDATE_INTERVAL_MINUTES, DEFAULT_UPDATE_MINUTES
        ),
        CONF_TRANSFORMERS: merged.get(CONF_TRANSFORMERS, []),
        CONF_GMAIL: merged.get(CONF_GMAIL),
    }
    await _async_setup_instance(hass, config, async_add_entities, entry_id=entry.entry_id)


async def _async_setup_instance(
    hass: HomeAssistant,
    config: dict[str, Any],
    async_add_entities: AddEntitiesCallback,
    entry_id: str | None = None,
) -> None:
    name = config[CONF_NAME]
    configured_region = config[CONF_REGION]
    configured_region_url = config[CONF_REGION_URL]
    region_url = _resolve_region_url(configured_region, configured_region_url)

    coordinator = ElektroIzklopiCoordinator(
        hass,
        region_url,
        config[CONF_UPDATE_INTERVAL_MINUTES],
        configured_region,
    )

    manager = ElektroIzklopiManager(
        hass,
        coordinator,
        name,
        config[CONF_TRANSFORMERS],
        config.get(CONF_GMAIL),
    )
    await manager.async_initialize()

    await coordinator.async_refresh()
    if not coordinator.last_update_success:
        raise UpdateFailed("Initial outage fetch failed")

    transformers = config[CONF_TRANSFORMERS]
    entities = [
        ElektroTransformerSensor(coordinator, manager, transformer, idx)
        for idx, transformer in enumerate(transformers, start=1)
    ]
    async_add_entities(entities)

    domain_data = hass.data.setdefault(DOMAIN, {})
    managers: dict[str, ElektroIzklopiManager] = domain_data.setdefault("managers", {})
    manager_key = entry_id or name
    managers[manager_key] = manager
    _ensure_services_registered(hass)
    manager.register_time_triggers()

    @callback
    def _schedule_auto_alerts() -> None:
        hass.async_create_task(manager.async_send_matching_alerts(force=False))

    coordinator.async_add_listener(_schedule_auto_alerts)

    await manager.async_send_matching_alerts(force=False)


def _resolve_region_url(region: str, region_url: str) -> str:
    if region_url != DEFAULT_REGION_URL or region == DEFAULT_REGION:
        return region_url
    return f"https://emspletnestoritve.azurewebsites.net/Izklopi/{REGION_MAP[region]}"


def _parse_hhmm(value: str) -> time | None:
    text = str(value).strip()
    parts = text.split(":")
    if len(parts) != 2:
        return None
    if not parts[0].isdigit() or not parts[1].isdigit():
        return None
    hour = int(parts[0])
    minute = int(parts[1])
    if hour < 0 or hour > 23 or minute < 0 or minute > 59:
        return None
    return time(hour=hour, minute=minute)


def _parse_outage_date(outage: dict[str, Any]) -> date | None:
    raw_int = str(outage.get("DatumOdInt", "")).strip()
    if raw_int and len(raw_int) == 8 and raw_int.isdigit():
        try:
            return datetime.strptime(raw_int, "%Y%m%d").date()
        except ValueError:
            pass

    raw = str(outage.get("DatumOd", "")).strip()
    if not raw:
        return None
    try:
        return datetime.strptime(raw, "%d.%m.%Y").date()
    except ValueError:
        return None


def _ensure_services_registered(hass: HomeAssistant) -> None:
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("services_registered"):
        return

    async def _service_send_google_mail(call: ServiceCall) -> None:
        managers: dict[str, ElektroIzklopiManager] = hass.data.setdefault(DOMAIN, {}).setdefault("managers", {})
        selected = _pick_manager(managers, call.data.get(CONF_MANAGER))
        await selected.async_send_google_mail(
            call.data["to"],
            call.data["subject"],
            call.data["body"],
        )

    async def _service_send_matching_alerts(call: ServiceCall) -> None:
        force = bool(call.data.get("force", False))
        manager_name = call.data.get(CONF_MANAGER)
        managers: dict[str, ElektroIzklopiManager] = hass.data.setdefault(DOMAIN, {}).setdefault("managers", {})
        selected_managers = (
            [_pick_manager(managers, manager_name)]
            if manager_name
            else list(managers.values())
        )

        total = 0
        for selected in selected_managers:
            total += await selected.async_send_matching_alerts(force=force)
        _LOGGER.info("Sent %s matching alert emails", total)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_GOOGLE_MAIL,
        _service_send_google_mail,
        schema=vol.Schema(
            {
                vol.Optional(CONF_MANAGER): cv.string,
                vol.Required("to"): cv.string,
                vol.Required("subject"): cv.string,
                vol.Required("body"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_MATCHING_ALERTS,
        _service_send_matching_alerts,
        schema=vol.Schema(
            {
                vol.Optional(CONF_MANAGER): cv.string,
                vol.Optional("force", default=False): cv.boolean,
            }
        ),
    )
    domain_data["services_registered"] = True


def _pick_manager(
    managers: dict[str, ElektroIzklopiManager], manager_name: str | None
) -> ElektroIzklopiManager:
    if manager_name:
        if manager_name not in managers:
            for manager in managers.values():
                if manager.name == manager_name:
                    return manager
            raise ValueError(
                f"Unknown manager '{manager_name}'. Known managers: {', '.join(sorted(managers))}"
            )
        return managers[manager_name]

    if not managers:
        raise ValueError("No Elektro Izklopi manager configured")

    first_key = next(iter(managers))
    return managers[first_key]
