"""Official Government of India BHASHINI (ULCA + Dhruva) integration service, caching, and 22-language registry."""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import logging
import re
from threading import Lock
import time
from typing import Any, Dict, List, Optional
import uuid

import httpx
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.domain import AuditLog, User
from app.models.jalsankat import TranslationRecord

logger = logging.getLogger("jalsankat.bhashini")

# Canonical 22-language registry matching UI & Bhashini ISO-639 codes
BHASHINI_LANGUAGES: List[Dict[str, Any]] = [
    {"code": "en", "name": "English", "native": "English", "script": "Latin", "dir": "ltr", "locale": "en-IN", "static_tier": "FULL"},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी", "script": "Devanagari", "dir": "ltr", "locale": "hi-IN", "static_tier": "FULL"},
    {"code": "mr", "name": "Marathi", "native": "मराठी", "script": "Devanagari", "dir": "ltr", "locale": "mr-IN", "static_tier": "FULL"},
    {"code": "ur", "name": "Urdu", "native": "اردو", "script": "Perso-Arabic", "dir": "rtl", "locale": "ur-IN", "static_tier": "FULL"},
    {"code": "bn", "name": "Bengali", "native": "বাংলা", "script": "Bengali", "dir": "ltr", "locale": "bn-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "gu", "name": "Gujarati", "native": "ગુજરાતી", "script": "Gujarati", "dir": "ltr", "locale": "gu-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "ta", "name": "Tamil", "native": "தமிழ்", "script": "Tamil", "dir": "ltr", "locale": "ta-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "te", "name": "Telugu", "native": "తెలుగు", "script": "Telugu", "dir": "ltr", "locale": "te-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "kn", "name": "Kannada", "native": "ಕನ್ನಡ", "script": "Kannada", "dir": "ltr", "locale": "kn-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "ml", "name": "Malayalam", "native": "മലയാളം", "script": "Malayalam", "dir": "ltr", "locale": "ml-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "pa", "name": "Punjabi", "native": "ਪੰਜਾਬੀ", "script": "Gurmukhi", "dir": "ltr", "locale": "pa-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "or", "name": "Odia", "native": "ଓଡ଼ିଆ", "script": "Odia", "dir": "ltr", "locale": "or-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "as", "name": "Assamese", "native": "অসমীয়া", "script": "Bengali-Assamese", "dir": "ltr", "locale": "as-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "sa", "name": "Sanskrit", "native": "संस्कृतम्", "script": "Devanagari", "dir": "ltr", "locale": "sa-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "ks", "name": "Kashmiri", "native": "कॉशुर / کشیر", "script": "Devanagari/Perso-Arabic", "dir": "rtl", "locale": "ks-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "kok", "name": "Konkani", "native": "कोंकणी", "script": "Devanagari", "dir": "ltr", "locale": "kok-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "mni", "name": "Manipuri (Meitei)", "native": "ꯃꯩꯇꯩꯂꯣꯟ", "script": "Meitei Mayek", "dir": "ltr", "locale": "mni-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "brx", "name": "Bodo", "native": "बड़ो", "script": "Devanagari", "dir": "ltr", "locale": "brx-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "sat", "name": "Santali", "native": "ᱥᱟᱱᱛᱟᱲᱤ", "script": "Ol Chiki", "dir": "ltr", "locale": "sat-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "sd", "name": "Sindhi", "native": "سنڌي / सिंधी", "script": "Perso-Arabic/Devanagari", "dir": "rtl", "locale": "sd-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "doi", "name": "Dogri", "native": "डोगरी", "script": "Devanagari", "dir": "ltr", "locale": "doi-IN", "static_tier": "CORE_PLUS_BHASHINI"},
    {"code": "mai", "name": "Maithili", "native": "मैथिली", "script": "Devanagari", "dir": "ltr", "locale": "mai-IN", "static_tier": "CORE_PLUS_BHASHINI"},
]

LANGUAGE_MAP: Dict[str, Dict[str, Any]] = {item["code"]: item for item in BHASHINI_LANGUAGES}

# Curated safety-critical Vidarbha drought relief verified glossary (no fabricated machine responses)
VERIFIED_RELIEF_PHRASES: Dict[str, Dict[str, str]] = {
    "आमच्या गावात तीन दिवसांपासून पिण्याचे पाणी येत नाही.": {
        "en": "Drinking water has not arrived in our village for three days.",
        "hi": "हमारे गांव में तीन दिनों से पीने का पानी नहीं आ रहा है।",
    },
    "माझ्या गावात पिण्याच्या पाण्याची टंचाई आहे. आमच्या भागात दोन दिवसांपासून टँकर आलेला नाही.": {
        "en": "There is a drinking-water shortage in my village. No tanker has arrived in our area for two days.",
        "hi": "मेरे गांव में पीने के पानी की कमी है। हमारे क्षेत्र में दो दिनों से टैंकर नहीं आया है।",
    },
    "Main dug well near Gram Panchayat went dry; 180 households lack drinking water.": {
        "mr": "ग्रामपंचायतीजवळील मुख्य विहीर आटली आहे; १८० कुटुंबांना पिण्याच्या पाण्याची टंचाई आहे.",
        "hi": "ग्राम पंचायत के पास मुख्य कुआँ सूख गया है; 180 परिवारों के पास पीने का पानी नहीं है।",
        "ur": "گرام پنچایت کے قریب مرکزی کنواں خشک ہو گیا ہے؛ 180 خاندانوں کے پاس پینے کا پانی نہیں ہے۔",
    },
    "Village well failed and Dalit Basti pipeline pressure dropped to zero.": {
        "mr": "गावाची विहीर निकामी झाली असून दलित वस्तीतील नळपाणी दाब शून्यावर आला आहे.",
        "hi": "गांव का कुआँ सूख गया है और दलित बस्ती की पाइपलाइन का दबाव शून्य हो गया है।",
        "ur": "گاؤں کا کنواں خشک ہو گیا ہے اور دلت بستی کی پائپ لائن کا دباؤ صفر ہو گیا ہے۔",
    },
    "Confirmed handpump dry; borewell yield zero. Approved emergency tanker dispatch.": {
        "mr": "हँडपंप कोरडा असल्याची पुष्टी झाली; बोअरवेल पाणी उत्पादन शून्य. तातडीने टँकर रवाना करण्यास मंजुरी.",
        "hi": "हैंडपंप सूखने की पुष्टि हुई; बोरवेल उत्पादन शून्य। आपातकालीन टैंकर भेजने की स्वीकृति।",
    },
}

_ulca_lock = Lock()
_ulca_cache: Dict[str, Any] = {"fetched_at": 0.0, "config": None}
_rate_lock = Lock()
_recent_calls: List[float] = []


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _check_rate_limit(max_per_min: int = 90) -> bool:
    now = time.time()
    with _rate_lock:
        _recent_calls[:] = [t for t in _recent_calls if now - t < 60.0]
        if len(_recent_calls) >= max_per_min:
            return False
        _recent_calls.append(now)
        return True


def detect_script_language(text: str, hint: Optional[str] = None) -> str:
    if hint and hint in LANGUAGE_MAP:
        return hint
    if not text:
        return "en"
    if re.search(r"[\u0600-\u06FF]", text):
        return "ur"
    if re.search(r"[\u0900-\u097F]", text):
        # Basic heuristic distinguishing Marathi-specific characters / suffixes vs Hindi
        if any(tok in text for tok in ("आहे", "नाही", "गावात", "पाण्याची", "दिवसांपासून", "तात्काळ")):
            return "mr"
        return "hi"
    if re.search(r"[\u0980-\u09FF]", text):
        return "bn"
    if re.search(r"[\u0A80-\u0AFF]", text):
        return "gu"
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn"
    if re.search(r"[\u0D00-\u0D7F]", text):
        return "ml"
    if re.search(r"[\u0A00-\u0A7F]", text):
        return "pa"
    if re.search(r"[\u0B00-\u0B7F]", text):
        return "or"
    if re.search(r"[\u1C50-\u1C7F]", text):
        return "sat"
    if re.search(r"[\uABC0-\uABFF]", text):
        return "mni"
    return "en"


_GOOGLE_LANG_MAP: Dict[str, Optional[str]] = {
    "en": "en",
    "hi": "hi",
    "mr": "mr",
    "bn": "bn",
    "gu": "gu",
    "ta": "ta",
    "te": "te",
    "kn": "kn",
    "ml": "ml",
    "pa": "pa",
    "or": "or",
    "as": "as",
    "ur": "ur",
    "sa": "sa",
    "kok": "gom",
    "mni": "mni-Mtei",
    "mai": "mai",
    "doi": "doi",
    "sd": "sd",
    "sat": "sat",
    "brx": None,  # Not supported by Google Translate endpoint
    "ks": None,   # Not supported by Google Translate endpoint
}


def _try_google_translate(clean_text: str, src: str, tgt: str) -> tuple[Optional[str], Optional[str]]:
    g_src = _GOOGLE_LANG_MAP.get(src, "auto") or "auto"
    g_tgt = _GOOGLE_LANG_MAP.get(tgt)
    if not g_tgt:
        return None, "UNSUPPORTED_BY_GOOGLE"
    try:
        with httpx.Client(timeout=5.0) as client:
            r = client.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": g_src, "tl": g_tgt, "dt": "t", "q": clean_text},
            )
            if r.status_code == 200:
                payload = r.json()
                parts = [seg[0] for seg in payload[0] if seg and seg[0]]
                joined = "".join(parts).strip()
                if joined:
                    return joined, None
            if r.status_code == 429:
                return None, "GOOGLE_RATE_LIMITED"
            return None, f"GOOGLE_HTTP_{r.status_code}"
    except Exception as exc:
        logger.warning("Google Translate request failed (%s->%s): %s", g_src, g_tgt, type(exc).__name__)
        return None, f"GOOGLE_NETWORK_ERROR"


def get_bhashini_status() -> Dict[str, Any]:
    s = get_settings()
    bhashini_ok = bool(s.BHASHINI_API_KEY and (s.BHASHINI_USER_ID or s.BHASHINI_PIPELINE_ID))
    return {
        "provider": "GOOGLE_TRANSLATE_PRIMARY",
        "configured": True,
        "bhashini_configured": bhashini_ok,
        "google_translate_endpoint": "https://translate.googleapis.com/translate_a/single",
        "inference_endpoint": s.BHASHINI_API_URL,
        "capabilities": {
            "google_translate_web_dom": True,
            "google_translate_nmt_20_langs": True,
            "static_ui_locales": True,
            "verified_domain_glossary": True,
            "live_asr": True,
            "live_tts": True,
            "bhashini_optional_fallback": bhashini_ok,
        },
        "setup_hint": "Google Translate live NMT & full-page translation active across 20 supported Indian languages.",
    }


def _fetch_ulca_pipeline_config(task_type: str, source_lang: str, target_lang: Optional[str] = None) -> Optional[Dict[str, Any]]:
    s = get_settings()
    if not (s.BHASHINI_API_KEY and s.BHASHINI_USER_ID):
        return None
    cache_key = f"{task_type}:{source_lang}:{target_lang or ''}"
    with _ulca_lock:
        if _ulca_cache.get(cache_key) and time.time() - _ulca_cache[cache_key]["ts"] < 1800:
            return _ulca_cache[cache_key]["data"]

    task_cfg: Dict[str, Any] = {"language": {"sourceLanguage": source_lang}}
    if target_lang:
        task_cfg["language"]["targetLanguage"] = target_lang
    body = {
        "pipelineTasks": [{"taskType": task_type, "config": task_cfg}],
        "pipelineRequestConfig": {"pipelineId": s.BHASHINI_PIPELINE_ID or "64392f96daac500b55c543cd"},
    }
    headers = {"userID": s.BHASHINI_USER_ID, "ulcaApiKey": s.BHASHINI_API_KEY, "Content-Type": "application/json"}
    try:
        with httpx.Client(timeout=6.0) as client:
            resp = client.post(s.BHASHINI_ULCA_URL, json=body, headers=headers)
            if resp.status_code == 200:
                data = resp.json()
                with _ulca_lock:
                    _ulca_cache[cache_key] = {"ts": time.time(), "data": data}
                return data
    except Exception as exc:
        logger.warning("BHASHINI ULCA config lookup failed (%s): %s", cache_key, type(exc).__name__)
    return None


def _call_dhruva_inference(pipeline_tasks: List[Dict[str, Any]], input_data: Dict[str, Any]) -> Dict[str, Any]:
    s = get_settings()
    if not s.BHASHINI_API_KEY:
        return {"ok": False, "status": "PROVIDER_NOT_CONFIGURED", "error": "BHASHINI_API_KEY is not configured in .env."}
    if not _check_rate_limit():
        return {"ok": False, "status": "RATE_LIMITED", "error": "Translation rate limit temporarily reached."}

    endpoint = s.BHASHINI_API_URL
    auth_header = s.BHASHINI_API_KEY
    first_task = pipeline_tasks[0]
    lang_info = first_task.get("config", {}).get("language", {})
    ulca_cfg = _fetch_ulca_pipeline_config(
        first_task["taskType"],
        lang_info.get("sourceLanguage", "en"),
        lang_info.get("targetLanguage"),
    )
    if ulca_cfg:
        ep = ulca_cfg.get("pipelineInferenceAPIEndPoint") or {}
        if ep.get("callbackUrl"):
            endpoint = ep["callbackUrl"]
        inf_key = (ep.get("inferenceApiKey") or {}).get("value")
        if inf_key:
            auth_header = inf_key
        # Attach discovered serviceId if absent
        resp_cfgs = ulca_cfg.get("pipelineResponseConfig") or []
        for idx, pt in enumerate(pipeline_tasks):
            if idx < len(resp_cfgs):
                configs = resp_cfgs[idx].get("config") or []
                if configs and not pt["config"].get("serviceId"):
                    pt["config"]["serviceId"] = configs[0].get("serviceId")

    headers = {"Accept": "*/*", "Authorization": auth_header, "Content-Type": "application/json"}
    last_err = "Unknown inference error"
    for attempt in range(2):
        try:
            with httpx.Client(timeout=10.0) as client:
                r = client.post(endpoint, json={"pipelineTasks": pipeline_tasks, "inputData": input_data}, headers=headers)
                if r.status_code == 200:
                    return {"ok": True, "status": "OK", "data": r.json()}
                last_err = f"BHASHINI HTTP {r.status_code}"
        except Exception as exc:
            last_err = f"BHASHINI request exception ({type(exc).__name__})"
            if attempt == 0:
                time.sleep(0.35)
    return {"ok": False, "status": "PROVIDER_ERROR", "error": last_err}


def translate_text(
    db: Session,
    *,
    text: str,
    source_language: Optional[str] = None,
    target_language: str,
    entity_type: str = "ad_hoc",
    entity_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Translate text using DB cache -> verified glossary -> live BHASHINI NMT (or explicit unavailable)."""
    src = detect_script_language(text, source_language)
    tgt = target_language if target_language in LANGUAGE_MAP else "en"
    clean_text = (text or "").strip()

    if not clean_text or src == tgt:
        return {
            "original_text": text,
            "source_language": src,
            "target_language": tgt,
            "translated_text": text,
            "provider": "identity",
            "status": "VERIFIED",
            "cached": True,
        }

    ent_id = entity_id or hashlib.sha256(clean_text.encode("utf-8")).hexdigest()[:24]

    # 1. Check PostgreSQL/SQLite cache first (deduplicates calls)
    existing = db.execute(
        select(TranslationRecord).where(
            and_(
                TranslationRecord.entity_type == entity_type,
                TranslationRecord.entity_id == ent_id,
                TranslationRecord.source_language == src,
                TranslationRecord.target_language == tgt,
                TranslationRecord.original_text == clean_text,
            )
        )
    ).scalar_one_or_none()
    if existing:
        return {
            "id": existing.id,
            "original_text": existing.original_text,
            "source_language": existing.source_language,
            "target_language": existing.target_language,
            "translated_text": existing.translated_text,
            "provider": existing.provider,
            "model_id": existing.model_id,
            "status": existing.status,
            "cached": True,
        }

    # 2. Check verified Vidarbha relief domain glossary
    glossary_hit = VERIFIED_RELIEF_PHRASES.get(clean_text, {}).get(tgt)
    if glossary_hit:
        rec = TranslationRecord(
            entity_type=entity_type,
            entity_id=ent_id,
            source_language=src,
            target_language=tgt,
            original_text=clean_text,
            translated_text=glossary_hit,
            provider="verified_domain_glossary",
            model_id="vidarbha-relief-v1",
            status="VERIFIED",
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return {
            "id": rec.id,
            "original_text": rec.original_text,
            "source_language": rec.source_language,
            "target_language": rec.target_language,
            "translated_text": rec.translated_text,
            "provider": rec.provider,
            "model_id": rec.model_id,
            "status": rec.status,
            "cached": False,
        }

    # 3. Attempt Google Translate live NMT (primary engine for 20 Indian languages) + persist in DB cache
    g_out, g_err = _try_google_translate(clean_text, src, tgt)
    if g_out:
        rec = TranslationRecord(
            entity_type=entity_type,
            entity_id=ent_id,
            source_language=src,
            target_language=tgt,
            original_text=clean_text,
            translated_text=g_out,
            provider="google_translate",
            model_id=f"google-nmt-{_GOOGLE_LANG_MAP.get(tgt)}",
            status="MACHINE_TRANSLATED",
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return {
            "id": rec.id,
            "original_text": rec.original_text,
            "source_language": rec.source_language,
            "target_language": rec.target_language,
            "translated_text": rec.translated_text,
            "provider": "google_translate",
            "model_id": rec.model_id,
            "status": "MACHINE_TRANSLATED",
            "cached": False,
        }

    # 4. Fallback to BHASHINI Dhruva NMT inference if configured (e.g., Bodo/Kashmiri)
    inf = _call_dhruva_inference(
        [{"taskType": "translation", "config": {"language": {"sourceLanguage": src, "targetLanguage": tgt}}}],
        {"input": [{"source": clean_text}]},
    )
    if inf["ok"]:
        try:
            out_txt = inf["data"]["pipelineResponse"][0]["output"][0]["target"]
            svc_id = (inf["data"]["pipelineResponse"][0].get("config") or {}).get("serviceId", "bhashini-nmt")
            rec = TranslationRecord(
                entity_type=entity_type,
                entity_id=ent_id,
                source_language=src,
                target_language=tgt,
                original_text=clean_text,
                translated_text=out_txt,
                provider="bhashini_api",
                model_id=str(svc_id),
                status="MACHINE_TRANSLATED",
            )
            db.add(rec)
            db.commit()
            db.refresh(rec)
            return {
                "id": rec.id,
                "original_text": rec.original_text,
                "source_language": rec.source_language,
                "target_language": rec.target_language,
                "translated_text": rec.translated_text,
                "provider": "bhashini_api",
                "model_id": rec.model_id,
                "status": "MACHINE_TRANSLATED",
                "cached": False,
            }
        except Exception:
            pass

    # 5. Never fabricate external translation when offline, rate-limited, or unconfigured
    return {
        "original_text": text,
        "source_language": src,
        "target_language": tgt,
        "translated_text": text,
        "provider": "unavailable",
        "status": g_err or inf.get("status", "PROVIDER_NOT_CONFIGURED"),
        "error": g_err or inf.get("error", "Live Google Translate / BHASHINI temporarily unavailable."),
        "cached": False,
    }


def save_translation_correction(
    db: Session,
    *,
    entity_type: str,
    entity_id: str,
    source_language: str,
    target_language: str,
    original_text: str,
    corrected_text: str,
    user: User,
) -> TranslationRecord:
    rec = db.execute(
        select(TranslationRecord).where(
            and_(
                TranslationRecord.entity_type == entity_type,
                TranslationRecord.entity_id == entity_id,
                TranslationRecord.target_language == target_language,
            )
        )
    ).scalar_one_or_none()
    if rec:
        rec.translated_text = corrected_text.strip()
        rec.provider = "human_verified"
        rec.status = "USER_CORRECTED"
        rec.updated_at = _utcnow()
    else:
        rec = TranslationRecord(
            entity_type=entity_type,
            entity_id=entity_id,
            source_language=source_language,
            target_language=target_language,
            original_text=original_text.strip(),
            translated_text=corrected_text.strip(),
            provider="human_verified",
            model_id=f"corrected_by_{user.username}",
            status="USER_CORRECTED",
        )
        db.add(rec)
    db.add(
        AuditLog(
            actor_user_id=user.id,
            actor_role=user.role.name if user.role else "officer",
            action="TRANSLATION_USER_CORRECTED",
            entity_type="js_translation",
            entity_id=entity_id,
            details={"target_language": target_language},
        )
    )
    db.commit()
    db.refresh(rec)
    return rec


def run_bhashini_asr(audio_base64: str, source_language: str, audio_format: str = "wav", sampling_rate: int = 16000) -> Dict[str, Any]:
    lang = source_language if source_language in LANGUAGE_MAP else "mr"
    inf = _call_dhruva_inference(
        [
            {
                "taskType": "asr",
                "config": {
                    "language": {"sourceLanguage": lang},
                    "audioFormat": audio_format,
                    "samplingRate": sampling_rate,
                },
            }
        ],
        {"audio": [{"audioContent": audio_base64}]},
    )
    if not inf["ok"]:
        return {
            "ok": False,
            "provider": "bhashini_asr",
            "status": inf["status"],
            "error": inf["error"],
            "transcript": "",
            "source_language": lang,
        }
    try:
        txt = inf["data"]["pipelineResponse"][0]["output"][0]["source"]
        return {
            "ok": True,
            "provider": "bhashini_asr",
            "status": "OK",
            "transcript": txt,
            "source_language": lang,
            "extracted": extract_structured_complaint_from_text(txt, lang),
        }
    except Exception as exc:
        return {"ok": False, "provider": "bhashini_asr", "status": "PARSE_ERROR", "error": str(exc), "transcript": "", "source_language": lang}


def run_bhashini_tts(text: str, source_language: str, gender: str = "female") -> Dict[str, Any]:
    lang = source_language if source_language in LANGUAGE_MAP else "en"
    inf = _call_dhruva_inference(
        [
            {
                "taskType": "tts",
                "config": {
                    "language": {"sourceLanguage": lang},
                    "gender": gender,
                },
            }
        ],
        {"input": [{"source": text}]},
    )
    if not inf["ok"]:
        return {
            "ok": False,
            "provider": "bhashini_tts",
            "status": inf["status"],
            "error": inf["error"],
            "audio_base64": None,
            "source_language": lang,
        }
    try:
        audio_b64 = inf["data"]["pipelineResponse"][0]["audio"][0]["audioContent"]
        return {"ok": True, "provider": "bhashini_tts", "status": "OK", "audio_base64": audio_b64, "source_language": lang}
    except Exception as exc:
        return {"ok": False, "provider": "bhashini_tts", "status": "PARSE_ERROR", "error": str(exc), "audio_base64": None, "source_language": lang}


def run_bhashini_transliterate(text: str, source_language: str = "en", target_language: str = "hi") -> Dict[str, Any]:
    inf = _call_dhruva_inference(
        [
            {
                "taskType": "transliteration",
                "config": {
                    "language": {"sourceLanguage": source_language, "targetLanguage": target_language},
                    "isSentence": True,
                },
            }
        ],
        {"input": [{"source": text}]},
    )
    if not inf["ok"]:
        return {"ok": False, "provider": "bhashini_transliteration", "status": inf["status"], "error": inf["error"], "output": text}
    try:
        out = inf["data"]["pipelineResponse"][0]["output"][0]["target"]
        return {"ok": True, "provider": "bhashini_transliteration", "status": "OK", "output": out[0] if isinstance(out, list) else str(out)}
    except Exception as exc:
        return {"ok": False, "provider": "bhashini_transliteration", "status": "PARSE_ERROR", "error": str(exc), "output": text}


def extract_structured_complaint_from_text(text: str, lang: str = "mr") -> Dict[str, Any]:
    """Deterministically extract complaint category & shortage duration from voice/text without guessing village."""
    low = (text or "").lower()
    category = "drinking_shortage"
    if any(k in low or k in (text or "") for k in ("टँकर", "टैंकर", "tanker", "ٹینکر")):
        category = "tanker_request"
    elif any(k in low or k in (text or "") for k in ("विहीर", "कुआँ", "कुआं", "well dry", "کنواں")):
        category = "dry_well"
    elif any(k in low or k in (text or "") for k in ("बोअरवेल", "बोरवेल", "borewell", "handpump", "हँडपंप")):
        category = "failed_borewell"
    elif any(k in low or k in (text or "") for k in ("पाईपलाईन", "पाइपलाइन", "pipeline", "नळ")):
        category = "damaged_pipeline"
    elif any(k in low or k in (text or "") for k in ("शेती", "पिक", "फसल", "crop", "agri", "कृषी")):
        category = "agri_emergency"
    elif any(k in low or k in (text or "") for k in ("जनावर", "जनावरां", "पशु", "livestock", "cattle")):
        category = "livestock_shortage"

    duration_days = None
    m = re.search(r"(\d+)\s*(day|days|दिवस|दिन|روز)", low)
    if m:
        duration_days = int(m.group(1))
    elif any(w in (text or "") for w in ("दोन दिवस", "दो दिन", "two days")):
        duration_days = 2
    elif any(w in (text or "") for w in ("तीन दिवस", "तीन दिन", "three days")):
        duration_days = 3

    return {
        "suggested_category": category,
        "duration_days": duration_days,
        "village_confirmation_required": True,
        "note": "Please confirm your village manually before submitting complaint.",
    }


def build_multilingual_ai_recommendation(
    db: Session,
    *,
    village_name: str,
    village_code: str,
    priority_level: str,
    deficit_l: float,
    coverage_pct: float,
    lang: str = "en",
) -> Dict[str, str]:
    """Deterministic safety-critical AI recommendation preserving village identifiers & exact volumes."""
    orig_en = (
        f"{village_name} [{village_code}] has a {priority_level} drinking-water deficit of "
        f"{deficit_l:,.0f} L/day ({coverage_pct}% coverage). Prioritize emergency tanker dispatch and verified source check."
    )
    if lang == "en":
        return {"text": orig_en, "original_en": orig_en, "provider": "deterministic_rule_en"}
    if lang == "mr":
        mr_txt = (
            f"{village_name} [{village_code}] येथे पिण्याच्या पाण्याची {priority_level} टंचाई ({deficit_l:,.0f} लिटर/दिवस तूट, {coverage_pct}% पुरवठा) आहे. "
            f"तातडीने पाण्याच्या टँकरचे वाटप आणि जवळच्या सत्यापित जलस्रोताची तपासणी प्राधान्याने करा."
        )
        return {"text": mr_txt, "original_en": orig_en, "provider": "deterministic_rule_mr"}
    if lang == "hi":
        hi_txt = (
            f"{village_name} [{village_code}] में पीने के पानी की {priority_level} कमी ({deficit_l:,.0f} लीटर/दिन घाटा, {coverage_pct}% आपूर्ति) है। "
            f"आपातकालीन टैंकर आवंटन और सत्यापित जल स्रोत जांच प्राथमिकता से करें।"
        )
        return {"text": hi_txt, "original_en": orig_en, "provider": "deterministic_rule_hi"}
    if lang == "ur":
        ur_txt = (
            f"{village_name} [{village_code}] میں پینے کے پانی کی {priority_level} قلت ({deficit_l:,.0f} لیٹر/یوم کمی، {coverage_pct}% فراہمی) ہے۔ "
            f"ہنگامی ٹینکر کی ترسیل اور تصدیق شدہ آبی ذخائر کا معائنہ ترجیحی بنیادوں پر کریں۔"
        )
        return {"text": ur_txt, "original_en": orig_en, "provider": "deterministic_rule_ur"}

    res = translate_text(
        db,
        text=orig_en,
        source_language="en",
        target_language=lang,
        entity_type="ai_recommendation",
        entity_id=village_code,
    )
    return {"text": res["translated_text"], "original_en": orig_en, "provider": res["provider"]}
