import React, { useRef, useState } from 'react';
import { Keyboard, Mic, Sparkles, Square, Volume2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { jalsankatFetch } from '../../services/api';
import { getLanguageMeta } from '../../i18n/languageConfig';

interface VoiceWidgetProps {
  langCode: string;
  currentText: string;
  onTextChange: (txt: string) => void;
  onCategorySuggested?: (cat: string) => void;
}

export async function speakMultilingualText(text: string, langCode: string) {
  try {
    const res = await jalsankatFetch('/bhashini/tts', {
      method: 'POST',
      body: JSON.stringify({ text, source_language: langCode, gender: 'female' }),
    });
    if (res?.ok && res?.audio_base64) {
      const audio = new Audio(`data:audio/wav;base64,${res.audio_base64}`);
      await audio.play();
      return { provider: 'bhashini_tts' };
    }
  } catch {
    // fallback cleanly to browser speechSynthesis
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = getLanguageMeta(langCode).locale;
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utter);
    return { provider: 'BROWSER_TTS_FALLBACK' };
  }
  return { provider: 'UNAVAILABLE' };
}

export const VoiceComplaintWidget: React.FC<VoiceWidgetProps> = ({
  langCode,
  currentText,
  onTextChange,
  onCategorySuggested,
}) => {
  const { t } = useTranslation();
  const [recording, setRecording] = useState(false);
  const [asrProvider, setAsrProvider] = useState<string>('');
  const [romanText, setRomanText] = useState('');
  const [audioUrl, setAudioUrl] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const mediaRecRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  async function startRecording() {
    setStatusMsg(null);
    const SpeechRec = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      chunksRef.current = [];
      mr.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      mr.onstop = async () => {
        stream.getTracks().forEach((tr) => tr.stop());
        const blob = new Blob(chunksRef.current, { type: 'audio/webm' });
        setAudioUrl(URL.createObjectURL(blob));
        const reader = new FileReader();
        reader.onloadend = async () => {
          const b64 = String(reader.result || '').split(',')[1] || '';
          if (!b64) return;
          try {
            const res = await jalsankatFetch('/bhashini/asr', {
              method: 'POST',
              body: JSON.stringify({ audio_base64: b64, source_language: langCode, audio_format: 'webm' }),
            });
            if (res?.ok && res?.transcript) {
              onTextChange(res.transcript);
              setAsrProvider('BHASHINI_ASR');
              if (res.extracted?.suggested_category && onCategorySuggested) {
                onCategorySuggested(res.extracted.suggested_category);
              }
            } else {
              setStatusMsg(res?.error || t('errors.bhashiniUnavailable'));
            }
          } catch (err: any) {
            setStatusMsg(err.message);
          }
        };
        reader.readAsDataURL(blob);
      };
      mr.start();
      mediaRecRef.current = mr;
      setRecording(true);

      // Parallel browser speech recognition fallback preview (explicitly labeled)
      if (SpeechRec) {
        const rec = new SpeechRec();
        rec.lang = getLanguageMeta(langCode).locale;
        rec.interimResults = false;
        rec.onresult = (ev: any) => {
          const txt = ev.results?.[0]?.[0]?.transcript;
          if (txt) {
            onTextChange(txt);
            setAsrProvider('BROWSER_WEB_SPEECH_FALLBACK');
          }
        };
        try {
          rec.start();
        } catch {
          // ignore if unavailable
        }
      }
    } catch {
      setStatusMsg(t('errors.micPermission'));
    }
  }

  function stopRecording() {
    mediaRecRef.current?.stop();
    setRecording(false);
  }

  async function handleExtractStructured() {
    if (!currentText.trim()) return;
    try {
      const res = await jalsankatFetch(
        `/bhashini/extract-complaint?text=${encodeURIComponent(currentText)}&lang=${encodeURIComponent(langCode)}`,
        { method: 'POST' }
      );
      if (res?.suggested_category && onCategorySuggested) {
        onCategorySuggested(res.suggested_category);
      }
      setStatusMsg(`${res.suggested_category}${res.duration_days ? ` · ${res.duration_days}d` : ''} · ${t('validation.villageConfirmPrompt')}`);
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  }

  async function handleTransliterate() {
    if (!romanText.trim()) return;
    try {
      const res = await jalsankatFetch('/bhashini/transliterate', {
        method: 'POST',
        body: JSON.stringify({ text: romanText, source_language: 'en', target_language: langCode }),
      });
      if (res?.ok && res?.output) {
        onTextChange((currentText ? `${currentText} ` : '') + res.output);
        setRomanText('');
      } else {
        setStatusMsg(res?.error || t('errors.bhashiniUnavailable'));
      }
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  }

  return (
    <div className="rounded-xl border border-[#DDD6FE] bg-[#F5F3FF]/60 p-3 space-y-2.5 text-xs">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold text-[#5B21B6] flex items-center gap-1.5">
          <Mic className="h-3.5 w-3.5" /> {t('voice.voiceReportTitle')}
        </span>
        {asrProvider && (
          <span className="px-2 py-0.5 rounded-full bg-white border border-[#DDD6FE] text-[10px] font-bold text-[#5B21B6]">
            {t('voice.asrProviderLabel')}: {asrProvider}
          </span>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {!recording ? (
          <button
            type="button"
            onClick={startRecording}
            aria-label={t('accessibility.voiceRecordAria')}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#0E0E12] text-white font-semibold"
          >
            <Mic className="h-3.5 w-3.5 text-[#F472B6]" /> {t('voice.startRecording')} ({getLanguageMeta(langCode).native})
          </button>
        ) : (
          <button
            type="button"
            onClick={stopRecording}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-rose-600 text-white font-semibold animate-pulse"
          >
            <Square className="h-3.5 w-3.5" /> {t('voice.stopRecording')}
          </button>
        )}

        <button
          type="button"
          onClick={handleExtractStructured}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white border border-[#DDD6FE] font-semibold text-[#5B21B6]"
        >
          <Sparkles className="h-3 w-3" /> {t('voice.extractStructuredBtn')}
        </button>

        {currentText.trim() && (
          <button
            type="button"
            onClick={() => speakMultilingualText(currentText, langCode)}
            aria-label={t('accessibility.ttsSpeakAria')}
            className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white border border-[#ECE2E7] font-semibold text-[#111116]"
          >
            <Volume2 className="h-3.5 w-3.5 text-[#EC4899]" /> {t('voice.speakConfirmation')}
          </button>
        )}
      </div>

      {audioUrl && <audio controls src={audioUrl} className="w-full h-8" />}

      <div className="flex gap-2">
        <div className="relative flex-1">
          <Keyboard className="h-3.5 w-3.5 text-[#8C858E] absolute top-2 start-2.5" />
          <input
            value={romanText}
            onChange={(e) => setRomanText(e.target.value)}
            placeholder={t('voice.transliteratePlaceholder')}
            className="w-full ps-8 pe-2 py-1.5 rounded-lg border border-[#DDD6FE] bg-white text-xs"
          />
        </div>
        <button
          type="button"
          onClick={handleTransliterate}
          className="px-3 py-1.5 rounded-lg bg-[#5B21B6] text-white font-semibold whitespace-nowrap"
        >
          {t('voice.transliterateBtn')}
        </button>
      </div>

      {statusMsg && <div className="text-[11px] text-[#5B21B6] font-medium">{statusMsg}</div>}
    </div>
  );
};
