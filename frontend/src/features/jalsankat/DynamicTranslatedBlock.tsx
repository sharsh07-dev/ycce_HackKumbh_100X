import React, { useState } from 'react';
import { Check, Edit3, Eye, Volume2 } from 'lucide-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { jalsankatFetch } from '../../services/api';
import { useAppStore } from '../../stores/useAppStore';
import { isFieldRole } from './JalSankatTypes';
import { speakMultilingualText } from './VoiceComplaintWidget';

interface BlockProps {
  entityType: string;
  entityId: string;
  originalText: string;
  originalLanguage: string;
  translatedText?: string;
  translationProvider?: string;
  translationStatus?: string;
}

export const DynamicTranslatedBlock: React.FC<BlockProps> = ({
  entityType,
  entityId,
  originalText,
  originalLanguage,
  translatedText,
  translationProvider,
  translationStatus,
}) => {
  const { t } = useTranslation();
  const uiLang = useAppStore((s) => s.uiLang);
  const user = useAppStore((s) => s.user);
  const qc = useQueryClient();
  const canCorrect = isFieldRole(user?.role);

  const [showOrig, setShowOrig] = useState(false);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(translatedText || originalText);

  const hasDiff = Boolean(translatedText && translatedText !== originalText && uiLang !== originalLanguage);
  const display = !hasDiff || showOrig ? originalText : translatedText!;

  const saveMut = useMutation({
    mutationFn: () =>
      jalsankatFetch('/bhashini/correct', {
        method: 'POST',
        body: JSON.stringify({
          entity_type: entityType,
          entity_id: entityId,
          source_language: originalLanguage,
          target_language: uiLang,
          original_text: originalText,
          corrected_text: draft,
        }),
      }),
    onSuccess: () => {
      setEditing(false);
      qc.invalidateQueries({ queryKey: ['jalsankat'] });
    },
  });

  return (
    <div className="space-y-1.5">
      <p className="text-[#111116]">{display}</p>
      <div className="flex flex-wrap items-center gap-2 text-[10px] text-[#6B6670]">
        <span>
          {t('common.originalLanguage')}: <strong className="uppercase">{originalLanguage}</strong>
        </span>
        {translationProvider && translationProvider !== 'original' && (
          <span className="px-1.5 py-0.5 rounded bg-white border border-[#ECE2E7] font-semibold">
            {translationProvider} · {translationStatus}
          </span>
        )}
        {hasDiff && (
          <button
            type="button"
            onClick={() => setShowOrig((v) => !v)}
            className="inline-flex items-center gap-1 text-[#8B5CF6] font-semibold hover:underline"
          >
            <Eye className="h-3 w-3" /> {showOrig ? t('common.showTranslated') : t('common.viewOriginal')}
          </button>
        )}
        <button
          type="button"
          onClick={() => speakMultilingualText(display, showOrig ? originalLanguage : uiLang)}
          className="inline-flex items-center gap-1 text-[#EC4899] font-semibold hover:underline"
        >
          <Volume2 className="h-3 w-3" /> {t('notifications.listenAlert')}
        </button>
        {canCorrect && uiLang !== originalLanguage && (
          <button
            type="button"
            onClick={() => {
              setDraft(translatedText || originalText);
              setEditing((v) => !v);
            }}
            className="inline-flex items-center gap-1 text-[#524E57] font-semibold hover:underline"
          >
            <Edit3 className="h-3 w-3" /> {t('common.correctTranslation')}
          </button>
        )}
      </div>

      {editing && (
        <div className="flex gap-1.5 pt-1">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            className="flex-1 px-2.5 py-1 rounded-lg border border-[#DDD6FE] bg-white text-xs"
          />
          <button
            type="button"
            onClick={() => saveMut.mutate()}
            disabled={saveMut.isPending}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-semibold"
          >
            <Check className="h-3 w-3" /> {t('common.saveCorrection')}
          </button>
        </div>
      )}
    </div>
  );
};
